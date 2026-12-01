# API, quyền và an toàn dữ liệu — Stage 3

## 1. API đã có

Prefix: `/api/v1/notebooks/{notebook_id}/sources`.
Tất cả route yêu cầu phiên hợp lệ, notebook của chính user và `DA_INGESTION_ENABLED=true`.
Mọi thao tác ghi giữ kiểm tra Origin và CSRF như stage 2.

| Method / path | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| `POST ""` | Upload multipart field `files`, nhận source/version/job ở trạng thái queued | 202 sau khi lưu bản gốc + DB/outbox; không chờ parse |
| `GET ""` | List sources, trạng thái/công đoạn/progress/error, phân trang | Không trả object key, storage URL hoặc file người khác |
| `GET /{source_id}` | Đọc metadata và job hiện tại | Version đầu tiên; chưa có lịch sử thay file |
| `PATCH /{source_id}` | Đổi `title` | Không thay filename/bytes/version |
| `DELETE /{source_id}` | Tombstone, chặn publish và lập lịch cleanup | 204 là xóa logic thành công, không phải byte purge tức thì |
| `POST /{source_id}/cancel` | Hủy job queued/processing và vô hiệu run token | Ready/failed không hủy được, trả 409 |
| `POST /{source_id}/retry` | Xếp lại failed/cancelled, giữ source/version | Kiểm tra pending quota; không tạo nguồn/phiên bản mới |
| `GET /{source_id}/download` | Tải file gốc đã kiểm checksum | Attachment octet-stream; không có public/presigned URL |
| `GET /{source_id}/chunks` | Xem chunks của version ready | Page/page_size, không có embedding/search score |
| `GET /{source_id}/document` | Xem canonical elements đã trích xuất | Page/page_size, text/page/bbox/line/section; không execute HTML |

`page >= 1`, tối đa `1_000_000`; `page_size` từ 1 đến 100.
Preview khi chưa ready trả 409; ID của nguồn ngoài quyền hoặc đã tombstone trả 404.
OpenAPI `/docs` mô tả multipart field `files` và schemas nghiệp vụ hiện tại.
Các draft contracts nền trong `shared/contracts.py` không thay OpenAPI của source API;
canonical artifact thực dùng `shared/documents.py`.

## 2. Upload và idempotency

- Header `Idempotency-Key`: UUID, bắt buộc. Frontend giữ key khi gửi lại cùng lần upload sau lỗi mạng.
- Body: từ 1 đến 5 file, **chỉ** field `files`; batch có validation lỗi không được tiếp nhận một phần.
- Default: 30 MiB/file, 100 MiB tổng file/request. Wire body được chặn ở tổng limit + 1 MiB multipart overhead,
  kể cả chunked/no Content-Length; semaphore giới hạn 2 upload đang parse/lưu mỗi API worker.
- TXT/MD chỉ UTF-8 (có thể có BOM), chặn control/binary content; PDF cần signature hợp lệ và được kiểm tra sâu bởi parser.
  MIME client không được coi là bằng chứng loại file.
- Filename được bỏ path/control; object keys sinh từ UUID, không dùng filename làm path.
- Fingerprint gồm filename đã chuẩn hóa, kind, size và checksum theo thứ tự batch.
- Cùng notebook/key/fingerprint: trả cùng source IDs với `replayed=true`. Key khác payload: 409.
- Nếu nguồn của batch đã xóa: replay trả 410, không tạo lại nguồn.
- Header trên hỗ trợ **tiếp nhận idempotent**, không phải content-dedup hoặc exactly-once trên broker.

Quota mặc định mỗi notebook: 200 nguồn chưa xóa, 200 MiB bản gốc chưa xóa, 50 jobs queued/processing.
Kiểm tra trước I/O và trước commit dưới notebook row lock; retry cũng bị giới hạn.
Quota chưa phải tổng dung lượng vật lý, quota theo user hoặc giới hạn storage cluster;
object đang chờ cleanup có thể còn chiếm dung lượng.

## 3. Quyền và cách tải/xem tài liệu

- Owner lấy từ session DB, không nhận `owner_id`/object key do client tự cấp.
- Kiểm tra cả notebook ownership, source.notebook_id và source.owner_id trên từng đường đọc/ghi.
- Admin quản lý tài khoản, **không có quyền đọc file/chunks notebook riêng của user khác**.
- Không đưa S3 URL/key, password hay bearer token vào response nguồn.
- Download kiểm checksum/kích thước, trả attachment `application/octet-stream`, `nosniff` và no-store.
- UI render nội dung bằng text React/`pre`, không `dangerouslySetInnerHTML`; HTML trong Markdown không được execute.
- Khi đổi phiên/tài khoản, response JSON và blob cũ bị loại theo auth epoch; component được remount theo user.
- Request đã được xác thực và đang chạy không được hứa hủy tức thì chỉ vì logout;
  hủy job/xóa nguồn mới là cơ chế chặn publish nghiệp vụ.

## 4. Trạng thái và xóa

`queued → processing → ready | failed | cancelled`.
Processing có `downloading`, `parsing`, `publishing`; progress là mốc công đoạn.
`ready` nghĩa đã có canonical artifact và chunks được publish trong DB, không có nghĩa đã searchable/chat được.

Hủy/xóa thay trạng thái và run token dưới khóa source/job.
Worker chỉ publish khi nguồn còn live, notebook còn tồn tại, job đang processing,
lease chưa hết và token khớp run đã claim. Stale token bị từ chối, kể cả token cũ của cùng version.

Xóa nguồn:
1. Tombstone + fence job + xóa chunks trong transaction.
2. GET/download/preview mới bị chặn ngay.
3. Đánh dấu original/artifacts `delete_pending`, grace 300 giây.
4. Dispatcher xóa S3 object idempotently; lỗi storage sẽ thử lại. Marker vẫn giữ sau xóa thành công
   và kiểm tra/xóa lại khoảng mỗi giờ để thu gom PUT rất trễ. Upload quá hạn hoặc đã bị cleanup
   reserve không được kích hoạt thành nguồn live.

Xóa notebook đi qua cùng cơ chế cho mọi nguồn. Metadata/tombstone vẫn còn để phục vụ chống hồi sinh;
chưa có purge metadata/backup theo retention policy đầy đủ.

## 5. Giới hạn an toàn

Chưa có antivirus, sandbox container cho parser, TLS/real reverse proxy, signed-worker identity giữa máy,
IAM least privilege, audit trail đầy đủ hoặc security audit độc lập.
MinIO root credential chỉ là cấu hình dev local; không dùng cho production.
Bucket init từ chối custom/public policy, nhưng vẫn cần kiểm soát IAM/ACL/network trong môi trường triển khai thật.

Không sử dụng tài liệu nhạy cảm khi chưa có quyền và chính sách dữ liệu phù hợp.
