# Báo cáo chức năng đã code — Stage 4

**Ngày:** 02/12/2026 · **Phạm vi:** embedding thật và retrieval local trên tài liệu riêng.

## Stage này làm gì?

Biến các chunks đã trích xuất thành dữ liệu có thể tìm kiếm: lưu text/vector vào Elasticsearch,
nhận câu hỏi, tìm những đoạn liên quan và trả evidence có nguồn. Người dùng tự kiểm tra evidence;
hệ thống **chưa viết câu trả lời thay người dùng**.

## Tóm tắt FE / BE / worker / RAG / hạ tầng

- **FE React:** form tìm kiếm, chọn nguồn, BM25/dense/hybrid, số kết quả, context expansion,
  trạng thái index, index lại, đọc evidence và provenance.
- **BE FastAPI:** Search API owner-only, kiểm tra input/CSRF, scope từ DB, kiểm lại kết quả
  sau I/O, giới hạn truy vấn và báo degraded mode rõ ràng.
- **Worker/dispatcher:** phát hiện version đã parse, job bền vững, chia batch, lease/cursor,
  phục hồi worker, xoay build chống ghi trễ và cleanup index nền.
- **RAG primitives/adapters:** UTF-8 retrieval units, query instruction, vector validation/L2,
  BM25 + cosine dense + RRF. Model thật Qwen3-Embedding 0.6B chạy Ollama local.
- **DB/hạ tầng:** migration `0004_hybrid_retrieval`, index theo embedding space,
  Compose profile embedding; sử dụng PostgreSQL, Celery/Valkey, private S3 và Elasticsearch.

## 1. Frontend đã code gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| FE4-01 | Form câu hỏi, mode, top-k | So sánh tìm từ khóa, ngữ nghĩa và kết hợp | `frontend/src/components/evidence-search.tsx` | Không phải chat; không lưu lịch sử câu hỏi |
| FE4-02 | Chọn từng nguồn, tất cả hoặc bỏ chọn | Thu hẹp tài liệu được tìm | Evidence search | Quyền quyết định tại BE; chọn rỗng không tự chuyển thành tất cả |
| FE4-03 | Đọc/poll trạng thái index, xem tiến độ và lỗi | Phân biệt parse xong với search-ready | Evidence search, `retrieval-contracts.ts` | Poll 5 giây; không phải dashboard vận hành |
| FE4-04 | Yêu cầu index lại | Thử lại lỗi hoặc xây embedding sau lần BM25-only | Evidence search | Không replace tài liệu/version; build cũ ngừng searchable trong khi index lại |
| FE4-05 | Evidence text, tên file, page/section, IDs, ranks | Kiểm tra chất lượng retrieval và nguồn | Evidence search | Text thuần; không PDF highlight, không link citation tương tác |
| FE4-06 | Bật/tắt context, đọc đoạn lân cận | Bổ sung ngữ cảnh quanh đoạn được tìm | Evidence search | Chỉ chunk kề cùng parent element/version; chưa là heading tree đầy đủ |
| FE4-07 | Hiện cảnh báo degraded, dừng chờ, bỏ response cũ | Không che model lỗi hoặc dùng kết quả cho query/scope đã đổi | Evidence search, `http.ts` | Dừng chờ ở browser không bảo đảm hủy inference đã gửi tới Ollama |

## 2. Backend đã code gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| BE4-01 | API trạng thái/reindex/search | Giao diện HTTP typed, kiểm tra query/source/top-k | `backend/retrieval/router.py`, `schemas.py` | Không nhận owner, filter ES hoặc vector từ client |
| BE4-02 | Owner-only + session/Origin/CSRF | Giữ nguồn riêng, kể cả đối với admin | Core dependencies, retrieval service | Không chia sẻ notebook; không admin bypass |
| BE4-03 | Chọn source dựa trên DB | Tạo scope từ nguồn được phép | `backend/retrieval/service.py` | ID không thuộc notebook trả 404 cho cả request, không tiết lộ nguồn |
| BE4-04 | Filter trước search, xác minh sau search | Chặn sai owner/notebook/version/build và xóa trong khi gọi model | Service, `elastic.py` | DB là nguồn quyền; ES không phải ACL store |
| BE4-05 | Xác minh exact span/text/provenance | Không trả text bị giả/sửa trong index | Service | Metadata nguồn lấy từ DB, không tin tên file hoặc page do ES gửi |
| BE4-06 | Recheck user/session sau network I/O | Không trả evidence khi owner bị khóa/phiên bị revoke giữa chừng | Service | Quyền có thời điểm kiểm tra; không thể thu hồi bytes đã tới client |
| BE4-07 | Search admission, deadline, candidates và text budget | Giới hạn công việc và kích thước context | Router/service/config | Admission theo API process; chưa quota phân tán toàn cluster |
| BE4-08 | Đầu ra degraded/warnings/mode thực dùng | Phân biệt hybrid thật với BM25 fallback | Service/schemas | Sai revision/vector/space không được fallback âm thầm |

## 3. Worker, RAG và adapters đã code gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| JOB4-01 | Discover version ingestion-ready | Index cả tài liệu đã upload trước khi bật stage 4 | `backend/retrieval/jobs.py`, `dispatcher.py` | Cần dispatcher chạy; không chỉ enqueue trong RAM sau upload |
| JOB4-02 | Durable job, dispatch reservation và cursor | Tiếp tục sau broker/worker gián đoạn, chống duplicate task | Retrieval jobs/dispatcher, `backend/jobs/tasks.py` | At-least-once delivery; không exactly-once |
| JOB4-03 | Lease, run token, build generation | Chặn worker hết quyền publish hoặc ghi đè build phục hồi | Retrieval jobs | Build chỉ searchable sau publication DB thành công |
| JOB4-04 | Retry/backoff hữu hạn và reindex | Phục hồi lỗi tạm và cho user chủ động xây lại | Jobs/service | Không retry vô hạn lỗi cấu hình hoặc vector không hợp lệ |
| JOB4-05 | Marker cleanup khi xóa/reindex/recovery | Thu gom index build cũ và ghi rất trễ | Retrieval dispatcher + source tombstone | Xóa quyền ngay, xóa byte ES có độ trễ; marker được giữ/revisit |
| RAG4-01 | Qwen3-Embedding 0.6B/Ollama adapter thật | Vector đa ngôn ngữ local, không gửi tài liệu tới cloud | `backend/retrieval/embedding.py` | Một baseline; chưa chứng minh tối ưu cho mọi corpus/domain |
| RAG4-02 | Query instruction, validate dimensions/finite/nonzero, L2 | Dùng vector đúng model/space; không vector giả | Embedding adapter | Cần model manifest digest khớp, không tự tải model |
| RAG4-03 | Retrieval units theo UTF-8 byte spans | Giới hạn input từ chunks lexical stage 3, giữ exact offsets | `rag/retrieval/units.py` | Byte limit không được gọi là token count; tokenizer thật ở runtime model |
| RAG4-04 | BM25/dense cosine và RRF k=60 | Kết hợp exact keywords với semantic ranking | `elastic.py`, `units.py`, service | Không reranker/LLM rewrite; score RRF không phải độ tin cậy câu trả lời |
| RAG4-05 | Dedup/budget/context expansion | Bớt lặp evidence, không mở rộng sang nguồn/version khác | Service | Budget ký tự, không phải context-token budget cho LLM stage 5 |
| EVAL4-01 | Corpus/query/qrels synthetic VI/EN cố định | So sánh ba mode trên cùng phạm vi | `scripts/retrieval_eval.py` | Bộ nhỏ; không thay benchmark trên dữ liệu nghiệp vụ |

**RAG HTTP API vẫn là diagnostics.** Logic quyền/job ở BE; splitter/fusion ở `rag/retrieval/`;
BE/worker gọi adapters local. Không cần thêm terminal RAG API cho stage 4.

## 4. DB và hạ tầng

| Thành phần | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| `retrieval_jobs` | Một job/version/embedding space; build, cursor, trạng thái, lease và retry | Giữ lịch sử space cũ; chưa retention/purge toàn bộ |
| `search_cleanup` | Marker bền vững cho đúng index/space/build | Không xóa index người dùng hoặc wildcard để dọn một source |
| Elasticsearch versioned index | Text, vector 1024 chiều, scope, parent chunk, span và build | Mapping strict; thay model/config tạo space mới, không ghép vector chỉ vì cùng dimension |
| Ollama Docker profile | Host gọi endpoint loopback với model local | Runtime có thể tải model từ Internet chỉ qua lệnh setup rõ ràng; tài liệu/query không gửi cloud |
| Private S3/PostgreSQL/Celery | Tái dùng ingestion, quyền và transport đã có | Không reset DB/credentials/volume ứng dụng trong kiểm thử |

## 5. Bàn giao và phần còn lại

Thiết lập tại [local setup](01_local_setup.md), kết quả thực tế tại [test report](03_test_report.md).
Chưa có chat/streaming/citation viewer, OCR/Office, chia sẻ, production hardening hoặc đánh giá
chất lượng trên tài liệu thật của tổ chức.
