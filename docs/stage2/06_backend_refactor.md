# Tổ chức lại backend theo nghiệp vụ

**Ngày:** 30/11/2026 · **Phạm vi:** refactor cấu trúc Python của stage 2.

## Thực hiện việc gì?

Chuyển backend từ các file phẳng sang module nghiệp vụ để dễ phát triển các stage tiếp theo.
Tách phần HTTP, schemas và xử lý nghiệp vụ; giữ API, quyền truy cập, DB và lệnh chạy hiện có.
Không bổ sung chức năng sản phẩm mới. FE và RAG không đổi logic.

Chi tiết cây thư mục và quy ước: [backend/README.md](../../backend/README.md).

## Các phần đã tổ chức lại

| Phần | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| `backend/auth/` | Router, schemas và service cho login, refresh, logout, phiên và limiter | Auth service vẫn gắn với Request/cookie; chưa tách domain hoàn toàn độc lập HTTP |
| `backend/users/` | Router, schemas và service cho admin quản lý user | Không đổi role/quyền; mọi route vẫn yêu cầu Admin |
| `backend/notebooks/` | Router, schemas và service cho notebook CRUD/search/pagination | Giữ owner-only và row locks; admin không đọc notebook của user khác |
| `backend/system/` | Router snapshot trạng thái hệ thống | Module nhỏ nên chưa cần service/schema riêng |
| `backend/core/` | Security, identity/role dependencies và input primitives | Settings/hạ tầng chung BE/RAG vẫn ở `shared/` |
| `backend/db/` | Models và lifecycle/session dependency | Models còn một file nhỏ; chưa cần repository layer |
| Imports, Alembic và smoke scripts | Trỏ sang module mới, kể cả subprocess seed và monkeypatch test | Không đổi migration history hoặc tạo migration mới |

Các file phẳng cũ được chuyển/tách, không giữ compatibility shim không cần thiết.
`main.py` và `cli.py` vẫn ở root backend. Hồ sơ stage 1 là snapshot lịch sử, không sửa đường dẫn cũ trong snapshot.

## Kiểm chứng sau refactor

| Kiểm tra | Kết quả thực chạy |
|---|---|
| So sánh OpenAPI trước/sau | Giống hệt: 15 paths, operation IDs, schemas và metadata |
| Python pytest toàn bộ | 74 đạt, 2 integration test toàn hạ tầng skip |
| Ruff / mypy | Đạt |
| FE Vitest / Vite build | 28 test đạt; build đạt |
| CLI `python -m backend.cli --help` | Đạt, giữ các subcommand |
| Foundation HTTP smoke | Đạt, gồm FE proxy/BE và RAG liveness |
| PostgreSQL deep regression, 2 worker | 24 test stage 2 đạt; HTTP, concurrent refresh, burst limiter, selected mutation races, DB outage/recovery và giữ phiên qua restart BE đạt |
| Migration trên PostgreSQL tạm | Upgrade/downgrade/upgrade và schema check đạt |
| Chrome E2E | 3 bài đạt, gồm CRUD/phân quyền và nhiều tab |
| Dọn tài nguyên test | Container tạm đã dọn; PostgreSQL ứng dụng `infra-postgres-1` vẫn healthy |
| Server dev đang chạy | OpenAPI BE cổng 8000 trùng baseline; FE proxy cổng 3000 trả system info 200 |

Lệnh tái kiểm tra sâu:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_stage2.py --postgres --regression --workers 2 --browser --browser-channel chrome
```

Smoke dùng container PostgreSQL riêng, port ngẫu nhiên và database synthetic, không reset
`.env`, tài khoản, volume hoặc DB của ứng dụng. Có tăng kiểm tra user thường bị 403
ở cả list/create/patch tài khoản, không chỉ kiểm tra ẩn trang trên FE.

## Khi chạy lại

Không cần tạo DB/admin lại hoặc chạy migration mới vì refactor này. Lệnh BE vẫn dùng
`backend.main:create_app`; lệnh FE vẫn `npm.cmd run dev:web`.
Nếu server cũ chưa tự reload sau khi di chuyển module, dừng bằng Ctrl+C rồi chạy lại
theo [local setup](01_local_setup.md).

**Giới hạn:** các kết quả trên xác nhận refactor local không làm hỏng những luồng đã kiểm thử,
không phải nghiệm thu production, soak/load, mọi race hoặc toàn bộ hạ tầng RAG.
Warning TestClient Starlette/httpx hiện có vẫn còn, không làm test thất bại.
Trạng thái commit/push theo lịch sử Git; kiểm tra lại trước bàn giao được ghi trong
[báo cáo kiểm thử](03_test_report.md#7-kiểm-tra-lại-trước-commit-bàn-giao-stage-2).
