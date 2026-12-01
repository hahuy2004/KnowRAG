# Công việc nền, phục hồi và giới hạn — Stage 3

## 1. Luồng bền vững

```text
FE multipart → BE validate/checksum/quota
             → DB object ledger staging
             → S3 original
             → DB source + version + queued job + outbox + active original
             → 202

dispatcher → Celery/Valkey → worker claim
                         → tải original + kiểm checksum
                         → parser subprocess: canonical elements + chunks
                         → S3 artifact
                         → fenced DB publish chunks + ready
```

PostgreSQL là nguồn chuẩn cho trạng thái; Redis là transport, không phải nơi duy nhất giữ công việc.
API worker không ngồi chờ parser, worker không poll một RAG HTTP job dài.

## 2. Outbox, claim và phục hồi

| Cơ chế | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| Outbox cùng transaction metadata | Không mất danh tính job nếu BE chết sau 202 hoặc broker chưa chạy | Không có distributed transaction DB/broker |
| Reservation dispatch bằng conditional update | Nhiều dispatcher không cùng giữ một delivery slot | Duplicate delivery vẫn được phép và worker phải chịu được |
| Queued job gửi lại sau khoảng 30 giây | Mất message/dispatcher crash không làm job nằm vĩnh viễn vì chỉ gửi một lần | Queue chậm có thể nhận duplicate; không tăng source/version |
| Source → job row locks | Claim/publish/cancel/delete có thứ tự nhất quán | API có thêm notebook lock phía trước; không đảo ngược thứ tự |
| Run token + lease 120 giây | Worker cũ không publish sau retry/cancel/recovery | Không gọi đây là exactly-once task execution |
| Heartbeat khoảng 2 giây trong parser | Giữ lease, phát hiện run bị hủy và kill child | S3 I/O là bounded request; không có heartbeat trong từng socket byte |
| Reconciler lease hết | Trở lại queued hoặc failed khi đã chạy 3 lần | Test hồi phục lease dùng điều chỉnh timestamp trên DB synthetic, không phải mọi kiểu crash OS |
| Retry thủ công | Giữ source/version, reset số lần tự thử, sinh run token mới khi claim | Không tự sửa file hỏng hoặc thêm OCR |

Publish có thêm user row `FOR SHARE` trước source/job locks để serialize với khóa tài khoản,
đồng thời tương thích FK `FOR KEY SHARE` khi xóa notebook. Heartbeat/claim không lấy user lock
sau source/job locks. Retry do S3 lỗi có backoff được kiểm tra cả lúc claim để message trùng
không đốt hết attempts trước deadline. Vòng dispatch/cleanup dừng ở lỗi broker/storage đầu tiên,
không nhân socket timeout lên toàn batch trước khi trở lại lease recovery.

Task chỉ mang job UUID, không truyền file/text qua Redis.
Celery chỉ nhận serializer JSON, ignore result; prefetch 1, late acknowledgement.
Task/dispatcher chỉ log loại lỗi hoặc mã an toàn, không log raw DB exception/DSN/document body.

## 3. Object ledger

`staging → active` khi original/artifact được commit hợp lệ.
Object của upload chưa commit, run lỗi/cũ hoặc nguồn đã xóa được thu gom sau grace.

Ledger được tạo **trước** khi ghi S3; vì vậy crash giữa S3 và commit không tạo một object không theo dõi.
Grace 300 giây lớn hơn giới hạn parser + lease + S3 request dự kiến, giảm nguy cơ delete chạy trước
một PUT còn đang hoàn tất. Heartbeat kéo dài staging deadline cho run còn hợp lệ.
Cleanup conditional-reserve object thành `delete_pending`, xóa S3; lỗi lùi deadline khoảng 60 giây.
Sau thành công vẫn giữ marker và xóa lại khoảng mỗi giờ để PUT rất trễ không trở thành object
không được theo dõi. Upload chỉ được activate nếu reservation còn staging, chưa quá hạn và chưa bị cleanup reserve.

Không hứa physical purge ngay tại API DELETE; việc dọn phụ thuộc dispatcher/storage hoạt động.
Marker/tombstone chưa purge; storage versioning, backup copies, legal retention và reconciliation
toàn bucket chưa được nghiệm thu.

## 4. Giới hạn parser mặc định

| Hạn mức | Giá trị | Lưu ý |
|---|---|---|
| File | 30 MiB | Có thể cấu hình thấp hơn |
| Files/request | 5 | Tổng file 100 MiB |
| PDF pages | 500 | Không tự chạy OCR |
| Text chars | 2.000.000 | Giới hạn cả TXT/MD và tổng text PDF |
| Canonical elements | 20.000 | Vượt giới hạn thì failed |
| Chunks | 10.000 | Mỗi chunk tối đa 400 lexical tokens mặc định |
| Artifact JSON | 16 MiB | Bounded trước khi upload/publish |
| Parse wall time | 60 giây | Parser quá hạn bị kill, job báo `parser_timeout` |
| Linux child limits | CPU 90 giây, address space 1 GiB | Bổ sung wall timeout; Windows chưa có giới hạn memory cấp OS tương đương |

Tokenizer offline dùng Unicode word/punctuation, chia từ dài tối đa 48 ký tự để không tạo chunk
khổng lồ với CJK/no-space. Giữ text nguyên gốc theo span; không coi lexical budget là token của model.
Element là parent provenance của chunks, có section heading nếu có; chưa có semantic/table chunking hay cây heading nhiều cấp hoàn chỉnh.

PDF giữ text blocks theo thứ tự đọc PyMuPDF cung cấp, trang 1-based, bbox block chuẩn hóa.
Không hứa thứ tự nhiều cột, bảng hay layout phức tạp luôn chính xác.
Trang ảnh không có text báo `needs_ocr`; đây không phải bộ phát hiện scan/thiếu nội dung hoàn hảo cho mọi PDF hỗn hợp.

## 5. Mã lỗi an toàn

`needs_ocr`, `encrypted_pdf`, `invalid_pdf`, `invalid_encoding`, `empty_content`,
`page_limit`, `content_limit`, `artifact_limit`, `parser_timeout`, `parser_crashed`,
`checksum_mismatch`, `storage_unavailable`, `worker_lost`, `owner_inactive`.

Frontend giải thích các lỗi thường gặp; lỗi không biết dùng thông báo chung, không echo traceback/parser stdout.
Lỗi storage có thể tự thử trong giới hạn 3 attempts; lỗi parser cố định chuyển failed để user biết lý do.

## 6. Chưa nghiệm thu

Load/soak dài hạn, giới hạn theo user/tenant, rate limit upload riêng, disk budgeting của spool,
anti-malware, parser sandbox production, mixed-layout/scan quality benchmark, backup/restore drill,
storage cluster/HA, Linux runtime và browser ngoài Chrome, CI remote.
Các hạn mức là baseline cấu hình, không phải capacity/SLO đã đo.
