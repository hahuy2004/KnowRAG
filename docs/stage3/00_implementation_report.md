# Báo cáo chức năng đã code — Stage 3

**Ngày:** 01/12/2026 · **Phạm vi:** text-first ingestion trong môi trường local.

## Stage này làm gì?

Stage 3 biến notebook có tài khoản/quyền riêng thành nơi chứa **tài liệu thật**:
tiếp nhận và lưu bản gốc, tạo danh tính nguồn/phiên bản/công việc, trích xuất văn bản,
chia đoạn có provenance và cho người dùng xem/quản lý kết quả.

Không đưa model vào luồng này. Đây là bước chuẩn bị dữ liệu cho embedding/search và chat sau này,
không phải hệ thống RAG hỏi đáp đã hoàn thành.

## Tóm tắt FE / BE / worker / RAG

- **FE React:** upload nhiều file, danh sách/phân trang, polling trạng thái, hủy/thử lại,
  đổi tên/tải xuống/xóa có xác nhận, xem canonical text và chunks.
- **BE FastAPI:** multipart upload có giới hạn, checksum/loại file, quota notebook,
  idempotency, owner-only API, nguồn/phiên bản/job/outbox và tombstone khi xóa.
- **Worker/dispatcher:** Celery qua Valkey, DB outbox, lease/heartbeat, chống publish từ worker cũ,
  retry hữu hạn, phục hồi lease và dọn object nền.
- **RAG parser library:** PyMuPDF cho PDF text; TXT UTF-8; CommonMark cho Markdown;
  canonical elements và section-aware lexical chunks. Chạy trong subprocess có timeout.
- **DB/S3:** migration `0003_document_ingestion`; bản gốc và canonical artifact trong bucket riêng,
  metadata/job/chunks/object ledger ở PostgreSQL. SQLite chỉ dùng cho dev/test đơn giản.

## 1. Frontend đã code chức năng gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| FE3-01 | Form chọn/upload nhiều file | Đưa tối đa 5 PDF/TXT/MD vào notebook hiện tại | `frontend/src/components/source-manager.tsx` | Hiển thị trạng thái đang gửi, chưa có phần trăm byte upload hoặc resumable upload |
| FE3-02 | Kiểm tra dung lượng sơ bộ, FormData + idempotency key | Báo lỗi sớm và có thể gửi lại sau lỗi mạng mà không tạo bản trùng | Source manager, `frontend/src/lib/http.ts` | BE vẫn là nơi quyết định; cùng file có key mới được coi là upload mới |
| FE3-03 | Danh sách/phân trang và polling job | Biết tài liệu đang chờ, xử lý, đã trích xuất, lỗi hay hủy | Source manager, `source-contracts.ts` | Poll 2 giây khi trang hiện tại còn job; chưa dùng WebSocket/SSE |
| FE3-04 | Progress theo công đoạn và lỗi có giải thích | Không giả đã hoàn thành với scan, mã hóa hoặc file hỏng | Source manager | Các mốc 0/10/30/85/100 là công đoạn, không phải % OCR/trang đã đọc |
| FE3-05 | Hủy và thử lại | Dừng quyền publish của run hiện tại, xếp lại file lỗi/hủy | Source manager | Không sửa nội dung của file lỗi; scan vẫn lỗi nếu chưa có OCR |
| FE3-06 | Đổi tên, tải xuống, xóa có xác nhận | Quản lý nguồn thật | Source manager | Đổi tên không thay filename gốc hoặc tạo phiên bản mới; không có thùng rác |
| FE3-07 | Xem text elements và chunks, phân trang | Kiểm tra nội dung/trang/section trước khi làm retrieval | Source manager, source contracts | Render text thuần; chưa có PDF viewer, highlight bbox hoặc citation |
| FE3-08 | Giữ cơ chế phiên an toàn và diagnostics đúng stage | Chặn response/file download cũ sau đổi tài khoản; phản ánh khả năng mới | `http.ts`, workspace/system components | Bộ test nhiều tab stage 2 vẫn là nền; không tuyên bố mọi browser đã test |

## 2. Backend đã code chức năng gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| BE3-01 | Multipart streaming/spooling có giới hạn | Giới hạn số file, bytes từng file và cả request kể cả thiếu Content-Length | `backend/sources/router.py`, `middleware.py`, `service.py` | Chỉ loopback dev; chưa có reverse-proxy body/deadline policy production |
| BE3-02 | Kiểm tra extension + nội dung/magic, UTF-8, SHA-256 | Không chỉ tin MIME client gửi; phát hiện file gốc sai/corrupt | Sources service | Không phải antivirus hoặc phát hiện mọi polyglot độc hại |
| BE3-03 | Lưu bản gốc trước 202, ghi metadata/job/outbox bền vững | Không báo tiếp nhận thành công khi S3 chưa lưu được | Sources service/storage | S3/DB không có distributed transaction; object ledger dọn phần ghi dở |
| BE3-04 | Idempotency theo notebook + fingerprint batch | Gửi lại cùng key/payload trả cùng source/version, khác payload bị 409 | `UploadBatch`, sources service | Xóa rồi gửi lại key cũ bị 410, không hồi sinh; không dedup liên người dùng |
| BE3-05 | Quota số nguồn/dung lượng/pending jobs | Giới hạn tải theo notebook, kiểm tra dưới notebook row lock | Sources service | Retry cũng kiểm tra pending quota; chưa có quota tổng theo user/tenant |
| BE3-06 | List/read/rename/download/delete/cancel/retry | API sử dụng nguồn và trạng thái job thật | Sources router/service/schemas | Chưa có replace nội dung/version 2, chia sẻ hoặc URL public |
| BE3-07 | Owner-only trên mọi đường đọc/ghi | Không đổi ID để lấy file/chunks của người khác, kể cả admin | Sources service + core dependencies | Không có admin bypass; mọi ghi giữ Origin + session-bound CSRF |
| BE3-08 | Tombstone nguồn và xóa notebook có nguồn | Chặn truy cập/publish ngay; xóa chunks trong transaction, dọn file nền | Sources service, notebooks service | Object vật lý có grace tối thiểu 5 phút, không hứa xóa byte tức thì |
| BE3-09 | Preview canonical text/chunks có phân trang | Kiểm tra dữ liệu đã trích xuất và source/version liên quan | Sources router/service | Không có search nội dung hoặc câu trả lời AI |
| BE3-10 | Tách registry models | API, Alembic và worker nhìn cùng schema, không tạo Base thứ hai | `backend/db/registry.py` | Không tự migrate khi API startup |

## 3. Worker và parser đã code chức năng gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| JOB3-01 | DB outbox → Celery/Valkey | Upload không phụ thuộc broker đang có mặt; dispatcher gửi lại công việc queued | `backend/jobs/dispatcher.py`, `celery_app.py`, `tasks.py` | At-least-once delivery; không tuyên bố broker exactly-once |
| JOB3-02 | Atomic claim, heartbeat/lease và run token | Chỉ run hợp lệ mới publish; duplicate task không tạo thêm chunks | `backend/jobs/worker.py` | PostgreSQL là cấu hình tích hợp; không hứa SQLite multi-worker tương đương |
| JOB3-03 | Reconcile worker mất lease | Phục hồi job treo qua restart/mất tiến trình; tối đa 3 lần tự chạy | Jobs dispatcher/worker | Sau đó failed; user có thể retry thủ công, không retry vô hạn parser lỗi cố định |
| JOB3-04 | Object ledger và cleanup có retry | Thu gom upload dở, artifact run lỗi/cũ và object của nguồn đã xóa; giữ marker để bắt PUT rất trễ | `StoredObject`, dispatcher | Cần dispatcher chạy; marker còn giữ và kiểm tra lại định kỳ, chưa có retention/purge production |
| RAG3-01 | Parse PDF text bằng PyMuPDF | Giữ thứ tự block, trang 1-based và bbox chuẩn hóa nếu có | `rag/ingestion/parser.py` | Không hứa tái tạo bảng/layout chính xác; scan cần OCR bị báo lỗi, không chạy Docling/OCR |
| RAG3-02 | TXT/Markdown Unicode, section/line provenance | Đọc văn bản và heading/code CommonMark, giữ vị trí để debug | Parser library | Chưa xử lý Office hoặc dựng tree heading phức tạp; HTML chỉ là text, không execute |
| RAG3-03 | Chia chunks theo element/section và lexical budget | Chuẩn bị đoạn văn có parent element/source/version/page | Parser library | Tokenizer lexical offline, **không phải** tokenizer của embedding/LLM; stage 4 cần adapter tương thích model |
| RAG3-04 | Parser subprocess có giới hạn | Timeout, giới hạn trang/text/artifact/chunks và hủy khi run mất quyền | `rag/ingestion/cli.py`, worker | Linux có CPU/address-space limits; Windows chưa có OS memory sandbox; không thay container sandbox production |

**RAG HTTP API không nhận file từ browser.** API này vẫn phục vụ diagnostics; worker gọi parser library
trong subprocess. Vì vậy dùng stage 3 không bắt buộc mở terminal RAG API.

## 4. Database và hạ tầng

| Thành phần | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| `upload_batches` | Key/fingerprint để chống tiếp nhận trùng | Không có upload resume theo part |
| `sources` | Owner, notebook, tên hiển thị, filename, loại và tombstone | Không chia sẻ, không phục hồi nguồn đã xóa |
| `source_versions` | ID, version number, checksum, kích thước và object key | Mới tạo version 1; chưa có API thay nội dung |
| `source_chunks` | Text, ordinal, parent element, section, page/bbox và lexical count | Chưa embedding/index Elasticsearch |
| `ingestion_jobs` / `job_outbox` | Trạng thái bền vững, lease/fencing và lịch dispatch | Không phải dashboard vận hành toàn hệ thống |
| `stored_objects` | Theo dõi object staging/active/delete_pending và dọn rác | Tombstone/metadata còn giữ; chưa có retention/purge theo chính sách đầy đủ |
| S3-compatible bucket | Bản gốc và JSON canonical artifact riêng tư | Chưa nghiệm thu TLS, mã hóa at-rest, IAM least privilege hoặc backup/restore |
| Celery + Valkey | Transport job; trạng thái chuẩn ở PostgreSQL | Windows solo chỉ là cấu hình dev, chưa phải môi trường worker production |

Migration stage 3 không đổi bảng tài khoản/phiên/notebook của stage 2. Đã thêm kiểm thử migration
giữ dữ liệu stage 2. Không downgrade DB ứng dụng khi chưa có backup/rollback plan.

## 5. Bàn giao và phần còn lại

Code, local tests và integration được mô tả trong [báo cáo kiểm thử](03_test_report.md).
Các lỗi đã tái hiện/sửa ở đợt kiểm tra tiếp theo: [rà soát sâu](05_stability_review.md).
Không dùng kết quả đó để tự phê duyệt dữ liệu nhạy cảm, AGPL/license, security hoặc production.
Thiết lập DB ứng dụng/MinIO/worker theo [local setup](01_local_setup.md); test không tự ghi đè `.env`.
