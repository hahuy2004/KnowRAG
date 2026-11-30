# Cách chạy Stage 2 trên Windows

## 1. Cài dependencies và giữ cấu hình cũ

Chạy tại thư mục gốc dự án. Dừng các terminal server cũ bằng Ctrl+C trước khi cập nhật:

```powershell
.\.venv\Scripts\uv.exe sync --extra dev --locked
npm.cmd ci
```

Nếu chưa có `.venv`, xem bước bootstrap Python trong [hướng dẫn stage 1](../stage1/01_local_setup.md).
Không cần activate `.venv` hoặc đổi ExecutionPolicy. Nếu `npm ci` gặp `EPERM` do file native
đang bị giữ, dừng các server do bạn mở rồi thử lại; không tắt Windows Security.

**Chỉ khi chưa có `.env`:**

```powershell
Copy-Item .env.example .env
```

Nếu `.env` đã tồn tại, sửa có chủ đích; không ghi đè credentials hoặc cấu hình của bạn.

## 2. Chọn database

### A. Chạy nhanh local bằng SQLite, không cần Docker

Chỉ dành phát triển; không dùng để kết luận PostgreSQL đã pass. Tạo thư mục:

```powershell
New-Item -ItemType Directory -Force .local
```

Sửa các dòng tương ứng trong `.env`:

```dotenv
DA_ENVIRONMENT=development
DA_DATABASE_URL=sqlite+aiosqlite:///.local/development.db
DA_DATABASE_ENABLED=true
DA_COOKIE_SECURE=false
DA_ACCESS_TTL_SECONDS=900
DA_SESSION_TTL_SECONDS=604800
DA_CORS_ORIGINS=["http://localhost:3000","http://127.0.0.1:3000"]
```

Giữ các flag Redis/search/storage/RAG false nếu chưa chạy các dịch vụ đó.
`aiosqlite` có trong dependencies `dev`. Database/credentials không được đưa lên Git.

### B. PostgreSQL local bằng Docker

Docker CLI không đồng nghĩa Engine đã chạy. Mở Docker Desktop theo chính sách máy của bạn,
đợi Engine sẵn sàng rồi kiểm tra `docker info`. Không cần tải model.

Điền credential local riêng trong `.env`: `POSTGRES_*`, `DA_DATABASE_URL`; thay mọi `CHANGE_ME`.
Đừng dán credentials thật vào docs hoặc chat. Nếu chỉ cần PostgreSQL:

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core up -d postgres
```

Thiết lập `DA_DATABASE_ENABLED=true`, DSN ví dụ cấu trúc:

```dotenv
DA_DATABASE_URL=postgresql+asyncpg://assistant:CHANGE_ME@127.0.0.1:5432/assistant
```

`CHANGE_ME` chỉ là placeholder, không phải mật khẩu thực. Thay bằng credential khớp container;
password có ký tự đặc biệt phải URL-encode trong DSN. Các credential bắt buộc khác trong Compose
vẫn cần được điền để nội suy cấu hình, dù không bật tất cả service.

**Cập nhật 30/11/2026:** Docker Engine đã hoạt động, PostgreSQL đã được kiểm chứng bằng
container tạm riêng qua migration/schema, HTTP và Chrome E2E. Điều này không tự cấu hình
`.env` hoặc để PostgreSQL chạy thường trực cho ứng dụng của bạn.
Không dùng container có dữ liệu quan trọng để thử downgrade.

## 3. Migration và tạo admin đầu tiên

Cả SQLite và PostgreSQL đều cần migration rõ ràng:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

Revision mong đợi: `0002_accounts_notebooks`.

Tạo admin **một lần**, trong terminal tương tác:

```powershell
.\.venv\Scripts\python.exe -m backend.cli bootstrap-admin --username admin --display-name "Quản trị viên"
```

Nhập và xác nhận password 12–128 ký tự tại prompt không echo. Không có password mặc định,
không truyền password trong command-line, không tạo admin khi API startup.
Nếu đã có admin hoặc bootstrap marker, lệnh từ chối; không tự reset hoặc ghi đè tài khoản cũ.

## 4. Chạy BE và FE ở hai terminal

**Terminal 1 — Backend, tại root:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log --no-proxy-headers
```

**Terminal 2 — Frontend, tại root:**

```powershell
npm.cmd run dev:web
```

Mở **http://127.0.0.1:3000**. Dùng thống nhất hostname, không đổi qua lại `localhost` và
`127.0.0.1` khi đang đăng nhập vì cookie host-only không dùng chung giữa hai hostname.

Luồng thử:

1. Đăng nhập admin vừa tạo.
2. Vào **Quản lý tài khoản**, tạo user thường; giao password qua kênh riêng an toàn.
3. Tạo notebook cá nhân của admin để thử.
4. Dùng browser profile/incognito khác đăng nhập user.
5. Tạo/sửa/xóa notebook của user; không thể mở notebook của admin bằng cách đổi ID.
6. Vào **Phiên đăng nhập** để thu hồi phiên hoặc bấm **Đăng xuất**.

Swagger: http://127.0.0.1:8000/docs. Cookie/Origin/CSRF vẫn được kiểm tra với Swagger/curl;
việc API xuất hiện trong Swagger không bypass xác thực.

RAG **không bắt buộc chạy** cho auth/notebook. Nếu muốn mở riêng:

```powershell
.\.venv\Scripts\python.exe -m uvicorn rag.main:create_app --factory --host 127.0.0.1 --port 8001 --reload --loop asyncio --no-access-log --no-proxy-headers
```

## 5. Trang và cấu hình FE

| Đường dẫn | Màn hình |
|---|---|
| `/login` | Đăng nhập |
| `/notebooks` | Notebook của mình |
| `/notebooks/:id` | Chi tiết/sửa/xóa và khung notebook |
| `/sessions` | Phiên còn hiệu lực và thu hồi |
| `/admin/users` | Quản lý tài khoản, chỉ admin |
| `/system` | Diagnostics stage 1–2, public local |

Vite chuyển `/api` sang BE. Muốn đổi BE, tạo `frontend/.env.local` từ `frontend/.env.example`,
sửa `BACKEND_URL` rồi restart Vite. Biến này chỉ dùng trong Node proxy, không dùng prefix
`VITE_` cho secret. Build static cần reverse proxy riêng như stage 1.

## 6. Bảo trì phiên hết hạn

```powershell
.\.venv\Scripts\python.exe -m backend.cli purge-expired-sessions
```

Lệnh chỉ xóa session đã quá thời hạn tuyệt đối, refresh digests tương ứng và login buckets
hết hạn. Phiên còn hiệu lực và notebook/user không bị xóa. Session bị revoke nhưng chưa hết
TTL vẫn được giữ đến khi hết hạn. Chưa có scheduler tự chạy lệnh này.

## 7. Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run lint:web
npm.cmd run typecheck:web
npm.cmd run test:web
npm.cmd run build:web
.\.venv\Scripts\python.exe scripts/smoke.py
.\.venv\Scripts\python.exe scripts/smoke_stage2.py
```

Chrome thật đã cài trên máy, không cần tải browser mới:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_stage2.py --browser --browser-channel chrome
```

Để kiểm tra PostgreSQL thật trong container **tạm riêng**, sau khi Engine đã hoạt động:

```powershell
docker pull postgres:17.7-alpine
.\.venv\Scripts\python.exe scripts/smoke_stage2.py --postgres --browser --browser-channel chrome
```

`--postgres` tạo container có tên riêng, password ngẫu nhiên, port loopback ngẫu nhiên và tmpfs,
chạy migration roundtrip/schema check **trước khi seed test data**, kiểm tra refresh đồng thời,
rồi dọn đúng container đó. Không dùng `.env`, không downgrade DB có sẵn, không tạo volume có tên.
Image vừa pull được giữ lại trong Docker cache. Không dùng tùy chọn này để kiểm tra database thật
có dữ liệu; nó chỉ dùng DB synthetic do script tạo.

Rà soát sâu với hai worker (đã chạy local hai lần liên tiếp):

```powershell
.\.venv\Scripts\python.exe scripts/smoke_stage2.py --postgres --regression --workers 2 --browser --browser-channel chrome
```

`--regression` tạo database con ngẫu nhiên trong đúng container test để chạy bộ test tài khoản,
thử login burst, refresh/disable và PUT/DELETE đồng thời, pause/unpause DB và restart BE.
Nó chỉ dừng/pause process/container do chính script tạo; không dùng DB hoặc server hiện có.
Không tự đặt các biến `DA_STAGE2_TEST_*` trỏ tới server có dữ liệu thật.

Giữ `--no-proxy-headers` trong lệnh chạy local để IP rate-limit không bị đổi bằng
`X-Forwarded-For` do browser gửi. Deploy sau này cần thiết kế trusted proxy riêng.

Có thể đổi channel thành `msedge` nếu dùng Edge đã cài. Với Chromium do Playwright quản lý,
cài riêng khi bạn cho phép tải browser rồi chạy `--browser` không chỉ định channel.
CI được cấu hình cài Chromium; kết quả CI remote chưa được xác minh trong lần build này.

Smoke mặc định tạo SQLite tạm; `--postgres` dùng container PostgreSQL tạm. Credentials random chỉ trong bộ nhớ/environment của test,
mở port tạm và dừng các process của chính nó. **Không tác động database `.env` của bạn**
và không gọi model. Không chạy trực tiếp E2E trên database có dữ liệu thật.

## 8. Phân biệt lỗi với hành vi đúng

- **503 ở login/notebook:** DB chưa bật, không kết nối được hoặc chưa migrate.
- **503 ở `/health/ready`:** có thể do Redis/RAG/storage chưa bật; không đồng nghĩa auth/notebook hỏng.
- **401:** access/refresh hết hạn, sai thông tin login, phiên bị revoke hoặc refresh replay.
- **403 khi ghi:** thiếu/sai Origin hoặc CSRF, hoặc tài khoản không có quyền admin.
- **404 khi đổi notebook ID:** không tồn tại hoặc không thuộc user; admin cũng không được bypass.
- **429 login:** đợi hết cửa sổ 5 phút; đừng xóa DB để vượt giới hạn.
- **Hai tab refresh đồng thời:** browser có Web Locks được phối hợp; fallback hoặc mất response sau
  rotation có thể làm replay detection yêu cầu đăng nhập lại.

Stage 2 chưa hỗ trợ production. Cookie `Secure=false` chỉ cho loopback HTTP; chưa có TLS,
email xác minh/reset mật khẩu, MFA/SSO, backup/restore hoặc bảo đảm vận hành production.
