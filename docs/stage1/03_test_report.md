# Báo cáo kiểm thử stage 1

**Ngày thực hiện:** 29/11/2026  
**Máy:** Windows, Python 3.12.10, Node 26.13.0.  
**Dữ liệu:** fixtures synthetic, SQLite tạm và responses mô phỏng; không có corpus nội bộ/model API.

## 1. Kết quả đã chạy

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Python lint | `python -m ruff check .` trong `.venv` | Pass |
| Python types | `python -m mypy` | Pass, 12 source files |
| Python tests | `python -m pytest -q` | 46 pass, 2 skipped |
| FE lint | `npm.cmd run lint:web` | Pass |
| FE types | `npm.cmd run typecheck:web` | Pass; Next build cũng type-check |
| FE tests | `npm.cmd run test:web` | 8 pass, 2 test files |
| FE build | `npm.cmd run build:web` | Pass, Next.js build |
| Real HTTP smoke | `.venv` Python chạy `scripts/smoke.py` | Pass: Next proxy → Backend, RAG liveness |
| YAML cấu trúc | PyYAML đọc Compose/CI, kiểm tra service và loopback ports | Pass; không thay `docker compose config` |

Các lần chạy sử dụng Python executable trong `.venv`. CI workflow được tạo nhưng chưa chạy trên GitHub; không coi local checks là bằng chứng remote CI đã pass.

## 2. Python tests kiểm tra gì?

### HTTP/ASGI

- Backend/RAG liveness không yêu cầu dependencies.
- Disabled dependency trả not-configured/503, không ready giả.
- Request ID hợp lệ được giữ, ID không hợp lệ được thay.
- System info không lộ secret, ghi rõ features chưa implement.
- Contracts có schema nhưng không tạo route business.
- CORS/host allowlist, error envelope và safe 500.
- Enabled probes chỉ ready khi toàn bộ probe pass; raw dependency errors bị che.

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

- Proxy báo unreachable/invalid response/HTTP error đúng, không lộ raw exception.
- Chấp nhận readiness report hợp lệ ở HTTP 503 nhưng không coi infrastructure ready.
- Dashboard render trạng thái đúng, refresh được và không có form upload/chat/login giả.
- Backend offline không hiển thị infrastructure healthy.
- Lỗi proxy có message an toàn.

Đây là Vitest/jsdom/component tests, **không phải browser E2E Playwright**.

## 4. HTTP smoke thật

`scripts/smoke.py` khởi chạy hai process Uvicorn và một process Next production server trên port tạm. Gửi request HTTP thật để kiểm tra:

- Backend và RAG live.
- Hai API ready trả 503 khi checks tắt.
- Backend business route chưa có trả 404.
- Contract endpoint trả schema.
- Next trả HTML và `/api/system` aggregate đúng backend.
- Không giả `business_features_ready=true`.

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

Không có benchmark chất lượng RAG và không được suy ra production readiness từ 46/8 tests nền.
