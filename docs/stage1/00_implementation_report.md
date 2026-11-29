# Báo cáo code đã triển khai — Stage 1

**Ngày:** 29/11/2026 · **Môi trường:** Windows, Python 3.12.10, Node.js 26.13.0  
**Trạng thái:** foundation đã code và kiểm thử local; hạ tầng Docker/integration thực cần kiểm chứng tiếp.

**Cập nhật cấu trúc:** FE nay dùng **React + TypeScript + Vite**, không còn Next.js.
Mã nguồn được chia thành `frontend/`, `backend/`, `rag/`, `shared/`, `infra/`, `scripts/`, `docs/`;
tests Python ở `tests/`. Phần tổng hợp trạng thái chuyển từ FE sang BE.

## Stage này thực hiện việc gì?

**Stage 1 có nhiệm vụ dựng nền kỹ thuật và môi trường phát triển cho sản phẩm.** Sau khi stage 0 xác định sẽ xây gì, stage này bắt đầu tạo code để các giai đoạn sau có thể bổ sung chức năng trên một cấu trúc thống nhất.

Các nhóm việc chính:

1. **Tổ chức mã nguồn:** chia phần giao diện (FE), API nghiệp vụ (BE), RAG API, cấu hình hạ tầng, kiểm thử và tài liệu.
2. **Dựng ứng dụng khung:** tạo FE/BE/RAG API có thể khởi động, kết nối và kiểm tra trạng thái; chưa làm các luồng nghiệp vụ hoàn chỉnh.
3. **Chuẩn bị môi trường chạy:** FE dùng Node.js, BE/RAG dùng `.venv`; viết Docker Compose cho database, Redis, search và storage.
4. **Thống nhất cách các phần trao đổi dữ liệu:** định nghĩa cấu trúc dữ liệu, lỗi và request ID; tạo nền kết nối database và migration.
5. **Chuẩn bị cách kiểm tra chất lượng code:** thiết lập lint, kiểm tra kiểu dữ liệu, test tự động, build và cấu hình CI.
6. **Viết hướng dẫn bàn giao:** ghi cách cài/chạy, công dụng từng phần, kết quả đã kiểm thử và những việc còn cần kiểm chứng.

**Kết quả cần đạt:** có bộ khung chạy được và cách phát triển/kiểm thử rõ ràng để sang stage 2 xây tài khoản, đăng nhập và notebook.

**Stage này không thực hiện:** đăng nhập thật, quản lý notebook, upload/xử lý tài liệu, tìm kiếm nội dung hoặc chat với AI. Việc chạy thành công các ứng dụng khung không đồng nghĩa đã có các chức năng đó; phần hạ tầng Docker vẫn cần kiểm chứng riêng.

## Tóm tắt chức năng đã code

- **FE — giao diện web:** React + TypeScript + Vite, trang tổng quan tiếng Việt, hiển thị trạng thái backend và các dịch vụ, nút **Kiểm tra lại**, trạng thái đang tải và thông báo lỗi. Giao diện dùng được trên máy tính và điện thoại.
- **BE — API nghiệp vụ:** đã có bộ khung FastAPI, API kiểm tra backend còn hoạt động hay không, kiểm tra kết nối hạ tầng, cung cấp thông tin phiên bản/cấu trúc dữ liệu, xử lý lỗi và ghi log để tìm nguyên nhân sự cố. Có thêm API tổng hợp `GET /api/v1/system/status` phục vụ dashboard, thay cho API route trong FE cũ.
- **RAG API — dịch vụ xử lý AI:** đã có bộ khung service riêng và code kiểm tra kết nối Redis, Elasticsearch, storage. **Chưa xử lý tài liệu, tìm kiếm nội dung hoặc gọi model AI.**
- **Database:** đã có code kết nối và migration tạo bảng metadata nền. **Chưa có bảng tài khoản, notebook, tài liệu hoặc hội thoại.**
- **Docker/hạ tầng:** đã viết Compose cho PostgreSQL, Valkey, Elasticsearch và object storage. **Chưa chạy kiểm chứng Docker trên máy thực hiện.**
- **Kiểm thử sau chuyển đổi và rà soát:** 50 test Python và 9 test FE đã pass; Vite build, lint/type checks và HTTP smoke test đã pass. Hai test kết nối hạ tầng thật vẫn skip; remote CI của thay đổi này chưa chạy.

**Người dùng hiện có thể làm gì?** Khởi động web để xem bảng trạng thái, bấm kiểm tra kết nối và mở Swagger để xem/thử các API nền. **Chưa thể đăng nhập, tạo notebook, upload tài liệu hoặc chat hỏi đáp.**

**Cách đọc các bảng bên dưới:** “Chức năng đã code” là phần đã viết; “Công dụng” giải thích phần đó dùng để làm gì; “Phần chưa triển khai / lưu ý” nói rõ những việc chưa có hoặc cần kiểm chứng thêm.

## 1. Frontend đã code chức năng gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| FE-01 | Trang tổng quan tiếng Việt, điều hướng và giao diện responsive | Cho người dùng xem tình trạng hệ thống trên máy tính hoặc điện thoại | `frontend/src/App.tsx`, `frontend/src/components/system-dashboard.tsx` | Chưa có màn hình quản lý notebook; chỉ một dashboard nên chưa thêm React Router |
| FE-02 | Hiển thị riêng trạng thái API đang chạy và hạ tầng sẵn sàng | Phân biệt “backend đã mở” với “các dịch vụ cần thiết đã kết nối được” | `frontend/src/lib/contracts.ts`, dashboard | Backend hoạt động không có nghĩa chức năng RAG đã hoạt động |
| FE-03 | Nút kiểm tra lại, loading/error và hủy request khi rời trang | Cập nhật kết quả theo yêu cầu, cho biết đang kiểm tra hoặc xảy ra lỗi | `frontend/src/components/system-dashboard.tsx` | Không tự kiểm tra liên tục theo chu kỳ |
| FE-04 | Hiển thị trạng thái từng dịch vụ từ backend | Biết dịch vụ nào kết nối thành công, chưa bật kiểm tra hoặc không kết nối được | `frontend/src/components/system-dashboard.tsx` | Dịch vụ chưa bật không được đánh dấu thành công |
| FE-05 | API client gọi `GET /api/v1/system/status` qua Vite dev/preview proxy | Để browser gọi BE cùng origin, không nhận credential hoặc URL hạ tầng | `frontend/src/lib/api.ts`, `frontend/vite.config.ts` | Không còn API server trong FE; static hosting cần reverse proxy riêng |
| FE-06 | Timeout 12 giây và kiểm tra cấu trúc response bằng Zod | Tránh chờ vô hạn hoặc hiển thị sai khi backend trả dữ liệu không đúng cấu trúc | `frontend/src/lib` | Không hiển thị nguyên văn lỗi kỹ thuật nhạy cảm từ backend |
| FE-07 | Danh sách chức năng chưa triển khai và giai đoạn dự kiến | Giúp người xem biết phần nào đã có, phần nào sẽ được làm tiếp | Dashboard + backend system info | Upload/chat/login vẫn chưa dùng được |
| FE-08 | Header an toàn cơ bản cho dev/preview và metadata tiếng Việt | Bổ sung cấu hình trình duyệt cơ bản và thông tin tiêu đề/mô tả trang | `frontend/vite.config.ts`, `frontend/index.html` | Static hosting phải cấu hình header riêng; mẫu Nginx chưa runtime-test; chưa security review production/CSP hoàn chỉnh |

**FE chưa code:** login form thật, account flow, notebook CRUD, upload, viewer/citation, chat SSE, note, summary hoặc admin nghiệp vụ.

## 2. Backend đã code chức năng gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| BE-01 | Bộ khung FastAPI và application factory | Khởi tạo backend theo cấu hình, tạo nền để bổ sung các API sau | `backend/main.py` | Chưa có API tài khoản, notebook hoặc tài liệu |
| BE-02 | `GET /health/live` | Kiểm tra backend có đang phục vụ request HTTP hay không | `shared/common/application.py` | Không kiểm tra database hoặc khả năng hỏi đáp |
| BE-03 | `GET /health/ready` | Kiểm tra kết nối DB/Redis/storage/RAG và trả kết quả từng dịch vụ | `shared/common/health.py` | Có timeout; dịch vụ chưa bật hoặc bị lỗi làm readiness trả 503; chưa kiểm chứng hạ tầng thật trên máy này |
| BE-04 | `GET /api/v1/system/info` | Cho FE hoặc người phát triển xem phiên bản, môi trường và danh sách chức năng đã/chưa triển khai | `shared/common/application.py` | Không trả credential hoặc toàn bộ settings |
| BE-05 | `GET /api/v1/system/contracts` | Công bố cấu trúc dữ liệu chuẩn để FE/BE/RAG tích hợp thống nhất về sau | `shared/contracts.py` | Có schema không đồng nghĩa đã có API upload, chat hoặc citation |
| BE-06 | Xử lý lỗi có cấu trúc cho 404/422/500 | Giúp bên gọi biết lỗi theo mã/thông báo an toàn và có request ID để tra cứu | `shared/common/application.py` | TrustedHost middleware có response riêng của framework |
| BE-07 | Request ID và JSON log theo request | Đối chiếu request giữa các service, xem route, thời gian xử lý và mã trạng thái để chẩn đoán lỗi | `shared/common/observability.py` | Chưa có hệ thống distributed tracing/OTel hoàn chỉnh |
| BE-08 | Đọc cấu hình, che secret, CORS và host allowlist | Tách cấu hình khỏi code, không trả secret trong thông tin hệ thống và giới hạn origin/host được chấp nhận | `shared/common/config.py`, `shared/common/application.py` | Chưa có auth; không dùng public/production; cấu hình production bị từ chối |
| BE-09 | Code kết nối SQLAlchemy async và model metadata nền | Chuẩn bị tầng kết nối database và bảng ghi thông tin nền của hệ thống | `shared/common/db.py` | Chưa có bảng user/notebook/source/chat; PostgreSQL thật chưa được kiểm chứng |
| BE-10 | `GET /api/v1/system/status` | Tổng hợp trạng thái cho dashboard ngay tại BE, dùng chung request ID và readiness probes | `backend/system.py` | HTTP 200 của snapshot không đồng nghĩa readiness hoặc nghiệp vụ đã sẵn sàng |

**BE chưa code:** xác thực, cấp token, ACL lấy từ DB, notebook/source CRUD, enqueue Celery, lưu chat hoặc provider manager.

## 3. RAG API đã code chức năng gì?

- Service FastAPI riêng, factory và port local riêng.
- Entry point `rag/main.py`, dùng lại nền trong `shared/`.
- Liveness, system info/contracts và typed errors dùng chung.
- Readiness kiểm tra Redis, search cluster và storage; search kiểm tra HTTP auth/status.
- Schema scope/evidence/citation/result và trạng thái job để các stage sau dùng thống nhất.

**Chưa có:** parser/OCR/chunker thực, embedding provider, Elasticsearch index/query nghiệp vụ, reranker, generation, summary hoặc streaming endpoint.

## 4. Data contracts và scope đã code tới đâu?

- Source, job, source/version grant, authorized scope, evidence locator, citation, retrieval result và error.
- Typed/discriminated event schemas: status, answer delta, citation update, error, complete, heartbeat.
- Empty scope deny-all; source/version phải khớp cùng cặp; chọn source ngoài scope bị từ chối.
- Source ready/degraded yêu cầu active version; locator/page/bbox/progress được validation.

**Quan trọng:** helper kiểm tra scope chỉ kiểm tra **scope đã được cấp**. Nó không xác thực người dùng và không chứng minh user có quyền tạo scope đó. JWT/ACL thực làm ở stage 2 trở đi; không expose endpoint nhận scope tùy ý để đọc dữ liệu.

## 5. Database và migration

- Migration `0001_foundation` tạo `system_metadata`, thêm record `foundation`.
- Có `alembic_version` do Alembic quản lý khi chạy migration.
- Đã kiểm tra upgrade → downgrade → upgrade trên SQLite tạm.
- PostgreSQL adapter/config đã có; **chưa xác nhận migration trên PostgreSQL thật tại máy thực hiện**.
- Downgrade nền có xóa metadata; không dùng như chính sách rollback dữ liệu nghiệp vụ sau này.
- Không tự tạo schema khi API khởi động; người vận hành chạy migration rõ ràng.

## 6. Docker và công cụ phát triển

- `infra/compose.yaml`: PostgreSQL, Valkey, S3-compatible storage và Elasticsearch.
- Profiles `core`/`search`, ports loopback, named volumes, health checks và memory limits.
- Không có FE/BE/RAG container trong Compose stage 1: ứng dụng chạy local theo hướng đã trao đổi.
- `scripts/dev.ps1` mở một service mỗi terminal; có lệnh thay thế không cần `.ps1`.
- `scripts/check.ps1`: lint/type/tests/build; `scripts/smoke.py`: HTTP smoke có quản lý vòng đời process.
- `uv.lock`, `package-lock.json`, `.env.example`, `.gitignore`, EditorConfig và CI jobs.
- Stage 0/1 trước đó đã push lên remote. Trạng thái bàn giao lần chuyển FE/cấu trúc theo lịch sử Git;
  không deploy hoặc tạo GitHub secrets; chưa xác minh kết quả remote CI.

## 7. Trạng thái ticket stage 1

| Ticket | Kết quả | Trạng thái |
|---|---|---|
| S1-01 | Cấu trúc monorepo, README và quy tắc ignore | Đã tạo; remote/Git workflow theo repository đích |
| S1-02 | FE/BE/RAG skeleton | Đã code, có local tests/build |
| S1-03 | Compose DB/queue/search/storage | Đã code; chưa Docker runtime test |
| S1-04 | Settings, `.env.example`, proxy env và secret redaction | Đã code/test; chưa cấu hình staging thật |
| S1-05 | Pydantic/JSON Schemas và typed event contracts | Đã code/test; chưa review liên nhóm cuối cùng |
| S1-06 | ORM/migration nền | SQLite đã test; PostgreSQL pending |
| S1-07 | Lint/type/tests/build và workflow CI | Local đã chạy; remote workflow cho thay đổi này chưa chạy |
| S1-08 | Request ID/JSON HTTP logs/error envelope | Đã code/test; chưa OTel collector |
| S1-09 | Synthetic scope/validation/isolation-unit fixtures | Đã test; chưa có auth/ACL integration |
| S1-10 | Hướng dẫn/versions/license inventory/known limits | Đã soạn; chưa full legal/security audit |

## 8. Phần không được coi là đã hoàn thành

Không có tài liệu thật được ingest; không có model được gọi; không có benchmark chất lượng RAG; không có Docker runtime/infrastructure success; không có auth hoặc bảo đảm production.

Danh sách test và bằng chứng tại [03_test_report.md](03_test_report.md). Chỉ đánh giá hoàn thành theo đúng lớp đã kiểm chứng, không gộp code được tạo thành nghiệm thu đầy đủ.
