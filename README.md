# Nền tảng trợ lý tài liệu AI

**Stage 2: tài khoản, phiên đăng nhập và notebook cá nhân**, dành cho phát triển local.

## Đã có gì?

- **FE:** React + TypeScript + Vite; login, notebook CRUD/tìm tên/phân trang, admin users,
  quản lý phiên và trang chẩn đoán hệ thống.
- **BE:** FastAPI; auth/session/refresh/revoke, Argon2id, cookie/CSRF, quản lý user và notebook
  theo owner; giữ các API diagnostics và request ID stage 1.
- **RAG API:** service riêng, diagnostics và readiness search/Redis/storage; chưa có pipeline RAG.
- **DB:** SQLAlchemy + Alembic; foundation metadata, users, sessions, refresh digests,
  login counters và notebooks. Chưa có bảng tài liệu/chat.
- **Hạ tầng:** Compose cho PostgreSQL, Valkey, Elasticsearch và object storage; FE/BE/RAG chạy local.
- **Chất lượng:** tests Python/FE, Chrome E2E local, HTTP smoke, type checking/lint, lockfiles và CI.

**Chưa có:** upload/parsing, embedding/search nội dung, chat/streaming/citation, summary, chia sẻ,
SSO/MFA/password recovery hoặc model endpoint. Data contracts không phải pipeline RAG đã triển khai.
Local đã kiểm thử với SQLite và PostgreSQL tạm trong Docker, có Chrome E2E thật.
PostgreSQL migration/schema, quyền owner và một tình huống refresh đồng thời đã đạt;
chưa nghiệm thu production hoặc toàn bộ hạ tầng RAG.

## Bắt đầu

Xem [hướng dẫn chạy stage 2](docs/stage2/01_local_setup.md). Cài dependencies tại root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install uv==0.13.10
.\.venv\Scripts\uv.exe sync --extra dev --locked
npm.cmd ci
```

Nếu đã có `.venv`, không cần tạo lại. Chọn SQLite local hoặc PostgreSQL, bật
`DA_DATABASE_ENABLED=true` và cấu hình DSN trong `.env` theo hướng dẫn. Không ghi đè `.env` đã có.
Sau đó:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.cli bootstrap-admin --username admin --display-name "Quản trị viên"
```

Bootstrap chỉ một lần, password nhập tại prompt; không có tài khoản/password mặc định.
Mở **hai terminal** BE/FE tại thư mục gốc:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log --no-proxy-headers
```

```powershell
npm.cmd run dev:web
```

RAG chạy riêng nếu cần kiểm tra nền, không bắt buộc cho auth/notebook:

```powershell
.\.venv\Scripts\python.exe -m uvicorn rag.main:create_app --factory --host 127.0.0.1 --port 8001 --reload --loop asyncio --no-access-log --no-proxy-headers
```

Các lệnh trên không yêu cầu chạy file `.ps1`. Có wrapper `scripts/dev.ps1` khi chính sách máy cho phép, nhưng máy thực hiện hiện chặn PowerShell scripts; không cần thay execution policy.

| Thành phần | Địa chỉ local |
|---|---|
| FE | http://127.0.0.1:3000 |
| Backend Swagger | http://127.0.0.1:8000/docs |
| RAG Swagger | http://127.0.0.1:8001/docs |

Mở web để đăng nhập, hoặc `/system` để xem diagnostics. Không cần Docker nếu dùng SQLite local.
Auth/notebook cần DB có migration; DB chưa sẵn sàng trả 503, không tạo dữ liệu giả.
`/health/ready` kiểm tra bộ hạ tầng đầy đủ nên có thể vẫn 503 khi auth/notebook đang hoạt động.

## Cấu trúc

```text
frontend/       React + TypeScript + Vite, auth/notebook/admin UI, unit và E2E tests
backend/        FastAPI auth, sessions, user administration, notebooks, CLI và diagnostics
rag/            FastAPI RAG skeleton, chưa xử lý tài liệu/model
shared/         Python contracts, settings, health, logs và DB dùng chung
infra/          Compose, migrations và ví dụ reverse proxy
tests/          Python unit/ASGI/migration/integration opt-in
scripts/        Dev/check PowerShell và HTTP smoke test
docs/           Tài liệu stage 0, stage 1 và stage 2
```

Backend chia theo nghiệp vụ `auth/`, `users/`, `notebooks/`, `system/`, với `core/` và `db/`
dùng chung nội bộ. Xem [quy ước cấu trúc backend](backend/README.md). API và lệnh chạy không đổi.

FE gọi `/api/v1/*` trên BE qua Vite proxy. Không có API server trong FE; không lưu bearer token
hoặc password trong localStorage/sessionStorage.
Khi build, static files nằm ở `frontend/dist/`; dùng `npm.cmd run preview:web` để kiểm tra local,
không dùng preview làm production server. Khi host static cần reverse proxy `/api` riêng;
xem [API và bảo mật stage 2](docs/stage2/02_api_and_security.md).

**Sau khi cập nhật từ cấu trúc cũ:** dừng các server cũ bằng Ctrl+C, chạy lại `uv sync` và
`npm.cmd ci` theo hướng dẫn trên rồi dùng các lệnh mới. Không cần tạo lại `.venv` nếu đã có.

## Tài liệu

- [Hồ sơ stage 2 hiện tại](docs/stage2/README.md).
- [Stage 2 làm gì; FE/BE đã code gì?](docs/stage2/00_implementation_report.md).
- [Bằng chứng kiểm thử và phần chưa kiểm chứng](docs/stage2/03_test_report.md).
- [Kết quả rà soát độ ổn định stage 2](docs/stage2/04_stability_review.md).
- [Hồ sơ stage 1 — snapshot nền trước stage 2](docs/stage1/README.md).
- [Yêu cầu và kế hoạch stage 0](docs/stage0/README.md).

Không dùng bản này cho production: có auth nhưng chưa security/deployment review; API vẫn chỉ
bind loopback, cấu hình production bị từ chối. Cookie không Secure chỉ cho local HTTP.
Không đưa tài liệu/credentials thật vào Git.
