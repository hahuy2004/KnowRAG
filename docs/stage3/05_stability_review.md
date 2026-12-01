# Rà soát sâu và sửa lỗi — Stage 3

**Ngày:** 01/12/2026 · **Phạm vi:** kiểm tra lại bản stage 3 local, không triển khai production.

## Kết luận trong phạm vi đã kiểm tra

Các test cũ đạt **không có nghĩa không còn lỗi**. Đợt này đã bổ sung tình huống biên,
chạy test để tái hiện thất bại trước khi sửa, rồi kiểm tra lại FE/BE/parser và hạ tầng thật.
Đã sửa các lỗi bên dưới. Bản hiện tại phù hợp để tiếp tục thử nghiệm local sau khi cấu hình
môi trường; không được coi là security/production sign-off.

Không phát hiện đọc chéo nguồn giữa user/admin trong các bài kiểm tra quyền đã chạy.
Race khóa tài khoản được tìm thấy là lỗi **công bố trạng thái job**, không phải bằng chứng
user thường đọc được notebook của người khác.

## 1. Lỗi đã tái hiện và sửa

| Phần | Tình huống lỗi | Công dụng của bản sửa | Phần chưa triển khai / lưu ý |
|---|---|---|---|
| FE phân trang | Xóa file duy nhất ở trang 2 làm tổng còn 10, nút phân trang biến mất và danh sách kẹt rỗng | Tự chuyển về trang hợp lệ cuối cùng khi total giảm | Không thay đổi phân trang ở API |
| FE preview | Sau 503, “Làm mới tài liệu” không chạy lại request preview đang mở | Đồng bộ revision của preview; thêm “Tải lại nội dung”, xóa lỗi khi request thành công | Không tự retry vô hạn khi dịch vụ vẫn lỗi |
| FE thông báo lỗi | Hủy đúng lúc job đã hoàn tất trả 409 nhưng UI báo “Tên đăng nhập đã được sử dụng” | Ánh xạ `job_not_cancellable`, `job_not_retryable` và lỗi integrity đúng ngữ cảnh | Lỗi chưa biết vẫn dùng thông báo an toàn chung |
| Markdown parser | Code fence rỗng ghi đè loại của element đứng trước, ví dụ heading thành code | `add()` trả element mới hoặc `None`; chỉ gán loại khi thực sự thêm element | Chưa bổ sung semantic/table parsing hoặc OCR |
| Dispatcher/broker | Broker lỗi, một vòng vẫn thử từng job trong batch, có thể nhân timeout lên 50 lần | Dừng vòng gửi ở lỗi đầu tiên; các job chưa gửi vẫn còn due trong outbox | Không hứa hard deadline cho một socket/network call |
| Cleanup/S3 | S3 lỗi, vòng dọn tiếp tục chờ trên tối đa 100 object, làm chậm vòng lease recovery kế tiếp | Dừng vòng dọn ở lỗi storage đầu tiên; giữ ledger/deadline để retry | Storage outage vẫn cần được xử lý; physical purge không tức thì |
| Worker/publish | Admin khóa owner sau heartbeat nhưng trước khi PUT artifact kết thúc; job vẫn thành ready | Giữ row `FOR SHARE` của owner trước source/job locks, recheck active ngay trước publish | Kết quả đã commit trước thao tác khóa vẫn là kết quả có trước; không xóa dữ liệu cũ khi khóa account |
| Worker/retry | Message trùng còn trong broker claim ngay job vừa requeue vì lỗi S3, bỏ qua backoff và dùng hết attempts quá nhanh | Kiểm tra retry deadline ngay ở `claim`, không chỉ ở dispatcher | Vẫn at-least-once transport, không tuyên bố exactly-once execution |

File liên quan: `frontend/src/components/source-manager.tsx`, `frontend/src/lib/http.ts`,
`rag/ingestion/parser.py`, `backend/jobs/dispatcher.py`, `backend/jobs/worker.py`.

## 2. Regression được bắt trong lúc sửa guard publish

Bản thử nghiệm đầu tiên dùng `FOR UPDATE` trên user để chống race khóa tài khoản.
Test race PostgreSQL phát hiện cách này có thể deadlock với `DELETE notebooks`:
transaction xóa đang giữ source lock và cần FK `FOR KEY SHARE` trên user,
trong khi publish giữ user `FOR UPDATE` và chờ source.

Đã đổi sang **`FOR SHARE`**, vẫn chặn cập nhật user/is_active nhưng tương thích với FK
`FOR KEY SHARE`. Các đường worker khác không lấy user row lock sau source/job lock.
Đây là regression được phát hiện và sửa **trước khi chốt đợt rà soát**, không phải kết quả
đã đạt bị bỏ qua vì SQLite không tái hiện được.

Ba race `publish ↔ disable`, `publish ↔ cancel`, `publish ↔ delete notebook` đã đạt
**5 lượt liên tiếp trên PostgreSQL riêng** (15 case executions), rồi đạt lại trong full integration.
Các outcome hợp lệ phụ thuộc transaction nào commit trước; không buộc một thứ tự giả.

## 3. Bằng chứng kiểm thử sau sửa

| Kiểm tra | Kết quả thực chạy | Giới hạn |
|---|---|---|
| Python pytest mặc định | 117 đạt, 7 skipped | 2 test toàn hạ tầng và 5 case yêu cầu PostgreSQL được skip mặc định |
| PostgreSQL regression stage 2 + stage 3 | 71 case đạt | Gồm cả parser/fake/SQLite/no-DB, không phải mọi case dùng S3 thật |
| FE Vitest | 37 đạt, gồm 3 test regression FE mới | API mock/component tests, không thay browser integration |
| Lint/types/build | Ruff, mypy 54 files, FE lint/type/build đạt | Chưa chứng nhận CI remote/Linux |
| Stage 3 integration | PostgreSQL + Valkey + MinIO/S3 + Celery + dispatcher + BE 2 workers + Vite đạt | Dùng container riêng, không DB ứng dụng |
| Chrome stage 3 | 2 E2E đạt | CRUD/preview/download và scan/OCR limitation, chưa đủ mọi browser |
| Chrome stage 2 + foundation HTTP | 3 E2E và smoke Vite/BE/RAG liveness đạt lại sau sửa | Tổng 5 bài browser được chạy bằng hai harness riêng |
| PostgreSQL publication races | 3 case × 5 lượt liên tiếp đạt | Kiểm tra race được chọn, không phải soak/load hoặc mọi thứ tự có thể xảy ra |

Lệnh tái kiểm tra đầy đủ:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run test:web
npm.cmd run build:web
.\.venv\Scripts\python.exe scripts/smoke_stage3.py --regression --browser --browser-channel chrome
```

Đầu đợt kiểm tra Docker Engine chưa chạy. Sau khi người dùng bật Docker, integration mới được
thực thi lại; không lấy kết quả cũ để xác nhận các bản sửa mới.
Warning Starlette/httpx TestClient còn tồn tại và không làm test thất bại.

## 4. Còn gì chưa thể kết luận?

- Chưa có kiểm toán bảo mật độc lập, antivirus hoặc parser sandbox production.
- Windows chưa có OS memory limit tương đương Linux child limits; cần xử lý spool/temp retention
  khi tiến trình bị OS kill/crash, không hứa mọi `finally` đều chạy sau hard kill.
- Chưa chạy soak/load dài hạn, benchmark chất lượng PDF phức tạp, mọi race/fault hoặc backup/restore drill.
- Chưa nghiệm thu Linux worker runtime, TLS/proxy/IAM thật hoặc CI remote.
- Elasticsearch và toàn bộ RAG readiness chưa được dựng cùng nhau; hai test toàn hạ tầng vẫn skip.
- OCR/Office/embedding/search/chat/citation không thuộc chức năng đã triển khai ở stage 3.

Không reset/migrate/seed database ứng dụng, không thay `.env` hoặc tài khoản của người dùng.
Trạng thái commit/push theo lịch sử Git. Commit/push không đồng nghĩa deploy hoặc production sign-off.
