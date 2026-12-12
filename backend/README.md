# Cấu trúc backend

Backend FastAPI phục vụ tài khoản, notebook cá nhân, upload/xử lý nền, retrieval và diagnostics.
Code chia theo **nghiệp vụ**, không gom mọi router/schema vào một file lớn.

```text
backend/
├── main.py                 # App factory, ghép router và lifecycle
├── cli.py                  # Bootstrap admin và bảo trì phiên
├── auth/
│   ├── router.py           # HTTP login/me/refresh/logout/sessions
│   ├── schemas.py          # LoginInput, AuthRead
│   └── service.py          # Login limiter, tạo/rotate/revoke phiên
├── users/
│   ├── router.py           # API quản lý tài khoản, yêu cầu Admin
│   ├── schemas.py          # UserCreate/Read/Status/Page
│   └── service.py          # Tạo user, khóa/mở khóa, thu hồi phiên
├── notebooks/
│   ├── router.py           # HTTP CRUD, tìm kiếm, phân trang
│   ├── schemas.py          # NotebookInput/Read/Page
│   └── service.py          # Truy vấn owner-only, mutation và row locks
├── sources/
│   ├── router.py           # Upload, source CRUD, cancel/retry, download và previews
│   ├── schemas.py          # HTTP source/version/job/chunk contracts
│   ├── service.py          # Validation, quota, ownership, idempotency, tombstones
│   ├── models.py           # Sources/versions/chunks/batches và object ledger
│   ├── storage.py          # Private S3 adapter, bounded I/O
│   └── middleware.py       # Giới hạn request body trước multipart spooling
├── jobs/
│   ├── models.py           # Durable jobs và outbox
│   ├── celery_app.py       # Queue/transport cấu hình JSON
│   ├── tasks.py            # Celery task entry, chỉ nhận job UUID
│   ├── worker.py           # Claim, heartbeat, parser child và fenced publish
│   ├── dispatcher.py       # Outbox delivery, lease recovery, S3 cleanup
│   └── cli.py              # Khởi tạo bucket rõ ràng
├── system/
│   └── router.py           # Snapshot chẩn đoán; dùng shared health probes
├── core/
│   ├── dependencies.py     # Identity, Current, Admin; xác thực và role guard
│   ├── schemas.py          # Input nghiêm ngặt và credentials primitives
│   └── security.py         # Hash mật khẩu/token, cookie, CSRF/Origin, thời gian
└── db/
    ├── models.py           # Users, sessions, refresh tokens, buckets, notebooks
    ├── registry.py         # Đăng ký models tài khoản + sources + jobs
    └── session.py          # Lifecycle engine/session, dependency DB và lỗi 503
```

Stage 4 thêm `backend/retrieval/`: `router.py`/`schemas.py`/`service.py` cho search owner-only;
`models.py`/`jobs.py`/`dispatcher.py` cho indexing bền vững và cleanup;
`embedding.py`/`elastic.py` cho adapters HTTP local; `config.py` cho embedding space;
`cli.py` cho probe model/init index. Không đặt auth/SQL trong `rag/retrieval/`;
thư viện RAG đó chỉ giữ splitter và rank fusion thuần.

Các thư mục Python có `__init__.py`; không re-export module cũ để che import chưa cập nhật.

## Trách nhiệm và quy tắc mở rộng

| Phần | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| `router.py` | Nhận HTTP input, khai báo quyền/query/response, gọi service, đặt/xóa cookie | Không đặt SQL hoặc transaction nghiệp vụ trong router |
| `schemas.py` | Kiểm tra input và mô tả output API của từng nhóm | Không khai báo ORM model hoặc session trong schema |
| `service.py` | Logic nghiệp vụ, SQL, transaction và khóa dữ liệu | Chưa tách repository; code hiện nhỏ, chưa cần thêm lớp chuyển tiếp |
| `core/` | Security và dependencies dùng chung nội bộ BE | Service auth vẫn nhận `Request` để kiểm tra cookie/CSRF và lấy app settings; chưa phải domain độc lập framework |
| `db/` | Account models, registry và vòng đời kết nối | Sources/jobs models nằm trong nghiệp vụ tương ứng; không tạo schema khi startup |
| `shared/` ở root | Settings, Base/engine, contracts, probes và hạ tầng chung BE/RAG | Không chuyển logic tài khoản/notebook sang shared; shared không import backend |

- Thêm nghiệp vụ mới bằng module riêng; chỉ tạo file khi có trách nhiệm thật, không tạo
  `service.py`/`repository.py` trống cho đủ khuôn.
- Giữ `Admin` dependency trên **mọi** endpoint quản lý tài khoản. Notebook luôn kiểm tra
  owner ở service, không chỉ ẩn nút trên FE; admin không có bypass.
- Service sở hữu commit/rollback và thứ tự khóa như trước. Không chuyển commit sang router.
- Alembic/API/worker import `backend.db.registry` để đăng ký bảng vào `shared.common.db.Base.metadata`.
  Khi tách models tiếp, cập nhật nơi đăng ký này, không tạo một Base thứ hai.
- `backend/main.py` và `python -m backend.cli` giữ nguyên để các lệnh dev không thay đổi.
- Khi đổi import, sửa cả tests, scripts, subprocess seed và migration environment.

## Phạm vi refactor stage 2 và phần mở rộng stage 3

Chỉ tổ chức lại Python backend; không đổi URL/payload API, role, quyền notebook, cookie,
thời hạn phiên, schema DB hoặc migration history. Không reset DB, volume hay tài khoản.
OpenAPI trước/sau được so sánh; kiểm thử nghiệp vụ và migration dùng DB synthetic riêng.

Stage 3 bổ sung nguồn/jobs/parser và migration `0003_document_ingestion`, không thay auth policy.
Parser library ở `rag/ingestion/` chạy trong child process; không đưa file trực tiếp từ browser sang RAG HTTP API.
Canonical artifact v1 ở `shared/documents.py`, dùng chung cho parser và API preview mà không nạp
native PDF parser vào API/Celery parent.

Stage 4 thêm migration `0004_hybrid_retrieval`, không thay auth policy hoặc reset dữ liệu.
Hướng dẫn chạy hiện tại: [stage 4 local setup](../docs/stage4/01_local_setup.md).
