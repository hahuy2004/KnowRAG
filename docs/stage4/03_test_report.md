# Báo cáo kiểm thử — Stage 4

**Ngày:** 02/12/2026 · **Phạm vi:** local Windows, dữ liệu synthetic, không phải production.

## Stage này được kiểm tra để làm gì?

Xác minh tài liệu đã trích xuất có thể được index bằng embedding thật và tìm ra evidence,
đồng thời giữ quyền owner, version/build fencing và trạng thái lỗi trung thực.
Không dùng mock embedding để kết luận chất lượng semantic search.

## 1. Kết quả các bộ kiểm tra

| Bộ kiểm tra | Kết quả / công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| Python mặc định | **168 passed, 10 skipped** | 2 integration hạ tầng opt-in và 8 race cần PostgreSQL bị skip; không gọi đó là test đã đạt |
| Test mới stage 4 không cần hạ tầng | **51 passed** | Adapter doubles chỉ kiểm logic, quyền, fencing/recovery, validation; không chứng minh embedding thật |
| Regression PostgreSQL riêng | **125 passed** | Gồm 8 race PostgreSQL; chạy ở vòng `--regression`, không nằm trong 168 pass mặc định |
| Frontend Vitest | **43 passed** | Có 6 test mới cho tìm kiếm/evidence/selection/degraded/abort/text safety |
| Chrome E2E | **6 passed** | 3 luồng stage 2, 2 stage 3 và 1 luồng stage 4; không tuyên bố mọi browser đã test |
| Full pipeline thật | **Đạt** | PostgreSQL, Valkey/Celery, private S3, Ollama và Elasticsearch; chỉ local synthetic |
| Ruff / mypy | Đạt | Không thay security review hoặc kiểm thử tải |
| FE lint / typecheck / build | Đạt | Build static không tự triển khai server production |
| CLI real model/init index | Đạt với Ollama + ES thật, vector 1024 chiều | Không tự bật `.env` hoặc migrate DB ứng dụng |
| Input Unicode dài | 4067 bytes synthetic, vector thật 1024 chiều, tổng bình phương L2 = 1.0 | Một probe biên, không benchmark mọi loại nội dung/model |

Python còn một `StarletteDeprecationWarning` về TestClient/httpx; không giấu warning,
chưa thay thư viện HTTP/test client trong scope stage này.

Vòng cuối `smoke_stage4.py --browser --browser-channel chrome` hoàn tất thành công,
bao gồm cả kiểm tra cleanup ES vật lý và real-connection BM25 fallback.
Bộ 125 regression PostgreSQL đã đạt ở vòng chạy `--regression` trước đó; sau chỉnh chuẩn hóa
số học/vector và synchronization E2E, chạy lại toàn bộ Python mặc định và pipeline/browser thật.
Không cộng các lần chạy chồng lặp thành tổng số test độc lập.

## 2. Nội dung test mới

`tests/test_stage4.py` và `tests/test_stage4_recovery.py` kiểm tra:

- UTF-8 spans bounded/deterministic; RRF dedup/tie-break.
- Space đổi khi model/revision/dimension/unit config/index prefix đổi.
- Chặn endpoint ngoài local, thiếu digest, vector sai chiều/zero/nonfinite/boolean.
- Query instruction, normalization và không cắt input ngầm.
- Owner/admin/CSRF, source selection, scope rỗng không gọi runtime/ES.
- Chế độ BM25/dense/hybrid; model thiếu/lỗi và fallback tắt.
- Sai revision không được fallback thành BM25.
- Kết quả ES sai owner/version/build/text/span/space bị loại.
- Xóa hoặc khóa owner trong khi search không trả evidence cũ.
- Xóa/khóa owner sau bulk không được publish ready.
- Duplicate task không embed lại ready job; retry delay không bị duplicate bỏ qua.
- Retry cap, mất lease xoay build, từ chối publication cũ.
- Resume khi cursor đã tới cuối; cleanup build cũ giữ build mới và thu gom late write lần nữa.
- Context cùng phạm vi, dedup và text budget; input limits và search deadline.
- PostgreSQL races giữa publication với disable user/delete source/delete notebook.

FE kiểm tra POST options/CSRF, render text không execute HTML, scope rỗng,
degraded notice, bỏ evidence khi query đổi, abort/late response và cấu hình chưa bật.

## 3. Hạ tầng và cách tái chạy

Cần cài model local và có Elasticsearch loopback, không dùng tài liệu thật.
Harness tự tạo DB/Valkey/S3/index riêng; không reset/migrate/seed DB ứng dụng.

```powershell
.\.venv\Scripts\pytest.exe -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe
npm.cmd run test:web
npm.cmd run lint:web
npm.cmd run typecheck:web
npm.cmd run build:web
.\.venv\Scripts\python.exe scripts/smoke_stage4.py --regression --browser --browser-channel chrome
```

Nếu ES test không dùng port mặc định, đặt `DA_SEARCH_URL` đúng endpoint trong process chạy harness.
Không copy password thật vào command history; cấu hình secret theo môi trường local.

Harness kiểm migration upgrade/downgrade/check **chỉ trên DB mới**, API 2 workers,
private S3, Valkey/Celery/dispatcher, upload/parser, model/index thật, source selection,
xóa chặn retrieval, cleanup ES vật lý và một API riêng trỏ vào endpoint embedding không có
để kiểm BM25 fallback qua lỗi kết nối thật.

## 4. Retrieval evaluation

Corpus/query/qrels version `stage4-synthetic-vi-en-v1` nằm tại `scripts/retrieval_eval.py`:
**8 tài liệu, 10 câu hỏi Việt/Anh**, gồm 2 query có hai nguồn relevant.
Ba mode dùng **cùng corpus, query, qrels, source scope, top-k 5, candidates 60**.
Relevance tính theo **source**, dedup source trước tính metric; không đánh tráo với chunk-level recall.

Baseline đã chạy với Ollama `0.13.1`, Qwen3-Embedding 0.6B **Q8_0**, 1024 chiều.
Manifest digest quan sát:

```text
ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d
```

GGUF báo architecture `qwen3`, tokenizer `gpt2`, pre-tokenizer `qwen2`,
native context 32768; adapter dùng context 8192 và `truncate=false`.
Digest này là bằng chứng của lần test, không thay lệnh probe khi cài model.

JSON chi tiết từng query/ranking/metric/latency được harness ghi vào
`.local/stage4-evaluation.json` (ignored, chỉ synthetic).

| Mode | Recall@5 | MRR@5 | nDCG@5 | Mean latency local |
|---|---:|---:|---:|---:|
| BM25 | 0.7000 | 0.6333 | 0.6500 | 679,6 ms |
| Dense | 1.0000 | 1.0000 | 1.0000 | 1750,1 ms |
| Hybrid RRF | 1.0000 | 0.9500 | 0.9631 | 1728,1 ms |

Một trường hợp cần lưu ý: `q04` hỏi ngày nghỉ có lương bằng tiếng Anh; BM25 chỉ đưa nguồn
`ocean` vào candidate list, trong khi dense đưa đúng `leave` đầu tiên. RRF bằng trọng số
đã đẩy `leave` xuống thứ hai. Vì vậy **hybrid không thắng dense trong bộ nhỏ này**.
Không sửa qrels hoặc giấu query thất bại; chưa tune analyzer/weights theo bộ test này.

**Giới hạn diễn giải:** corpus rất nhỏ, tự soạn; không có đánh giá người dùng/domain thật.
Dense có thể trả nearest passages ngay cả khi không có câu trả lời trong tài liệu.
Hybrid không được mặc định coi là luôn tốt hơn dense. Latency local sau indexing/model warm,
không là SLA, không đo concurrency/load dài hoặc cold start đầy đủ.

Lý do lấy model 0.6B làm baseline: đa ngôn ngữ, kích thước local tương đối nhỏ và model card
có hướng dẫn retrieval rõ ràng. Chưa so sánh nhiều model khác nhau; kết quả ở đây không có nghĩa
Qwen3 0.6B đã được chọn là model tối ưu toàn cục.

## 5. Những gì chưa được kiểm chứng

- Linux runtime/CI từ xa, nhiều node hoặc worker production.
- Tải lớn kéo dài, nhiều user tranh tài nguyên, memory stress và model restart giữa inference thật.
- Benchmark dữ liệu nghiệp vụ và tuning analyzer/RRF/HNSW/reranker.
- TLS, IAM, ES authentication hardening, encryption at rest, backup/restore, legal/supply chain.
- Chat/LLM, streaming, interactive citations hoặc chất lượng câu trả lời.
- Setup DB ứng dụng hiện hữu: lần này không tự thay credentials, bật feature flags hoặc migrate dữ liệu người dùng.

Elasticsearch test loopback ban đầu tắt security để cô lập retrieval. Điều đó không phải
nghiệm thu cấu hình auth/TLS production; Compose dùng password riêng như hướng dẫn setup.

## 6. Tài nguyên local sau kiểm thử

Các DB/Valkey/S3/index synthetic của harness được dọn theo context manager.
Model cache được giữ trong volume `knowrag_stage4_models` để không phải tải lại.
Container runtime chuẩn bị cho lần test có tên `knowrag-stage4-model`; nếu đang dừng, có thể dùng:

```powershell
docker start knowrag-stage4-model
```

Sau đó không tạo thêm Ollama container cùng port 11434. Đây là runtime local được chuẩn bị
cho kiểm thử, không đồng nghĩa `.env`, migration hoặc feature flags của DB ứng dụng đã được bật.
Nếu chọn Compose embedding profile thay cho runtime này, Compose có volume model riêng và có thể cần pull lại.
