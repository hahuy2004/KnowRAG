# Nền tảng trợ lý tài liệu AI

Bộ khung **stage 1**, dành cho phát triển local. Sản phẩm chưa chốt tên thương mại.

## Đã có gì?

- **FE:** dashboard tiếng Việt, responsive, đọc trạng thái backend thật và kiểm tra lại thủ công.
- **BE:** FastAPI app factory, liveness/readiness, system info, JSON Schema contracts, typed errors và request ID.
- **RAG API:** service riêng, diagnostics và readiness search/Redis/storage; chưa có pipeline RAG.
- **DB:** SQLAlchemy và migration nền `system_metadata`; chưa có bảng user/notebook/source/chat.
- **Hạ tầng:** Compose cho PostgreSQL, Valkey, Elasticsearch và object storage; FE/BE/RAG chạy local.
- **Chất lượng:** tests Python/FE, type checking/lint, lockfiles và workflow CI.

**Chưa có:** đăng nhập, notebook CRUD, upload/parsing, embedding/search nghiệp vụ, chat/streaming/citation, summary, chia sẻ hoặc model endpoint. Data contracts không phải chức năng đã triển khai.

## Bắt đầu

Xem [hướng dẫn cài/chạy local](docs/stage1/01_local_setup.md). Tóm tắt:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install uv==0.13.10
.\.venv\Scripts\uv.exe sync --extra dev --locked
npm.cmd ci
```

Mở ba terminal tại thư mục gốc:

```powershell
.\.venv\Scripts\python.exe -m uvicorn doc_assistant.backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn doc_assistant.rag.main:create_app --factory --host 127.0.0.1 --port 8001 --reload --loop asyncio --no-access-log
```

```powershell
npm.cmd run dev:web
```

Các lệnh trên không yêu cầu chạy file `.ps1`. Có wrapper `scripts/dev.ps1` khi chính sách máy cho phép, nhưng máy thực hiện hiện chặn PowerShell scripts; không cần thay execution policy.

| Thành phần | Địa chỉ local |
|---|---|
| FE | http://127.0.0.1:3000 |
| Backend Swagger | http://127.0.0.1:8000/docs |
| RAG Swagger | http://127.0.0.1:8001/docs |

Không cần Docker để xem UI/liveness/contracts. `/health/ready` trả **503 có chủ đích** khi chưa cấu hình dependency; không đánh dấu dịch vụ tắt là healthy.

## Cấu trúc

```text
apps/web/                     Next.js, dashboard và server-side proxy
src/doc_assistant/backend/    Application API
src/doc_assistant/rag/        RAG API skeleton
src/doc_assistant/common/     Settings, health, logs, DB, HTTP app
src/doc_assistant/contracts.py
migrations/                  Alembic migration nền
tests/                       Python unit/ASGI/migration/integration opt-in
scripts/                     Dev/check PowerShell và HTTP smoke test
compose.yaml                 Hạ tầng local, không có app container
docs/stage1/                 Báo cáo, hướng dẫn, API, kiểm thử và giới hạn
```

## Tài liệu

- [Hồ sơ stage 1](docs/stage1/README.md).
- [Đã code chức năng gì ở FE/BE/RAG?](docs/stage1/00_implementation_report.md).
- [Yêu cầu và kế hoạch stage 0](docs/stage0/README.md).

Không dùng bản này cho production: chưa có authentication; API chỉ bind loopback và cấu hình production bị từ chối. Không đưa tài liệu/credentials thật vào Git.
