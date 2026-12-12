# Index jobs, model space và giới hạn

## Công dụng

Tách việc trích xuất khỏi việc index, lưu tiến độ bền vững và không để task cũ công bố
kết quả sai sau xóa/reindex/recovery.

## Trạng thái

`not_indexed` (chưa có job) → `queued` → `indexing` → `ready` / `degraded` / `failed`.
Source bị xóa → `deleted`. Reindex tạo build mới và đưa về queued.

- Dispatcher discover version ingestion-ready, giữ uniqueness `(version_id, space_id)`.
- `retrieval_jobs` vừa là state vừa là durable dispatch record; Celery chỉ vận chuyển ID.
- Dispatch reserve 30 giây, gửi lại khi chưa claim được; broker lỗi không mất job.
- Worker claim dưới source/job lock, cấp run token và lease 120 giây.
- Mỗi lần xử lý tối đa 4 batch, mặc định 4 units/batch; cursor giữ trong DB rồi yield lại queue.
- Bulk deterministic ID theo build + chunk/span; ghi lại sau crash không tạo unit trùng.
- Heartbeat/check quyền trước và sau batch; publication kiểm user `FOR SHARE` → source → job.
- Mất lease xoay build/reset cursor, giữ cleanup marker cho build cũ; late writer không ghi đè build mới.
- Xóa/reindex tạo marker đúng index/space/build. Cleanup chờ ít nhất 300 giây, giữ marker
  để lặp lại mỗi giờ bắt các ghi rất trễ; cần dispatcher và ES hoạt động.

## Embedding space và tokenizer

Baseline local: **Qwen3-Embedding 0.6B**, manifest GGUF đã pin digest, Ollama `0.13.1`,
quantization **Q8_0**, 1024 chiều, L2 normalization, cosine similarity.

Query được thêm instruction tiếng Anh theo model card; passage không thêm instruction.
Input được chia theo exact UTF-8 spans tối đa 4096 bytes, không cắt code point. Đây là
**retrieval units bên trong parent chunks**, không sửa canonical artifact/chunks stage 3.

Tokenizer thật là tokenizer Qwen trong GGUF mà Ollama chạy; không dùng lexical count stage 3
để đo model tokens. Runtime cấu hình `num_ctx=8192`, `truncate=false`: nếu runtime không nhận
đủ input thì báo lỗi, không cắt ngầm. Với baseline byte-level tokenizer, input bytes này
có biên bảo thủ thấp hơn context; không khẳng định rule tương đương cho mọi model khác.
Chưa có Python-side tokenizer riêng hay token budget cho LLM; việc đó thuộc context assembly stage 5.

`space_id` là hash metadata: schema, provider/model, manifest revision, dimensions,
query instruction, splitter/byte budget, normalization, runtime context và index prefix.
Không trộn models/digests khác dù có cùng dimension. Thay cấu hình tạo index mới;
index cũ không được tự xóa khi chuyển space.

## Retrieval

- BM25 dùng standard tokenizer + lowercase + ASCII folding, không plugin Vietnamese analyzer.
- Dense dùng Elasticsearch kNN/cosine với prefilter cùng scope.
- RRF: `sum(1 / (60 + rank))`, tie-break deterministic theo unit ID.
- Dedup unit/ranking và passage trùng trong version, budget text/context.
- Context lấy ordinal trước/sau, cùng parent element/version, dedup không lặp context.

## Giới hạn mặc định

| Giới hạn | Giá trị / công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| Query/top-k | 1000 ký tự / 20 | Không tự rewrite query |
| Candidate pool | 60 mỗi nhánh, cấu hình 20–200 | Không rerank model |
| Search deadline | 15 giây, cấu hình tối đa 20 | Deadline orchestration; không bảo đảm native runtime dừng ngay |
| Search slots | 2/API process, chờ slot tối đa 50 ms | Chưa global admission |
| Inference slots | 2/process giữ đến I/O kết thúc | Ollama profile serial một request/model; không scheduler đa tenant |
| Embedding timeout | 45 giây mỗi request, tối đa 90 | Không model download tự động |
| Input/batch | 4096 bytes/unit; 4 units | Input đã chia nhỏ, không gọi cả file một lần |
| Units/version | 20.000 | Chưa index hàng triệu chunks/source |
| Text/context budget | 16.000 ký tự | Không gọi đây là LLM tokens |
| Retry | Tối đa 3 attempts cho lỗi tạm/lost worker | Reindex thủ công cho failed/degraded |

## Phần chưa triển khai / lưu ý

Chưa benchmark tải dài, phân phối tài nguyên nhiều users, model routing, HNSW tuning lớn,
backup/restore ES, index alias migration/retention, distributed quotas hoặc Linux production worker.
Elasticsearch adapter dùng HTTP API qua `httpx` hiện có; chưa thêm official Elasticsearch Python
client/retry-sniffing. Retry được quản lý bởi job state, không bật retry ngầm bên dưới publication.
