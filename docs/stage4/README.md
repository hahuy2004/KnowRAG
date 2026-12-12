# Stage 4 — Embedding và tìm kiếm nội dung tài liệu

**Ngày:** 02/12/2026 · **Môi trường:** phát triển local, không phải production.

## Stage này thực hiện việc gì?

Cho người dùng nhập câu hỏi và **tìm những đoạn có liên quan trong tài liệu riêng đã upload**,
kèm tên nguồn, phiên bản, trang/section nếu có. Có thể kiểm tra evidence trước khi đưa vào LLM.

Luồng: upload → trích xuất stage 3 → index bằng model local + Elasticsearch →
chọn nguồn → tìm từ khóa/ngữ nghĩa/kết hợp → xem đoạn và thông tin nguồn.

**Không tạo câu trả lời AI.** Chat, lịch sử hội thoại, streaming và citation viewer tương tác
thuộc stage 5. `ingestion.ready` chỉ nghĩa đã trích xuất; `retrieval.ready` mới là đã index đủ
embedding trong embedding space hiện tại. `degraded` chỉ tìm từ khóa, không giả có vector.

**Đã kiểm tra:** 168 test Python đạt (10 skip được giải thích), 43 test FE, 125 regression
PostgreSQL và 6 luồng Chrome E2E. Pipeline model local/Elasticsearch/S3/Celery thật đạt.
Xem [test report](03_test_report.md) để phân biệt các bộ test và giới hạn kết luận.

## Tài liệu

- [FE / BE / worker / RAG đã code chức năng gì?](00_implementation_report.md)
- [Chạy local, model và cấu hình](01_local_setup.md)
- [API và quyền truy cập](02_api_and_security.md)
- [Kiểm thử và giới hạn kết luận](03_test_report.md)
- [Index jobs, embedding space và vận hành](04_indexing_and_limits.md)
- [Rà soát ổn định và lỗi đã sửa](05_stability_review.md)

Stage 3 được giữ như báo cáo lịch sử tại `docs/stage3/`; không sửa lại báo cáo đó thành stage 4.
