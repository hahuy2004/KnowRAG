# Chạy Stage 3 trên Windows

## Stage này cần chạy những gì?

FE và BE như stage 2, thêm **Celery worker + dispatcher**, cùng PostgreSQL, Valkey và object storage.
Không cần model, Elasticsearch hoặc RAG HTTP API cho luồng upload/trích xuất.

Các lệnh dưới đây chạy tại:

```powershell
cd E:\Project\RAG_Memo
```

## 1. Dependencies

Giữ `.venv` hiện có, không tạo lại admin hoặc ghi đè `.env`:

```powershell
.\.venv\Scripts\uv.exe sync --extra dev --locked
npm.cmd ci
```

Dependency mới được pin trong `uv.lock`: Celery/Redis transport, boto3, PyMuPDF,
python-multipart và markdown-it-py. PyMuPDF và bản phân phối storage cần review AGPL/commercial
license trước production. Stage 3 không tự tải model hoặc gửi tài liệu sang provider ngoài.

## 2. Cấu hình `.env` hiện có

Mở bằng `notepad .env`. Giữ nguyên `POSTGRES_*` và `DA_DATABASE_URL` đang dùng;
thêm/cập nhật các dòng stage 3 từ `.env.example`:

```dotenv
DA_DATABASE_ENABLED=true
DA_INGESTION_ENABLED=true
DA_REDIS_ENABLED=true
DA_REDIS_URL=redis://127.0.0.1:6379/0
DA_STORAGE_ENABLED=true
DA_STORAGE_URL=http://127.0.0.1:9000
DA_STORAGE_BUCKET=knowrag-documents
DA_STORAGE_ACCESS_KEY=YOUR_LOCAL_MINIO_USER
DA_STORAGE_SECRET_KEY=YOUR_LOCAL_MINIO_PASSWORD
DA_COOKIE_SECURE=false
```

**Không dùng nguyên placeholder.** `DA_STORAGE_ACCESS_KEY` phải khớp `MINIO_ROOT_USER`;
`DA_STORAGE_SECRET_KEY` phải khớp `MINIO_ROOT_PASSWORD` trong chính `.env` của bạn.
Không đưa nội dung file hoặc secret lên Git/chat. Đây là credential dev; production cần account/policy riêng.
Không thay password của PostgreSQL volume hiện có để cố “khởi tạo lại”.

`DA_*_ENABLED` cho DB/Redis/storage chủ yếu bật health probes; `DA_INGESTION_ENABLED` là cờ bật API/worker nghiệp vụ.
Thông báo capability “đã code” không có nghĩa các dịch vụ đang sẵn sàng.

## 3. Bật hạ tầng, backup và migrate

Docker Desktop/Engine phải đang chạy:

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core up -d --wait postgres redis storage
```

Lệnh giữ named volumes. Không chạy `down -v`, xóa volume hay reset DB.

**Với DB đã có dữ liệu, backup trước migration.** Ví dụ cho container/database/user local đã dựng ở stage 2:

```powershell
New-Item -ItemType Directory -Force .local/backups | Out-Null
$stamp = Get-Date -Format yyyyMMdd-HHmmss
docker exec infra-postgres-1 pg_dump -U assistant -d assistant -Fc -f "/tmp/before-stage3-$stamp.dump"
docker cp "infra-postgres-1:/tmp/before-stage3-$stamp.dump" ".local/backups/before-stage3-$stamp.dump"
```

Nếu bạn dùng tên khác, thay container/database/user tương ứng. Kiểm tra exit code từng lệnh;
không coi file backup tồn tại là đã kiểm chứng restore. Không redirect dump nhị phân qua PowerShell text pipeline.

Sau đó:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m backend.jobs.cli init-storage
```

Head mong đợi: `0003_document_ingestion`. `init-storage` tạo/kiểm tra bucket riêng,
không bật anonymous access; từ chối bucket đã có custom/public policy thay vì tự xóa policy.
Không cần bootstrap admin lại nếu stage 2 đã có tài khoản.

## 4. Mở 4 terminal tại root dự án

### Terminal 1 — Backend

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000 --reload --loop asyncio --no-access-log --no-proxy-headers
```

### Terminal 2 — Celery worker

```powershell
.\.venv\Scripts\python.exe -m celery -A backend.jobs.celery_app:app worker --pool=solo --concurrency=1 --loglevel=WARNING --without-gossip --without-mingle
```

Windows dùng `solo` cho dev. Không dùng `prefork` trên Windows và không xem cấu hình này là worker production được chứng nhận.
Queue mặc định là `knowrag-ingestion`; worker và dispatcher phải dùng cùng `.env`.

### Terminal 3 — Dispatcher/reconciler

```powershell
.\.venv\Scripts\python.exe -m backend.jobs.dispatcher
```

Dispatcher gửi outbox, phục hồi job hết lease và dọn object. Có worker nhưng thiếu dispatcher
thì upload có thể nằm ở “Đang chờ”. Có dispatcher nhưng thiếu worker cũng không thể parse.

### Terminal 4 — Frontend

```powershell
npm.cmd run dev:web
```

Mở **http://127.0.0.1:3000**, đăng nhập tài khoản cũ, mở notebook và chọn tài liệu.
Không trộn `localhost` với `127.0.0.1` khi thử phiên/cookie.

Nhấn Ctrl+C từng terminal để dừng; tắt riêng dịch vụ khi không dùng:

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core stop redis storage
```

PostgreSQL/volumes vẫn giữ dữ liệu. Không dừng DB khi các thao tác ghi đang chạy nếu chưa có chủ đích.

## 5. Thử chức năng

1. Upload TXT/MD UTF-8 hoặc PDF có chữ.
2. Theo dõi “Đang chờ” → “Đang xử lý” → “Đã trích xuất”.
3. Mở “Xem nội dung”, đổi giữa chunks và văn bản trích xuất; kiểm tra trang/section.
4. Đổi tên/tải xuống, hủy hoặc retry file lỗi; xóa cần xác nhận.
5. PDF scan được báo cần OCR; đây là giới hạn có chủ đích, không phải đã có OCR.
6. Đăng nhập user khác trong browser context riêng; không được đọc nguồn notebook của người trước,
   kể cả đăng nhập admin.

## 6. Kiểm tra và xử lý sự cố

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run test:web
npm.cmd run build:web
```

Integration synthetic riêng, cần Docker và 3 image đã pull:

```powershell
docker pull postgres:17.7-alpine
docker pull valkey/valkey:8.1.4-alpine
docker pull pgsty/minio:RELEASE.2026-08-04T00-00-00Z
.\.venv\Scripts\python.exe scripts/smoke_stage3.py --regression --browser --browser-channel chrome
```

Nếu không có Chrome, cài browser Playwright và bỏ `--browser-channel chrome`.
Smoke tạo/xóa **container riêng**, không chạy trên DB/volume `.env` của bạn.

| Hiện tượng | Kiểm tra |
|---|---|
| 503 khi mở nguồn | Đã bật ingestion, migrate head và BE đọc `.env` mới chưa? |
| Upload báo kho file lỗi | Endpoint/credentials/bucket; chạy `init-storage`, không gửi password vào báo lỗi |
| Queued lâu | Dispatcher, worker, queue và Redis URL có giống nhau? |
| `worker_lost` | Lease 120 giây hết, dispatcher tự thử lại tối đa 3 lần; kiểm tra worker/DB |
| File đã xóa vẫn còn trong storage | Truy cập bị chặn ngay; cleanup có grace 300 giây và cần dispatcher/storage hoạt động |
| Scan/encrypted/empty lỗi | Dùng PDF có chữ/không mật khẩu hoặc TXT/MD hợp lệ; retry không tự thêm OCR |
| `/health/ready` còn 503 | Readiness tổng hợp vẫn gồm RAG diagnostics không bắt buộc cho stage 3; không dùng nó làm dấu hiệu duy nhất của ingestion |

Trong lần build này, chỉ môi trường kiểm thử được khởi chạy tự động. DB ứng dụng, cấu hình thật
và dịch vụ stage 3 thường trực cần được thiết lập theo các bước trên; không có dữ liệu mẫu được chèn vào DB của bạn.
