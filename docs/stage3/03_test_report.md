# Báo cáo kiểm thử — Stage 3

**Ngày:** 01/12/2026 · **Máy local:** Windows, Python 3.12, Node/Vite, Docker Desktop.
**Dữ liệu:** hoàn toàn synthetic; không dùng tài liệu, tài khoản hoặc DB ứng dụng của người dùng.

## 1. Kết quả thực chạy

| Kiểm tra | Cách chạy | Kết quả đã xác nhận |
|---|---|---|
| Python lint | `.venv` Python `-m ruff check .` | Đạt |
| Python types | `.venv` Python `-m mypy` | Đạt, 54 source files |
| Python tests mặc định | `.venv` Python `-m pytest -q` | 117 đạt, 7 skipped sau rà soát sâu |
| Dependencies | `uv sync --extra dev --locked`, `uv lock --check`, `uv pip check` | Đạt |
| FE lint/types/build | `npm.cmd run lint:web`, `npm.cmd run build:web` (gồm `tsc --noEmit`) | Đạt |
| FE unit/component tests | `npm.cmd run test:web` | 37 đạt trong 5 files |
| Foundation HTTP | `python scripts/smoke.py` | Đạt, Vite proxy/BE và RAG liveness |
| Regression stage 2 | `smoke_stage2.py --postgres --regression --workers 2 --browser --browser-channel chrome` | 24 test đạt; 3 Chrome E2E đạt |
| Stage 3 integration | `smoke_stage3.py --regression --browser --browser-channel chrome` | 71 regression case đạt; 2 Chrome E2E đạt; PostgreSQL/S3/Valkey/Celery thật |
| Migration/schema | Roundtrip stage 3 ↔ stage 2 trong PostgreSQL tạm; `alembic check`; test giữ user/notebook stage 2 trên SQLite | Đạt |
| Compose / runtime dependency audit | Compose config với credentials synthetic; npm audit `--omit=dev` | Config đạt, npm runtime 0 vulnerabilities tại thời điểm chạy; không thay security audit |
| Docs/Git candidates | Kiểm tra link tài liệu hiện tại, file được/chuẩn bị được Git theo dõi và secret local | Không có link hỏng, `.env` thật, DB/output/cache hoặc secret local trong các file đó |

**7 skip mặc định:** 2 test external-infrastructure toàn hệ thống của giai đoạn trước và
5 case race yêu cầu PostgreSQL được sở hữu riêng. Các case race này **đã chạy và đạt** trong stage 3 regression.
Không dùng SQLite để tuyên bố đã kiểm chứng row locks/multi-worker PostgreSQL.

Starlette/httpx TestClient còn deprecation warning, không làm test thất bại.
CI đã thêm stage 3 integration, nhưng **chưa chạy/xác nhận CI remote hoặc Linux runtime** trong lần bàn giao này.

## 2. Phân biệt fake và integration thật

| Nhóm | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| `tests/test_stage3.py` | Kiểm tra API/security/state machine với S3 giả trong memory; parser subprocess thật cho các bài parse | Không coi fake object storage là MinIO hoặc broker integration |
| PostgreSQL regression | Chạy lại test tài khoản/nguồn trên DB riêng theo từng case, kiểm tra row locks và race | 71 case gồm cả parser/fake/no-DB/SQLite; không phải cả 71 case đều sử dụng S3/Celery thật |
| `scripts/smoke_stage3.py` | Mở 3 container riêng + BE 2 workers + Celery + dispatcher + Vite; dùng S3 SDK thật | Không chạy trên DB/volumes `.env` của người dùng |
| Chrome E2E stage 3 | Dùng giao diện thật và pipeline thật, không mock API/worker | 2 luồng browser chưa phải mọi browser/mobile/accessibility |
| Chrome stage 2 | Kiểm tra lại tài khoản/CRUD/ownership, refresh/logout và nhiều tab | Stage 3 E2E được skip trong harness stage 2 rồi chạy riêng trong harness stage 3 |

## 3. API, parser và trạng thái đã kiểm tra

- Upload 202 chỉ sau khi object và source/version/job/outbox được lưu; S3 lỗi trả 503, không có source được tiếp nhận.
- Chặn extension không hỗ trợ, PDF signature sai, binary/control text, encoding sai, file rỗng.
- Batch có file lỗi không tiếp nhận một phần; giới hạn số file/bytes/quota được kiểm tra.
- Cùng key/payload trả cùng IDs, key khác payload bị 409; nguồn đã xóa trả 410, không hồi sinh.
- Retry không vượt pending quota; quota được kiểm tra trước I/O và ở transaction cuối.
- File original và khi download được kiểm checksum; artifact JSON corrupt trả lỗi an toàn.
- PDF text/TXT/Markdown chạy parser subprocess và publish chunks có source/version/element/page/bbox/section.
- Scan, encrypted, malformed, blank content, page/text limits không bị đánh dấu ready.
- Chunks Unicode/no-space có budget lexical; TXT line provenance không suy đoán bằng số paragraph.
- Duplicate worker delivery không tạo lại chunks/artifacts active.
- User/admin khác owner không list/read/rename/delete/download/preview/cancel/retry nguồn của người khác.
- Thao tác ghi cần Origin/CSRF; filename bỏ đường dẫn; schemas chặn field lạ.
- Cancel, delete và xóa notebook chặn late publish bằng token/tombstone; chunks không còn sau xóa.
- Outbox giữ queued khi sender/broker lỗi; expired lease được phục hồi, token cũ không publish được.
- Worker mất lease 3 lần chuyển failed; timeout instrumentation xác nhận parser child bị kill.
- Cleanup lỗi storage giữ ledger để retry; staging của upload gián đoạn được thu gom.
- Marker sau xóa thu gom được PUT đến trễ; upload bị cleanup reserve không được activate thành nguồn live.
- Wire-body limit hoạt động khi không có Content-Length.
- Hai upload cạnh tranh cùng key/quota trên PostgreSQL không tạo hai sources hoặc vượt quota.
- Bucket init không tự xóa policy có sẵn; từ chối custom/public policy.

## 4. Luồng hạ tầng thật và browser

Harness dùng image:

- `postgres:17.7-alpine`
- `valkey/valkey:8.1.4-alpine`
- `pgsty/minio:RELEASE.2026-08-04T00-00-00Z`

PostgreSQL/S3 dữ liệu tạm, port loopback ngẫu nhiên, credentials test ngẫu nhiên trong environment.
Không đưa secret vào command-line, source, docs hoặc kết quả kiểm thử.

HTTP flow qua Vite proxy thật:

1. Bootstrap admin synthetic → login → tạo notebook → upload → kiểm idempotency.
2. Cancel/retry khi chưa có worker; restart BE; session và job vẫn còn.
3. Celery/dispatcher đọc S3, parse, publish PDF text/TXT/Markdown thật; đọc canonical/chunks và tải file gốc.
4. Kiểm tra truy cập S3 ẩn danh bị 403; API owner isolation cả user → admin và admin → user.
5. Đổi tên/xóa; chặn API ngay; dispatcher xóa object S3 sau deadline cleanup.
6. Stop/start worker với công việc đã tiếp nhận; queued job vẫn được xử lý.
7. Pause Valkey; upload vẫn được tiếp nhận vào DB/S3 và giữ queued; unpause, dispatcher/worker tiếp tục xử lý.
8. Bốn HTTP upload cùng key qua BE 2 workers chỉ tạo một source ID.

Để không chờ 5 phút trong test, harness chỉ đưa deadline ledger/outbox của **DB test do nó tạo**
về quá khứ. Không coi đây là soak test 5 phút hoặc kiểm chứng mọi race storage/OS.
Lease recovery test cũng điều chỉnh timestamp trên DB synthetic, không hứa đã hard-kill worker
ở mọi thời điểm của native parsing.

Hai bài Chrome:

- Upload TXT → chờ trích xuất → xem chunks và canonical text Unicode → download →
  đổi tên → xác nhận xóa nguồn → xóa notebook → logout.
- Upload scan PDF → báo rõ thiếu OCR, không có nút xem nội dung ready → retry vẫn báo giới hạn →
  xác nhận xóa.

Đã chạy lại 3 bài Chrome stage 2 để kiểm tra hồi quy nhiều tab/refresh/ownership.
Trace/video/screenshot tắt; chỉ log runtime synthetic trong `.local/`.

## 5. Phát hiện và sửa trong đợt kiểm tra

| Phát hiện | Điều chỉnh | Giới hạn |
|---|---|---|
| Rollback read transaction trước multipart làm ORM identity bị expire | Dùng read-only commit với `expire_on_commit=False` trước khi nhận file | Không thay semantics transaction nghiệp vụ |
| Retry có thể bỏ qua pending quota | Kiểm tra quota dưới notebook lock cho cả retry | Chưa có quota theo user/tenant |
| Click lại tab preview đang chọn có thể xóa state mà không fetch lại | Disable tab đang active, giữ dữ liệu hiện tại | Chưa audit accessibility toàn UI |
| Download cần phát hiện original bị thay/corrupt | Kiểm size + SHA-256 trước khi trả bytes | Không thay antivirus |
| TXT line provenance sai khi có nhiều dòng trống | Tính line từ span thật của text | Bbox PDF vẫn là block-level, không phải word highlight |
| Header nosniff bị thêm hai lần | Dùng security header middleware chung | Không thay security audit |
| Test timeout dọn engine trên event loop khác, lộ lỗi cleanup PostgreSQL/Windows | Dọn engine trong cùng coroutine/event loop | Là lỗi test harness; đã chạy lại regression đạt, không bỏ qua teardown error |
| PUT rất trễ có thể xuất hiện sau lần DELETE đầu tiên | Giữ cleanup marker và định kỳ xóa lại; từ chối activate reservation quá hạn/đã cleanup reserve | Marker còn giữ, chưa có retention/purge metadata production |

## 6. Chưa kiểm chứng / không thuộc stage này

OCR/Docling/Office, embedding/retrieval/chat/citations, chia sẻ/replace source versions,
malware scanning/sandbox production, Linux worker runtime, prolonged load/soak, HA,
volume/backup/restore drill với dữ liệu đại diện, TLS/proxy/IAM thực và full security audit.

Hai integration test toàn bộ hạ tầng chưa bật vì Elasticsearch và toàn bộ RAG readiness
không được khởi chạy cùng stage 3. Không nghiệm thu chúng từ việc MinIO/Valkey/PostgreSQL riêng đã đạt.

Tài nguyên smoke được dọn theo đúng ID/PID do từng lần test tạo.
PostgreSQL ứng dụng hiện có được giữ nguyên; không migration/seed/reset DB này trong quá trình kiểm thử.
Trạng thái bàn giao code/docs theo lịch sử Git; kết quả trên là local, không thay xác nhận CI remote.
Kiểm tra read-only cuối đợt xác nhận DB ứng dụng vẫn ở `0002_accounts_notebooks`,
`DA_INGESTION_ENABLED=false`; chỉ container `infra-postgres-1` được giữ healthy như trước.
Đây là bàn giao code + test + hướng dẫn, **không phải tự động nâng môi trường ứng dụng thật sang stage 3**.

## 7. Rà soát sâu tiếp theo

Đã bổ sung test để tái hiện lỗi trước khi sửa: phân trang sau xóa, refresh preview,
thông báo cancel 409, Markdown code fence rỗng, batch timeout khi broker/S3 lỗi,
khóa owner lúc publish và duplicate delivery bỏ qua storage retry backoff.
Trong khi bổ sung guard owner đã bắt/sửa thêm PostgreSQL FK deadlock ở bản thử nghiệm dùng user `FOR UPDATE`.
Đổi sang `FOR SHARE`; ba publication race đã đạt 5 lượt liên tiếp rồi đạt lại trong integration.
Chi tiết và giới hạn kết luận: [05_stability_review.md](05_stability_review.md).
