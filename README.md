# Nền tảng trợ lý tài liệu AI

**Stage 3: upload, xử lý nền và quản lý tài liệu trong notebook riêng**, dành cho phát triển local.

## Đã có gì?

- **FE:** React + TypeScript + Vite; login, notebook CRUD/tìm tên/phân trang, admin users,
  quản lý phiên; upload, trạng thái tài liệu, cancel/retry, rename/download/delete và text/chunk previews.
- **BE:** FastAPI; auth/session/refresh/revoke, Argon2id, cookie/CSRF, quản lý user và notebook
  theo owner; source API có validation/quota/idempotency, CSRF và xóa có tombstone.
- **Xử lý nền:** DB outbox → Celery/Valkey, lease/heartbeat/recovery và object cleanup;
  parser PDF text/TXT/Markdown trong `rag/ingestion/`, có subprocess timeout.
- **RAG HTTP API:** diagnostics/readiness; không phải cổng upload của browser và chưa có hỏi đáp AI.
- **DB:** SQLAlchemy + Alembic; foundation metadata, users, sessions, refresh digests,
  login counters, notebooks, sources/versions/chunks, jobs/outbox và object ledger. Chưa có bảng chat.
- **Hạ tầng:** Compose cho PostgreSQL, Valkey, Elasticsearch và object storage; FE/BE/RAG chạy local.
- **Chất lượng:** tests Python/FE, Chrome E2E local, HTTP smoke, type checking/lint, lockfiles và CI.

**Chưa có:** OCR/Office, embedding/search nội dung, chat/streaming/citation, summary, chia sẻ,
SSO/MFA/password recovery hoặc model endpoint. Data contracts không phải pipeline RAG đã triển khai.
Local đã kiểm thử với SQLite, PostgreSQL/Valkey/S3/Celery thật trong môi trường tạm và Chrome E2E.
Migration/schema, quyền owner/admin, idempotency và các trường hợp job recovery/xóa đã được kiểm tra;
chưa nghiệm thu production hoặc toàn bộ hạ tầng RAG.

## Bắt đầu

Xem [hướng dẫn chạy stage 3](docs/stage3/01_local_setup.md), gồm cấu hình private storage, migration
và **4 terminal BE/worker/dispatcher/FE**. Cài dependencies tại root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install uv==0.13.10
.\.venv\Scripts\uv.exe sync --extra dev --locked
npm.cmd ci
```

Nếu đã có `.venv`, không cần tạo lại. Dùng PostgreSQL cho pipeline stage 3;
SQLite chỉ dành cho thử tài khoản/notebook hoặc unit/dev đơn giản. Bật
`DA_DATABASE_ENABLED=true` và cấu hình DSN trong `.env` theo hướng dẫn. Không ghi đè `.env` đã có.
Sau đó:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.cli bootstrap-admin --username admin --display-name "Quản trị viên"
```

Bootstrap chỉ một lần, password nhập tại prompt; không có tài khoản/password mặc định.
Các lệnh dưới đây mở phần tài khoản/notebook bằng **hai terminal** BE/FE tại thư mục gốc.
Để dùng upload cần bật ingestion và chạy thêm worker/dispatcher theo hướng dẫn stage 3:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log --no-proxy-headers
```

```powershell
npm.cmd run dev:web
```

RAG HTTP API chạy riêng nếu cần kiểm tra diagnostics, không bắt buộc cho auth/notebook/ingestion:

```powershell
.\.venv\Scripts\python.exe -m uvicorn rag.main:create_app --factory --host 127.0.0.1 --port 8001 --reload --loop asyncio --no-access-log --no-proxy-headers
```

Các lệnh trên không yêu cầu chạy file `.ps1`. Có wrapper `scripts/dev.ps1` khi chính sách máy cho phép, nhưng máy thực hiện hiện chặn PowerShell scripts; không cần thay execution policy.

| Thành phần | Địa chỉ local |
|---|---|
| FE | http://127.0.0.1:3000 |
| Backend Swagger | http://127.0.0.1:8000/docs |
| RAG Swagger | http://127.0.0.1:8001/docs |

Mở web để đăng nhập, hoặc `/system` để xem diagnostics. Chỉ thử tài khoản/notebook với SQLite thì
không bắt buộc Docker; upload stage 3 cần DB, Valkey/S3 và worker/dispatcher theo hướng dẫn.
Auth/notebook cần DB có migration; DB chưa sẵn sàng trả 503, không tạo dữ liệu giả.
`/health/ready` kiểm tra bộ hạ tầng đầy đủ nên có thể vẫn 503 khi auth/notebook đang hoạt động.

## Cấu trúc

```text
frontend/       React + TypeScript + Vite, accounts/notebooks/sources UI, unit và E2E tests
backend/        FastAPI accounts/notebooks/sources, jobs/worker/dispatcher, CLI và diagnostics
rag/            Parser library text-first + FastAPI diagnostics; chưa retrieval/model/chat
shared/         Python contracts, settings, health, logs và DB dùng chung
infra/          Compose, migrations và ví dụ reverse proxy
tests/          Python unit/ASGI/migration/integration opt-in
scripts/        Dev/check PowerShell và HTTP smoke test
docs/           Tài liệu và báo cáo stage 0–3
```

Backend chia theo nghiệp vụ `auth/`, `users/`, `notebooks/`, `sources/`, `jobs/`, `system/`, với `core/` và `db/`
dùng chung nội bộ. Xem [quy ước cấu trúc backend](backend/README.md).
Giữ API/lệnh khởi động stage 2, bổ sung source API và worker/dispatcher stage 3.

FE gọi `/api/v1/*` trên BE qua Vite proxy. Không có API server trong FE; không lưu bearer token
hoặc password trong localStorage/sessionStorage.
Khi build, static files nằm ở `frontend/dist/`; dùng `npm.cmd run preview:web` để kiểm tra local,
không dùng preview làm production server. Khi host static cần reverse proxy `/api` riêng;
xem [API và bảo mật stage 3](docs/stage3/02_api_and_security.md).

**Sau khi cập nhật từ cấu trúc cũ:** dừng các server cũ bằng Ctrl+C, chạy lại `uv sync` và
`npm.cmd ci` theo hướng dẫn trên rồi dùng các lệnh mới. Không cần tạo lại `.venv` nếu đã có.

## Tài liệu

- [Hồ sơ stage 3 hiện tại](docs/stage3/README.md).
- [Stage 3 làm gì; FE/BE/worker đã code gì?](docs/stage3/00_implementation_report.md).
- [Kiểm thử stage 3 và phần chưa kiểm chứng](docs/stage3/03_test_report.md).
- [Hồ sơ stage 2 — snapshot tài khoản/notebook](docs/stage2/README.md).
- [Kết quả rà soát độ ổn định stage 2](docs/stage2/04_stability_review.md).
- [Hồ sơ stage 1 — snapshot nền trước stage 2](docs/stage1/README.md).
- [Yêu cầu và kế hoạch stage 0](docs/stage0/README.md).

Không dùng bản này cho production: có auth nhưng chưa security/deployment review; API vẫn chỉ
bind loopback, cấu hình production bị từ chối. Cookie không Secure chỉ cho local HTTP.
Không đưa tài liệu/credentials thật vào Git.
