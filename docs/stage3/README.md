# Stage 3 — Upload, xử lý nền và quản lý tài liệu

**Ngày:** 01/12/2026 · **Môi trường:** phát triển local, không phải production.

## Stage này thực hiện việc gì?

Cho người dùng đưa **PDF có chữ, TXT và Markdown UTF-8** vào notebook riêng, theo dõi
công việc xử lý nền, xem văn bản/đoạn trích xuất và quản lý file thật.
Quyền được kiểm tra ở BE; admin vẫn không được đọc nguồn của người khác.

Luồng: đăng nhập → mở notebook → upload → chờ worker → xem nội dung/chunks →
đổi tên/tải xuống/xóa. Có hủy, thử lại và phục hồi job sau gián đoạn.

**Sau rà soát sâu:** 117 test Python, 37 test FE, 71 regression case trong harness PostgreSQL
và 2 bài Chrome stage 3 đạt; 3 bài Chrome stage 2 vẫn đạt. Lint/types/build đạt.
7 skip ở bộ Python mặc định được giải thích trong [báo cáo kiểm thử](03_test_report.md).
Các lỗi tái hiện/sửa và giới hạn kết luận ở [05_stability_review.md](05_stability_review.md).

**Chưa có:** embedding, tìm kiếm nội dung, gọi model, chat/streaming, citation viewer,
OCR, Office, chia sẻ, cập nhật version 2 hoặc production deployment.
`ready` chỉ nghĩa **đã trích xuất và lưu chunks**, không phải đã searchable/chat được.

## Hồ sơ bàn giao

| Tài liệu | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| [00_implementation_report.md](00_implementation_report.md) | FE/BE/worker/parser/DB đã code chức năng gì và file tương ứng | Không coi kế hoạch giai đoạn sau là code đã có |
| [01_local_setup.md](01_local_setup.md) | Dependencies, migration, S3 bucket, 4 terminal và kiểm thử | Không ghi đè `.env` hoặc tạo lại admin/DB |
| [02_api_and_security.md](02_api_and_security.md) | API, quyền owner, quotas, idempotency và xóa an toàn | Không thay security review production |
| [03_test_report.md](03_test_report.md) | Kết quả thực chạy và ranh giới fake/integration/browser | CI remote và full RAG infrastructure vẫn tách riêng |
| [04_jobs_and_limits.md](04_jobs_and_limits.md) | Outbox/lease/fencing, object ledger, lỗi và giới hạn parser | Không hứa exactly-once transport hoặc sandbox production |
| [05_stability_review.md](05_stability_review.md) | Rà soát sâu, lỗi đã tái hiện/sửa và race PostgreSQL | Không kết luận code hoàn toàn không còn lỗi |

Trạng thái commit/push theo lịch sử Git; kết quả CI remote cần kiểm tra theo commit trên GitHub Actions.
DB/volume/tài khoản ứng dụng hiện có không bị reset để kiểm thử. Hạ tầng stage 3 được
kiểm thử bằng container riêng; `.env` thật không được tự ghi đè hoặc tự bật ingestion.
Làm theo local setup trước khi thử upload trên DB ứng dụng.

Hồ sơ [stage 2](../stage2/README.md) giữ làm snapshot lịch sử, không còn là toàn bộ chức năng hiện tại.
