# Stage 1 — Bộ khung đã triển khai

> Hồ sơ này giữ snapshot stage 1. Code hiện tại đã có [stage 2](../stage2/README.md);
> dùng [hướng dẫn stage 2](../stage2/01_local_setup.md) để chạy auth/notebook và migration mới.

**Ngày:** 29/11/2026 · **Phiên bản code/contract:** 0.1.0  
**Phạm vi:** local development, dữ liệu synthetic; chưa phải sản phẩm RAG hoàn chỉnh.

## Hồ sơ bàn giao

| File | Nội dung |
|---|---|
| [00_implementation_report.md](00_implementation_report.md) | FE/BE/RAG đã code chức năng gì, trạng thái từng ticket |
| [01_local_setup.md](01_local_setup.md) | Cài đặt, chạy local/Docker hạ tầng, migration và xử lý lỗi |
| [02_architecture_and_api.md](02_architecture_and_api.md) | Cấu trúc code, endpoints, settings, contracts và invariant |
| [03_test_report.md](03_test_report.md) | Kết quả thực chạy, phạm vi mock/SQLite/HTTP, phần chưa kiểm chứng |
| [04_dependencies_and_limits.md](04_dependencies_and_limits.md) | Versions/license/supply chain, giới hạn bảo mật và công việc tiếp theo |

## Kết luận ngắn

- Đã code bộ khung FE React + TypeScript + Vite, Backend và RAG API.
- Đã chia rõ `frontend/`, `backend/`, `rag/`, `shared/`, `infra/`, `scripts/`, `docs/`;
  tests Python ở `tests/`, tests FE ở `frontend/tests/`.
- Đã có dashboard đọc trạng thái thật, API diagnostics, contracts và migration nền.
- Hướng chạy được chọn cho lần triển khai này: FE local bằng Node, BE/RAG local trong `.venv`, hạ tầng bằng Compose.
- Đã có test tự động; chi tiết bằng chứng tại `03`, không suy từ mock thành kiểm thử dịch vụ thật.
- Máy thực hiện chưa có lệnh Docker: Compose được kiểm tra cấu trúc YAML, **chưa pull/run image hoặc xác nhận external integration**.
- Chưa có nghiệp vụ user/notebook/upload/search/chat. Không có model được tải hoặc gọi.

## Quan hệ với stage 0

Người dùng đã yêu cầu thực hiện code stage 1. Công việc được giới hạn ở foundation và synthetic fixtures; yêu cầu đó không tự thay cho phê duyệt corpus, privacy, chi phí hoặc production.

[Stage 0](../stage0/README.md) vẫn là hồ sơ yêu cầu/dữ liệu cần review. Không đánh dấu các gate dữ liệu hoặc bảo mật đã pass chỉ vì đã dựng được code.

## Điều kiện còn lại

Trước khi gọi stage 1 đầy đủ đã được nghiệm thu trên môi trường đích:

1. Cài/khởi động Docker được phép sử dụng.
2. Cấu hình credential local và bật dependency checks.
3. Pull/run đủ service, kiểm tra health và PostgreSQL migration.
4. Chạy integration opt-in với backend/RAG đang hoạt động.
5. Chạy workflow CI trên repository đích và review phạm vi/giới hạn.

**Readiness hạ tầng thành công vẫn không có nghĩa chat hoặc ingestion đã sẵn sàng.**
