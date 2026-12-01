# Stage 2 — Tài khoản, notebook cá nhân và nền phân quyền

> Snapshot lịch sử của stage 2. Code hiện tại đã thêm [stage 3](../stage3/README.md);
> hướng dẫn chạy upload/worker và báo cáo mới nằm trong `docs/stage3/`.

**Ngày:** 30/11/2026 · **Stack:** FE React + TypeScript + Vite; BE FastAPI + SQLAlchemy.

## Stage này thực hiện việc gì?

Biến bộ khung stage 1 thành ứng dụng có thể đăng nhập, quản lý phiên và lưu notebook
cá nhân thật. Quyền được kiểm tra tại Backend, không chỉ bằng cách ẩn nút trên giao diện.

**Đã code và kiểm chứng local:** đăng nhập/đăng xuất, refresh và thu hồi phiên; admin tạo,
khóa/mở khóa user; tạo/xem/sửa/xóa, tìm theo tên và phân trang notebook của chính mình.
Notebook có khung nguồn/hội thoại/dẫn chứng để chuẩn bị giai đoạn sau, **chưa có upload hoặc chat AI**.

**Trạng thái cập nhật 30/11/2026:** Docker Engine đã hoạt động. Kiểm thử với SQLite và
PostgreSQL tạm trong Docker, HTTP và Chrome thật đạt; migration/schema và một tình huống
refresh đồng thời đã đạt trên PostgreSQL. Chưa nghiệm thu toàn bộ hạ tầng RAG hoặc production;
trạng thái commit/push theo lịch sử Git; kết quả CI remote cần kiểm tra theo commit trên GitHub Actions.

**Sau rà soát sâu:** 74 test Python, 28 test FE và 3 bài Chrome đạt; deep regression trên
PostgreSQL với 2 worker đã đạt hai lần liên tiếp, gồm race được chọn, DB outage/recovery,
restart BE và nhiều tab. Xem kết luận có phạm vi tại [04_stability_review.md](04_stability_review.md).

## Hồ sơ bàn giao

| Tài liệu | Nội dung |
|---|---|
| [00_implementation_report.md](00_implementation_report.md) | Stage làm gì; FE/BE/DB đã code chức năng gì; công dụng và phần chưa có |
| [01_local_setup.md](01_local_setup.md) | Cài/chạy, migration, tạo admin đầu tiên, bảo trì phiên và kiểm thử |
| [02_api_and_security.md](02_api_and_security.md) | API, session/cookie/CSRF, quyền owner/admin và quyết định đã chốt |
| [03_test_report.md](03_test_report.md) | Bằng chứng thực chạy, test synthetic/HTTP/browser và phần chưa kiểm chứng |
| [04_stability_review.md](04_stability_review.md) | Lỗi đã tìm/sửa, hardening, test lặp và kết luận có thể dùng ổn định đến đâu |
| [05_local_postgresql.md](05_local_postgresql.md) | PostgreSQL local đã dựng để dùng thực: container/volume, quản lý và tạo admin đầu tiên |
| [06_backend_refactor.md](06_backend_refactor.md) | Tổ chức backend theo nghiệp vụ, quy ước mở rộng và kiểm thử sau refactor |

Hồ sơ [stage 1](../stage1/README.md) là snapshot nền trước stage 2; hướng dẫn mới trong thư mục
này được ưu tiên cho code hiện tại. Các phê duyệt corpus/privacy/production ở stage 0 không
tự được thông qua bởi việc xây tài khoản/notebook.
