# Hướng dẫn chạy stage 1 trên máy local

> Hướng dẫn lịch sử của stage 1. Code hiện tại có tài khoản/notebook và cần setup DB theo
> [hướng dẫn stage 2](../stage2/01_local_setup.md); web root nay là ứng dụng login/notebook,
> trang diagnostics chuyển sang `/system`.

## 1. Yêu cầu

- Python 3.12 được khuyến nghị; project hỗ trợ 3.12–3.13.
- Node.js 22.13+; ưu tiên Node 24 LTS. FE dùng React + TypeScript + Vite; máy thực hiện dùng Node 26.13.
- npm đi kèm Node; dùng `npm.cmd` nếu PowerShell chặn `npm.ps1`.
- Docker Desktop/Engine + Compose chỉ cần khi chạy hạ tầng.
- Chạy các lệnh bên dưới tại thư mục gốc chứa `pyproject.toml` và `package.json`.

Không cần GPU, CUDA, Ollama hoặc model để xem dashboard và diagnostics.

## 2. Cài dependencies

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install uv==0.13.10
.\.venv\Scripts\uv.exe sync --extra dev --locked
npm.cmd ci
```

`uv.lock` khóa Python dependencies, `package-lock.json` khóa Node dependencies. Không sửa lockfile bằng tay.

Không bắt buộc activate `.venv`; gọi đúng Python như trên tránh nhầm môi trường.

Nếu chuyển từ cấu trúc cũ: dừng các terminal server cũ bằng Ctrl+C, chạy lại `uv sync`
và `npm.cmd ci`; không cần tạo lại `.venv`. Package Python nay là `backend`, `rag`, `shared`;
workspace FE nằm trong `frontend/`. Các thư mục build/cache cũ không được sử dụng và không đưa vào Git.
Ở máy thực hiện, các thư mục cũ đã được chuyển vào `.local/legacy-stage1/` để giữ bản dự phòng;
không còn `apps/`, `src/` hoặc `migrations/` cũ ở root.

## 3. Chế độ A — chưa có Docker

Có thể chạy ngay FE/BE/RAG để phát triển code:

**Terminal 1 — Backend:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log
```

**Terminal 2 — RAG API:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn rag.main:create_app --factory --host 127.0.0.1 --port 8001 --reload --loop asyncio --no-access-log
```

**Terminal 3 — Frontend:**

```powershell
npm.cmd run dev:web
```

Mở http://127.0.0.1:3000. Không cần tạo `.env` nếu dùng default local.

Hành vi mong đợi:

- FE hiển thị; backend liveness thành công khi BE đang chạy.
- Backend/RAG readiness **503** và checks `not_configured` nếu chưa bật dependencies.
- Không có chức năng upload/chat/login; đây không phải lỗi cài đặt.
- RAG process có thể đang live nhưng backend vẫn ghi RAG dependency chưa bật; phải cấu hình rõ khi dùng hạ tầng.

Có thể dùng `scripts/dev.ps1 -Service backend|rag|web` thay cho lệnh trực tiếp. Mỗi service một terminal; Ctrl+C để dừng.

## 4. Chế độ B — bật hạ tầng Docker

### 4.1. Cấu hình local

```powershell
Copy-Item .env.example .env
```

Sửa `.env`:

- Thay mọi `CHANGE_ME` bằng credential local riêng; không commit.
- `DA_DATABASE_URL` dùng cùng user/password/database với `POSTGRES_*`.
- `DA_SEARCH_PASSWORD` khớp `ELASTIC_PASSWORD`.
- Password chứa ký tự đặc biệt trong DSN phải URL-encode; dùng chuỗi hex ngẫu nhiên để tránh lỗi ban đầu.
- Nếu đổi mapped port, cập nhật tương ứng `DA_*_URL`.
- Object storage root credentials hiện chỉ dùng cho container/console local; API readiness chỉ kiểm tra endpoint health, chưa kiểm tra S3 read/write bằng credentials.

### 4.2. Bật dịch vụ

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core config --quiet
docker compose --env-file .env -f infra/compose.yaml --profile core up -d
```

Profile `core` chạy PostgreSQL, Valkey và storage. Elasticsearch bật thêm:

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core --profile search up -d
docker compose --env-file .env -f infra/compose.yaml --profile core --profile search ps
```

Compose nội suy các credential bắt buộc; hãy điền đủ `.env` dù chưa bật mọi profile.

Port mặc định:

| Dịch vụ | Port host |
|---|---|
| PostgreSQL | 5432 |
| Valkey | 6379 |
| Elasticsearch | 9200 |
| S3-compatible storage | 9000 |
| Storage console | 9001 |

Chỉ bind `127.0.0.1`, không mở ra LAN. Redis không có password và Elasticsearch HTTP TLS tắt **chỉ cho local**; không copy cấu hình sang production.

**Chưa kiểm thử pull/run các image trên máy thực hiện vì chưa có Docker.** Nếu registry/health tool hoặc image compatibility có vấn đề, kiểm tra logs và sửa có chủ đích; không coi YAML parse pass là runtime pass.

### 4.3. Migration

Sau khi PostgreSQL hoạt động và DSN đúng:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

Chỉ có metadata nền, không có bảng user/notebook/source.

### 4.4. Bật dependency checks

Khi các dịch vụ sẵn sàng, đổi trong `.env`:

```dotenv
DA_DATABASE_ENABLED=true
DA_REDIS_ENABLED=true
DA_SEARCH_ENABLED=true
DA_STORAGE_ENABLED=true
DA_RAG_ENABLED=true
```

Khởi động lại BE/RAG để settings mới có hiệu lực. Bật flags không tự khởi động Docker hoặc service.

- RAG ready khi Redis/search/storage thật sự kiểm tra thành công.
- Backend ready khi DB/Redis/storage/RAG ready.
- Kết quả 200 chỉ là `infrastructure_only`; `business_features_ready` luôn false ở stage 1.
- DB probe dùng SELECT 1, chưa kiểm tra nghiệp vụ/schema; migration là bước riêng.

### 4.5. Dừng hạ tầng

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core --profile search down
```

Named volumes được giữ. Không dùng tùy chọn xóa volume trừ khi chủ động muốn mất dữ liệu local.

## 5. Cấu hình frontend

Nếu cần đổi backend:

```powershell
Copy-Item frontend/.env.example frontend/.env.local
```

Sửa `BACKEND_URL`, sau đó restart Vite. Biến này chỉ cấu hình proxy trong process Node của Vite;
không dùng prefix `VITE_` cho URL nội bộ hoặc secret. Browser luôn gọi `/api/v1/system/status`
cùng origin, không gọi DB/search/storage trực tiếp.

Build và xem trước static files:

```powershell
npm.cmd run build:web
npm.cmd run preview:web
```

Mở http://127.0.0.1:3000. Preview dùng proxy để kiểm tra local và không phải server production.
Khi host `frontend/dist/` ở nơi khác phải cấu hình reverse proxy `/api` tới BE,
và SPA fallback về `index.html`. Mẫu tham khảo local tại `infra/nginx.conf.example`
chưa được runtime-test. Không public stage 1 vì chưa có auth.

## 6. Chạy kiểm thử

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run lint:web
npm.cmd run typecheck:web
npm.cmd run test:web
npm.cmd run build:web
```

HTTP smoke sau khi build FE:

```powershell
.\.venv\Scripts\python.exe scripts/smoke.py
.\.venv\Scripts\python.exe scripts/smoke.py --dev
```

Script mở port tạm, tự chạy/dừng các process do nó tạo; không cần Docker và không gọi model.
Mặc định kiểm tra Vite preview của static build; `--dev` kiểm tra dev server.

Integration thật chỉ bật sau khi hạ tầng + RAG đã chạy và flags đúng:

```powershell
$env:DA_RUN_INTEGRATION="1"
.\.venv\Scripts\python.exe -m pytest -m integration -q
Remove-Item Env:DA_RUN_INTEGRATION
```

Không bật biến này cho unit test nếu chưa có hạ tầng.

## 7. Lỗi thường gặp

- **Python không tìm package:** chưa `uv sync`, hoặc gọi Python ngoài `.venv`.
- **PowerShell chặn `.ps1`:** dùng các lệnh Python/`npm.cmd` trực tiếp; không cần đổi execution policy.
- **Readiness 503:** đọc checks; phân biệt disabled, dependency lỗi và ứng dụng thiếu nghiệp vụ.
- **Port đang dùng:** đổi port và URL tương ứng; không tắt process khác không thuộc dự án.
- **`npm ci` báo `EPERM` trên file `.node`:** dừng các server cũ do bạn mở bằng Ctrl+C rồi thử lại;
  Windows có thể đang khóa native DLL. Không tắt antivirus hoặc đổi Windows policy.
- **Windows chặn native package:** không tắt Windows Security/App Control. SQLAlchemy đã chọn dòng 2.0 có Python fallback. Mypy có thể dùng bản build Python thuần được hỗ trợ:

```powershell
.\.venv\Scripts\uv.exe sync --extra dev --locked --no-binary-package mypy --reinstall-package mypy
```

- Nếu tổ chức không cho source build/dependency đó, nhờ admin duyệt hoặc chạy kiểm thử trên môi trường Linux được phép; không lách chính sách.
- **Elasticsearch không khởi động:** kiểm tra RAM, logs và yêu cầu kernel/WSL của image; không tự áp dụng thay đổi hệ thống trước khi hiểu và được phép.
