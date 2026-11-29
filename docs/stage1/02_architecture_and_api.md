# Kiến trúc code, API và contracts stage 1

## 1. Ranh giới hiện tại

```text
Browser
  -> Next.js GET /api/system (server-side proxy, cùng origin)
       -> Backend /health/live
       -> Backend /api/v1/system/info
       -> Backend /health/ready
            -> PostgreSQL SELECT 1
            -> Valkey PING
            -> Storage health endpoint
            -> RAG /health/ready
                 -> Valkey PING
                 -> Elasticsearch cluster health
                 -> Storage health endpoint
```

Các probe chỉ được gọi khi flag tương ứng bật. API không gọi model hoặc xử lý tài liệu.

FE gọi backend qua proxy cấu hình server-side; không nhận destination URL tùy ý từ browser. Browser không gọi DB/search/storage/RAG trực tiếp.

## 2. API đã implement

Cả backend và RAG có:

| Method/path | Chức năng | Kết quả |
|---|---|---|
| `GET /health/live` | Liveness process | 200, service/status/stage/version |
| `GET /health/ready` | Probe dependency song song, timeout và kết quả từng check | 200 khi tất cả required checks ok; còn lại 503 |
| `GET /api/v1/system/info` | Metadata/version/environment/capability status | 200; features đều `not_implemented` |
| `GET /api/v1/system/contracts` | JSON Schemas cho các hợp đồng dữ liệu | 200; ghi business endpoints chưa implement |
| `GET /docs` | Swagger của API hiện có | Development only |
| `GET /openapi.json` | OpenAPI | Không có route user/notebook/upload/chat |

Frontend có `GET /api/system` để tổng hợp ba probe backend. Proxy trả snapshot cả khi backend không reachable; lỗi cấu hình proxy trả 500 có message an toàn.

Không có `/auth`, `/notebooks`, `/ingest`, `/retrieval`, `/chat` hoặc SSE endpoint. Schema sự kiện stream chỉ là contract chuẩn bị.

## 3. Readiness semantics

- `not_configured`: flag dependency tắt, probe không chạy.
- `unavailable`: probe bật nhưng lỗi/timeout/response không hợp lệ.
- `ok`: probe hiện tại thành công.
- `status=ready`: mọi dependency bắt buộc của service đều `ok`.
- `readiness_scope=infrastructure_only`, `business_features_ready=false`: luôn có ở stage 1.

Backend cần database/redis/storage/rag; RAG cần redis/search/storage. Liveness không phụ thuộc readiness.

Phạm vi probes:

- Database: kết nối async và `SELECT 1`; không xác nhận migrations hoặc quyền nghiệp vụ.
- Redis: `PING`; không xác nhận Celery hoặc bảo đảm durability end-to-end.
- Storage: HTTP health; chưa xác nhận credentials/bucket/upload/download.
- Search: Basic Auth, HTTP success và cluster green/yellow; chưa có vector mapping/query test.
- RAG từ backend: response readiness đúng service và trạng thái; không có generation/model checks.

## 4. Config

`Settings` đọc biến `DA_*` và `.env` ở working directory gốc. App factory không kết nối dependency khi import.

- Chỉ chấp nhận environment `development`/`test`.
- Timeout mỗi dependency 0,1–10 giây, default 2 giây.
- Origin URLs HTTP(S), không chứa username/password/query/path.
- SecretStr dùng cho DSN/Redis URL/search password; không đưa settings vào response.
- `get_settings` cache trong process; restart khi sửa `.env`.
- CORS chỉ explicit origins, GET và request ID; credentials chưa bật vì chưa có auth.
- Trusted hosts: localhost, 127.0.0.1 và testserver cho test client; vẫn phải bind loopback bằng CLI.

## 5. Contracts version 0.1.0

Các model Pydantic `extra=forbid`, frozen:

- `SourceRead`: source/notebook, tên hiển thị, status, active version.
- `JobRead`: ID/version, status/stage/progress/attempt/timestamp/error.
- `AuthorizedScope`: actor/storage scope/notebook, revisions, tuple cặp source/version.
- `EvidenceLocator`: page/paragraph/slide/sheet/cell/artifact/bbox.
- `Citation` và `RetrievalResult`: ID ổn định + locator/excerpt/text.
- `ErrorEnvelope`: code/message/retriable/request ID/details.
- `StreamEvent`: discriminated union các loại event chuẩn bị cho stage 5.

Invariant đã có unit tests:

1. Empty scope deny-all; `selection=None` khác `selection=set()`.
2. Source và version phải khớp cùng cặp, không tạo cross-product từ hai allowlists.
3. Source selection ngoài scope bị từ chối.
4. Searchable source phải có active version; chưa kiểm chứng active version đó tồn tại trong DB.
5. Page index dương, bbox có thứ tự và trong 0..1; cell range cần sheet.
6. Progress trong 0..100 và field không khai báo bị từ chối.

Contracts chưa chứng minh authentication, source grant hoặc state transitions thực đã được implement.

## 6. Logging và lỗi

- `X-Request-ID` chỉ nhận UUID hợp lệ; giá trị khác được thay mới.
- FE proxy tạo một ID cho ba HTTP calls; RAG probe truyền ID tiếp.
- JSON logs có event/service/route/status/duration/request ID.
- Không ghi query string, request body, auth header hoặc raw exception vào application logs.
- Exception 500 trả safe message; validation errors không echo input.
- Response diagnostics có `Cache-Control: no-store`.

Đây là request correlation, chưa có spans, OpenTelemetry collector, Prometheus hay dashboard vận hành.

## 7. Database và deployment

Một package Python chung cho hai process; không phải hai deployment production hoàn chỉnh. Migration chỉ metadata nền, không tự tạo business schema.

Compose chỉ có hạ tầng; FE/BE/RAG chạy local. Nếu về sau container hóa app, phải cập nhật hostname allowlist, URLs theo service DNS, health/network, secrets và build targets; không chỉ đổi host thành `0.0.0.0`.
