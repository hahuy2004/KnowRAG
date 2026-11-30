# PostgreSQL local đang dùng cho ứng dụng

**Thiết lập ngày:** 30/11/2026, theo yêu cầu chạy PostgreSQL thường trực cho môi trường dev.
Đây là database local thực, **khác các container synthetic tạm của smoke tests**.

## Trạng thái đã xác nhận

| Thành phần | Giá trị |
|---|---|
| Container Compose | `infra-postgres-1` |
| Image | `postgres:17.7-alpine` |
| Địa chỉ local | `127.0.0.1:5432` |
| Database / database user | `assistant` / `assistant` |
| Health | `healthy` tại thời điểm bàn giao |
| Volume giữ dữ liệu | `infra_postgres_data` → `/var/lib/postgresql/data` |
| Restart policy | `unless-stopped` |
| Migration | `0002_accounts_notebooks` |
| Kết nối/schema check | DB probe và `alembic check` đạt |
| Sau restart/recreate container | Migration và foundation record vẫn còn trên volume |

`.env` đã được tạo từ `.env.example` vì trước đó chưa tồn tại. Mật khẩu DB ngẫu nhiên được lưu
local, không in ra chat/log, không nằm trong tài liệu này và được Git ignore. `DA_DATABASE_ENABLED=true`;
Redis/search/storage/RAG vẫn tắt. Không tạo tài khoản hoặc notebook mẫu trong database này.

Đây không phải triển khai production. Docker Desktop/Engine phải chạy thì PostgreSQL mới chạy;
`unless-stopped` không tự bật Docker Desktop hoặc thay thiết lập khởi động của Windows.

## Tạo admin ứng dụng lần đầu

Database user `assistant` **không phải** tài khoản đăng nhập web.
Mật khẩu admin web do bạn tự đặt trong terminal tương tác, không có mật khẩu mặc định:

```powershell
cd E:\Project\RAG_Memo
.\.venv\Scripts\python.exe -m backend.cli bootstrap-admin --username admin --display-name "Quản trị viên"
```

Nhập và xác nhận password 12–128 ký tự. Không chạy bootstrap lại khi đã có admin;
lệnh sẽ không tự ghi đè hoặc reset tài khoản cũ.

Sau đó chạy BE/FE theo [hướng dẫn stage 2](01_local_setup.md). Nếu BE đã mở trước khi tạo `.env`,
dừng rồi chạy lại BE để settings mới được đọc.

## Quản lý PostgreSQL

Chạy từ root dự án, không ghi đè `.env` đã có:

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core ps postgres
docker compose --env-file .env -f infra/compose.yaml --profile core up -d --wait postgres
```

Dừng riêng PostgreSQL khi không dùng:

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile core stop postgres
```

Volume vẫn giữ dữ liệu. **Không dùng `down -v`, xóa volume, downgrade hoặc reset database**
nếu chưa chủ động muốn mất dữ liệu và có backup phù hợp.

Đừng thay `POSTGRES_PASSWORD` trong `.env` rồi nghĩ password trong volume tự đổi:
biến khởi tạo chỉ áp dụng khi PostgreSQL tạo database cluster lần đầu.
