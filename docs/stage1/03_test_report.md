# Báo cáo kiểm thử stage 1

**Ngày thực hiện:** 29/11/2026  
**Máy:** Windows, Python 3.12.10, Node 26.13.0.  
**Dữ liệu:** fixtures synthetic, SQLite tạm và responses mô phỏng; không có corpus nội bộ/model API.

## 1. Kết quả đã chạy

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Python lint | `python -m ruff check .` trong `.venv` | Pass |
| Python types | `python -m mypy` | Pass, 13 source files |
| Python tests | `python -m pytest -q` | 50 pass, 2 skipped |
| FE lint | `npm.cmd run lint:web` | Pass |
| FE types | `npm.cmd run typecheck:web` | Pass; build chạy `tsc --noEmit` trước Vite |
| FE tests | `npm.cmd run test:web` | 9 pass, 2 test files |
| FE build | `npm.cmd run build:web` | Pass, Vite static build |
| Real HTTP smoke | `.venv` Python chạy `scripts/smoke.py`, thêm `--dev` để kiểm tra dev server | Pass cả dev và preview: Vite/assets → proxy → Backend, RAG liveness |
| YAML cấu trúc | PyYAML đọc Compose/CI, kiểm tra service và loopback ports | Pass; không thay `docker compose config` |

Kết quả cập nhật sau chuyển sang React + TypeScript + Vite và cấu trúc thư mục mới.
Các lần chạy sử dụng Python executable trong `.venv`. Trạng thái commit/push theo lịch sử Git;
kết quả remote CI chưa được xác minh, không coi local checks là bằng chứng remote CI đã pass.

`npm ci` đã pass khi cài sạch bằng bản sao manifests/lockfile trong thư mục tạm được phép.
Chạy ngay tại workspace đang có process giữ native DLL thì gặp Windows `EPERM`; đã khôi phục
dependencies bằng `npm install`. Không tắt server của người dùng hoặc sửa Windows policy.

## 2. Python tests kiểm tra gì?

### HTTP/ASGI

- Backend/RAG liveness không yêu cầu dependencies.
- Disabled dependency trả not-configured/503, không ready giả.
- Request ID hợp lệ được giữ, ID không hợp lệ được thay.
- System info không lộ secret, ghi rõ features chưa implement.
- Contracts có schema nhưng không tạo route business.
- CORS/host allowlist, error envelope và safe 500.
- Enabled probes chỉ ready khi toàn bộ probe pass; raw dependency errors bị che.
- API tổng hợp mới thuộc BE, không xuất hiện ở RAG; snapshot không biến not-ready thành ready.
- Request ID nhất quán giữa snapshot, readiness và response header; timestamp hợp lệ, no-store.
- Tổng hợp khi probe lỗi vẫn che secret; infrastructure ready vẫn không bật nghiệp vụ.

### Scope/contracts

- Empty scope deny-all, source/version pair matching.
- Source selection rỗng/không chỉ định/ngoài quyền.
- Duplicate grants và undeclared fields bị chặn.
- Ready source cần active version.
- Locator/bbox/page/progress và discriminated event payload validation.

### Config/log/database

- Từ chối production environment và wildcard CORS.
- URL origin không nhận credentials hoặc arbitrary path.
- SecretStr/log allowlist không lộ input nhạy cảm.
- Dependency timeout/disabled probe.
- SQLite SELECT 1 thực trên file tạm.
- Alembic upgrade → downgrade → upgrade trên SQLite tạm; chưa có bảng users/notebooks.

**Giới hạn:** scope tests là kiểm tra helper trên scope synthetic, không phải test JWT/ACL từ DB hoặc search filter thật.

## 3. FE tests kiểm tra gì?

- API client gọi endpoint cùng origin, từ chối response sai cấu trúc hoặc HTTP lỗi.
- Request hỗ trợ hủy; fetch nhận signal có giới hạn timeout.
- Rời trang hủy đúng request đang chạy, bao gồm request mới nhất sau khi bấm Kiểm tra lại.
- Snapshot chứa readiness not-ready được hiển thị đúng, không coi infrastructure ready.
- Dashboard render trạng thái đúng, refresh được và không có form upload/chat/login giả.
- Backend offline không hiển thị infrastructure healthy.
- Lỗi request có message an toàn.

Đây là Vitest/jsdom/component tests, **không phải browser E2E Playwright**.

## 4. HTTP smoke thật

`scripts/smoke.py` khởi chạy hai process Uvicorn và một process Vite preview trên port tạm;
thêm `--dev` để kiểm tra Vite dev server. Cả hai chế độ đã pass.
Gửi request HTTP thật để kiểm tra static build và API (không thực thi JavaScript trong browser):

- Backend và RAG live.
- Hai API ready trả 503 khi checks tắt.
- Backend business route chưa có trả 404.
- Contract endpoint trả schema.
- Vite trả HTML, JS asset và SPA fallback cho đường dẫn con.
- `/api/v1/system/status` qua Vite proxy tổng hợp đúng trạng thái từ BE.
- Không giả `business_features_ready=true`.

Đã kiểm tra thêm lockfile chỉ còn workspace `frontend`, không chứa Next.js;
JS build không chứa `BACKEND_URL` hoặc backend origin mặc định. CI đã được cập nhật
đường dẫn Compose và thêm bước HTTP smoke, nhưng chưa chạy remote cho thay đổi này.

Script luôn dừng các process do chính nó tạo. Logs ở `.local/smoke-*.log`, không đưa vào Git.

**Không có Docker, PostgreSQL, Redis, Elasticsearch, S3 operations hoặc model trong smoke này.**

## 5. Hai test integration bị skip

`tests/test_external_integration.py` có hai trường hợp: backend readiness và RAG readiness trên dependencies thật.

Mặc định skip trừ khi `DA_RUN_INTEGRATION=1`. Máy thực hiện không có Docker CLI trong PATH, nên không bật opt-in và không báo các test này pass.

Cần làm tiếp:

1. Pull/start Compose và kiểm tra image health tool.
2. Điền flags/credential; chạy migration PostgreSQL.
3. Bật RAG, rồi chạy integration tests.
4. Kiểm tra volume persistence, restart, storage authentication/read/write và search indexing ở stage liên quan.

## 6. Vấn đề môi trường đã xử lý

- Windows App Control chặn native wheel của một số gói ở lần cài đầu.
- Chọn SQLAlchemy 2.0.46 có fallback Python tương thích thay vì phụ thuộc extension của dòng mới hơn.
- Build Mypy Python thuần bằng tùy chọn package manager được hỗ trợ; không thay Windows Security/App Control.
- Ruff, type checks và Python tests sau điều chỉnh đã pass.
- Có một deprecation warning từ Starlette TestClient dùng httpx; không làm fail test. Cần theo dõi compatibility khi nâng dependency.
- PowerShell execution policy chặn chạy wrapper `scripts/check.ps1`; không thay chính sách hoặc đánh dấu wrapper đã chạy thành công. Các kiểm tra trong bảng được chạy bằng từng lệnh Python/`npm.cmd` trực tiếp.

## 7. Chưa được kiểm chứng

Docker runtime/image startup/volume persistence; PostgreSQL integration; S3 credentials/bucket operations; Elasticsearch indexing/kNN; Redis/Celery job delivery; real browser accessibility/E2E; remote CI; vulnerability/license audit đầy đủ; production/load/fault/backup tests.

Không có benchmark chất lượng RAG và không được suy ra production readiness từ 50/9 tests nền.

## 8. Rà soát sau chuyển đổi thư mục

| Phát hiện | Xử lý / trạng thái |
|---|---|
| `apps/web` vẫn xuất hiện trong workspace | Chỉ còn 365 file build/cache Next.js, 2 file dependencies cũ và 1 file TypeScript cache; không còn mã nguồn hoặc cấu hình local cần chuyển |
| `src/doc_assistant` và `migrations` cũ còn tồn tại | Chỉ còn 14 file Python cache; không còn source |
| Cleanup FE chỉ hủy request lần mở trang, chưa hủy request refresh khi unmount | Đã sửa cleanup dùng controller đang hoạt động; thêm 2 test cho request ban đầu và request refresh |
| Cấu hình/lockfile/đường dẫn | Kiểm tra liên kết tài liệu đạt; workspace lock chỉ còn `frontend`, không chứa Next.js |
| Audit npm runtime dependencies | `npm.cmd audit --omit=dev`: 0 vulnerabilities được báo; không thay audit bảo mật toàn hệ thống |

Đã chuyển nguyên các thư mục cũ `apps/`, `src/`, `migrations/` vào
`.local/legacy-stage1/20261129-234943/`, **không xóa dữ liệu**. Thư mục `.local/` được ignore;
root hiện chỉ giữ cấu trúc mới. Không đụng `limits`, `.env`, hoặc dừng process của người dùng.

Test hồi quy request refresh đã thất bại trước bản sửa và đạt sau bản sửa. Đã chạy lại
Python tests, FE tests, lint/types, Vite build và HTTP smoke sau khi dọn thư mục.
Vẫn còn deprecation warning Starlette/httpx; Docker integration và browser E2E chưa được kiểm chứng.
