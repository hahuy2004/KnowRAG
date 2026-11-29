# Dependency baseline, giới hạn và bàn giao tiếp

## 1. Baseline đã chọn

| Lớp | Version/code |
|---|---|
| Python | Project 3.12–3.13; đã kiểm tra 3.12.10 |
| FastAPI / Uvicorn | 0.165.0 / 0.55.0 |
| SQLAlchemy / Alembic / asyncpg | 2.0.46 / 1.20.1 / 0.32.0 |
| Settings / HTTP / Redis client | pydantic-settings 2.16.3 / httpx 0.29.0 / redis 8.2.0 |
| Vite / React | 8.4.0 / 19.3.1 |
| TypeScript / Tailwind | 5.9.3 / 4.3.5 |
| Node | engines >=22.13; CI cấu hình Node 24, local đã chạy Node 26.13 |
| Python lock | `uv.lock`, uv 0.13.10 khi bootstrap/CI |
| Node lock | `package-lock.json`, install bằng `npm ci` |

Python transitive versions/hash ở `uv.lock`; Node transitive versions/integrity ở `package-lock.json`. Không cần tự cài từng thư viện bằng tay.

## 2. Image baseline local

| Dịch vụ | Image |
|---|---|
| PostgreSQL | `postgres:17.7-alpine` |
| Redis-compatible | `valkey/valkey:8.1.4-alpine` |
| S3-compatible storage | `pgsty/minio:RELEASE.2026-08-04T00-00-00Z` |
| Elasticsearch | `docker.elastic.co/elasticsearch/elasticsearch:9.2.1` |

Đây là baseline cấu hình local, **chưa pull/run trên máy thực hiện**. Tags không tương đương pin digest; production cần kiểm tra bản vá, support/license/security, image provenance và digest. Không tuyên bố đây là các version mới nhất hoặc đã được security approve.

Storage dùng distribution cộng đồng tương thích MinIO, không phải khẳng định được vendor chính thức hỗ trợ. Phải review upstream/downstream, AGPL và phù hợp tổ chức trước khi chọn production.

## 3. License/supply-chain review sơ bộ

- Python/web dependencies và container images có giấy phép riêng; cần xem license của đúng artifact/version, không chỉ project name.
- SQLAlchemy/Alembic/FastAPI/Vite/React có nguồn mở nhưng vẫn cần giữ notices/phụ thuộc transitive phù hợp.
- MinIO-compatible distribution dùng AGPL; Elasticsearch có điều kiện license/distribution riêng. Chưa có pháp chế phê duyệt.
- `npm install` tại thời điểm chạy báo 0 vulnerabilities trong audit; đây không phải chứng nhận an toàn hoặc audit toàn hệ thống.
- Đã bỏ dependencies dành riêng cho Next.js; ESLint dùng cấu hình React hooks + TypeScript.
- Lockfiles có integrity/hash; action tags/image tags vẫn cần review/pin chặt hơn trước production.
- Chưa tạo LICENSE cho code sản phẩm: chủ sở hữu cần chọn chính sách phân phối, không tự cấp license thay.

## 4. Giới hạn bảo mật/vận hành

- Không có auth; chỉ dành local loopback. Không public API/debug/Swagger.
- `DA_ENVIRONMENT=production` bị validation từ chối; không đổi cờ để coi bản này là production.
- Valkey local không auth; ES HTTP không TLS; storage dùng root credential local. Tất cả cần thay thiết kế trước deployment.
- Readiness không chứng minh schema, bucket auth, vector query hoặc model functioning.
- Không có malware scanner, file upload, business ACL, provider calls, scheduler hoặc worker runtime.
- Chưa có distributed tracing, central metrics/alert, secrets manager, backup/restore hoặc HA.
- `.env`, source documents, generated data, runtime logs và virtualenv/node_modules đã có ignore.
- `.gitignore` giảm rủi ro commit nhầm, không thay DLP/security review.

## 5. Bàn giao sang stage 2

Sau khi review và xác nhận nền/hạ tầng:

1. Chốt policy tạo tài khoản/role/admin theo hồ sơ stage 0.
2. Thiết kế user/session/notebook ORM và migration tiếp theo.
3. Implement login/logout/refresh/revocation và ownership checks.
4. Làm UI đăng nhập/dashboard notebook thật.
5. Thêm API integration/E2E auth/isolation; không tái sử dụng helper scope như auth system.

Song song hoàn thiện các test hạ tầng còn pending. Không tự ingest corpus hoặc gọi model trước khi được duyệt.

## 6. Những việc chưa làm trong lần này

Lần chuyển FE/cấu trúc thư mục này không cài Docker Desktop/Engine, không chỉnh BIOS/WSL/Windows
policy, không tải model/GPU, không tạo credential thật hoặc deploy. Trạng thái commit/push
theo lịch sử Git của repository.
Stage 0/1 trước đó đã được push; kết quả remote CI không được xác minh trong lần này.
