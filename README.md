# Nền tảng trợ lý tài liệu AI

Bộ khung **stage 1**, dành cho phát triển local. Sản phẩm chưa chốt tên thương mại.

## Đã có gì?

- **FE:** React + TypeScript + Vite, dashboard tiếng Việt responsive, đọc trạng thái backend thật và kiểm tra lại thủ công.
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
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn rag.main:create_app --factory --host 127.0.0.1 --port 8001 --reload --loop asyncio --no-access-log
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
frontend/       React + TypeScript + Vite, dashboard và API client
backend/        FastAPI nghiệp vụ, API tổng hợp trạng thái cho FE
rag/            FastAPI RAG skeleton, chưa xử lý tài liệu/model
shared/         Python contracts, settings, health, logs và DB dùng chung
infra/          Compose, migrations và ví dụ reverse proxy
tests/          Python unit/ASGI/migration/integration opt-in
scripts/        Dev/check PowerShell và HTTP smoke test
docs/           Tài liệu stage 0 và stage 1
```

FE gọi `GET /api/v1/system/status` trên BE qua Vite dev proxy. Không còn API server trong FE.
Khi build, static files nằm ở `frontend/dist/`; dùng `npm.cmd run preview:web` để kiểm tra local,
không dùng preview làm production server. Khi host static cần reverse proxy `/api` riêng;
xem [kiến trúc/API](docs/stage1/02_architecture_and_api.md).

**Sau khi cập nhật từ cấu trúc cũ:** dừng các server cũ bằng Ctrl+C, chạy lại `uv sync` và
`npm.cmd ci` theo hướng dẫn trên rồi dùng các lệnh mới. Không cần tạo lại `.venv` nếu đã có.

## Tài liệu

- [Hồ sơ stage 1](docs/stage1/README.md).
- [Đã code chức năng gì ở FE/BE/RAG?](docs/stage1/00_implementation_report.md).
- [Yêu cầu và kế hoạch stage 0](docs/stage0/README.md).

Không dùng bản này cho production: chưa có authentication; API chỉ bind loopback và cấu hình production bị từ chối. Không đưa tài liệu/credentials thật vào Git.
