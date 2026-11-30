# Báo cáo kiểm thử Stage 2

**Ngày:** 30/11/2026 · **Máy:** Windows, Python 3.12.10, Node 26.13.0.
**Dữ liệu:** synthetic users/notebooks; SQLite tạm và PostgreSQL container tạm, không có corpus hoặc model.

## 1. Kết quả thực chạy local

| Kiểm tra | Lệnh / cách chạy | Kết quả |
|---|---|---|
| Python lint | `.venv` Python `-m ruff check .` | Đạt |
| Python type checking | `.venv` Python `-m mypy` | Đạt, 34 source files sau refactor backend |
| Python tests | `.venv` Python `-m pytest -q` | 74 đạt, 2 skipped |
| FE lint/types | `npm.cmd run lint:web`, `npm.cmd run typecheck:web` | Đạt |
| FE component/client tests | `npm.cmd run test:web` | 28 đạt trong 4 test files |
| Static build | `npm.cmd run build:web` | Đạt, TypeScript + Vite |
| Chrome E2E và HTTP thật | `python scripts/smoke_stage2.py --browser --browser-channel chrome` | 3 bài browser; HTTP login/CRUD/refresh/logout/replay rejection |
| PostgreSQL HTTP + Chrome E2E | Thêm `--postgres` vào lệnh trên | Đạt trên container PostgreSQL thật; 3 bài Chrome đạt |
| PostgreSQL migration/schema | Smoke `--postgres`: upgrade head → downgrade stage 1 → upgrade head → `alembic check` | Đạt; không phát hiện schema drift |
| PostgreSQL concurrent refresh | Hai HTTP requests có barrier, cùng refresh token | Đạt: 200/401, cookie của request thắng cũng bị 401 sau replay revoke |
| Docker Compose config | `docker compose -f infra/compose.yaml --profile core --profile search config --quiet` với env synthetic | Đạt; không khởi chạy Redis/search/storage |
| PostgreSQL deep regression | `--postgres --regression --workers 2 --browser --browser-channel chrome` | Đạt 2 lần liên tiếp; mỗi lần 24 regression case và 3 Chrome case |
| PostgreSQL races/fault recovery | Login burst, refresh/disable, PUT/DELETE, pause/unpause DB và restart BE | Đạt trong các scenario và số vòng được chọn |

Đã chạy smoke diagnostics cả Vite dev và preview sau cập nhật capability stage 2.
Kiểm tra liên kết tài liệu và danh sách file Git đạt; không có `.env` thật, DB tạm, cache,
dependencies hoặc `limits` trong các file sẽ được Git theo dõi.

Đây là kết quả local gồm PostgreSQL thật, **không phải kết quả CI remote hoặc bảo mật production**.
74 test Python mặc định vẫn là bộ test local/SQLite/fake; không tuyên bố tất cả chạy trên PostgreSQL.
Chế độ regression chạy lại 24 case tài khoản: 20 case dùng PostgreSQL riêng,
4 case DB thiếu/lỗi/bootstrap dùng SQLite, fake hoặc không DB.
CI đã được cập nhật để chạy unit/build/HTTP smoke, Chromium E2E và PostgreSQL smoke.
Kết quả trên là local; trạng thái CI remote phải kiểm tra theo commit trên GitHub Actions.

Dependency mới: `argon2-cffi==25.1.0` trong `uv.lock`, React Router `7.18.7` và Playwright
`1.65.1` trong `package-lock.json`. Npm cài sạch từ manifests/lockfile đã đạt trong thư mục tạm;
audit npm runtime báo 0 vulnerabilities tại thời điểm chạy, không thay security audit đầy đủ.
Có warning ESLint 9 gián tiếp khi cài, dù cấu hình FE trực tiếp dùng ESLint 10 và lint đạt.

## 2. Python đã kiểm tra gì?

Các test nền/contracts/health/config/logging stage 1 được giữ và điều chỉnh kỳ vọng capability
cho backend stage 2; RAG vẫn khai báo foundation-only.

`tests/test_stage2.py` bổ sung:

- Password được hash Argon2id; token DB là digest, không trả password/hash/access thô trong JSON.
- Login/me, lỗi password/username an toàn, không có public register.
- Origin bắt buộc khi login; Origin/CSRF bắt buộc khi ghi.
- Notebook CRUD thật, trim/validation, tìm literal `%`, pagination và chặn owner_id từ client.
- Bob và admin đều không list/read/update/delete được notebook của Alice bằng đổi ID.
- Refresh đổi token; replay token cũ làm cả phiên hết hiệu lực.
- Access hết hạn có thể refresh; session hết hạn tuyệt đối không refresh được.
- Logout chặn cả cookie access/refresh cũ được copy lại.
- User thường không vào API admin; admin tạo user thường; trùng username/role escalation bị chặn.
- Khóa/mở khóa tài khoản thu hồi phiên cũ; user inactive không login; không khóa admin qua API.
- Thu hồi phiên ngoài user trả 404; thu hồi phiên hiện tại chặn request sau.
- Login limit được lưu ở DB; DB disabled hoặc thiếu migration trả 503 an toàn.
- Bootstrap CLI tạo admin một lần, không có default password.
- Purge chỉ xóa session đã hết hạn và refresh liên quan; giữ consumed digest khi session chưa hết TTL.
- CSRF byte không ASCII trả 403 thay vì 500; page cực lớn trả 422 thay vì overflow.
- Access/refresh không hoán đổi được; flag Secure và TTL đúng trong HTTPS TestClient giả lập.
- Password verify không chạy quá 2 tác vụ/worker trong test có instrument; cửa sổ limit hết hạn mở lại.
- Lỗi đóng session cũng trả 503 an toàn, không lộ raw error.

Migration test chạy stage 1 → stage 2 → stage 1 → stage 2 → base → head trên SQLite tạm,
xác nhận bảng và foundation record. PostgreSQL có bài migration/schema/concurrency riêng bên dưới.

## 3. FE đã kiểm tra gì?

- Các test dashboard stage 1 và cleanup request vẫn đạt.
- Route cần auth chuyển về login; user thường không render admin screen.
- Login thành công dẫn tới notebook thật từ API mock; không ghi token/password vào browser storage.
- Luồng tạo → mở → sửa → xác nhận xóa notebook qua UI.
- Tìm kiếm lại cùng query vẫn gọi lại API.
- Notebook 404 hiển thị lỗi an toàn, không echo payload kỹ thuật.
- Logout thất bại không giả trạng thái đã đăng xuất.
- Logout trả 401 (phiên đã vô hiệu) đưa về login; lỗi DB 503 vẫn không bị coi là revoke thành công.
- API client gửi credentials + CSRF, nhận 204; nhiều request 401 cùng tab chỉ refresh một lần.
- Response cũ/401 trễ sau đổi phiên không được áp lên account mới; request đã abort không refresh.
- Cookie CSRF encode lỗi không gây URI decoding crash.
- Login/logout/refresh dùng cùng Web Lock; tab nhận tín hiệu phiên đổi xóa state riêng và đọc lại identity.
- Anonymous boot-time 401 không phát broadcast làm nhiễu login tab khác.

Vitest dùng jsdom/mock responses, không được coi là database hoặc browser integration.

## 4. Browser và HTTP thật

`scripts/smoke_stage2.py` tạo SQLite tạm, hoặc PostgreSQL container riêng với `--postgres`,
và password ngẫu nhiên trong environment test,
chạy migration/bootstrap, mở Uvicorn + Vite preview ở port tạm. Không ghi password vào command-line
hoặc file cấu hình; browser trace/video/screenshot được tắt.

### HTTP qua proxy Vite thật

Login admin → cookie/CSRF → tạo/đọc/sửa/tìm notebook → tạo user thường →
kiểm tra quyền admin và owner hai chiều (GET/PUT/DELETE đều 404 ngoài quyền) →
refresh → xóa notebook → logout → gửi lại cookie cũ và bị 401.
CSRF giả trả 403 và database readiness probe trả `ok`. Script kiểm tra status, không chỉ in
thông báo thành công.

### Chrome thật

- Admin login; kiểm tra cookie access/refresh HttpOnly và SameSite.
- Admin tạo user qua giao diện và tạo notebook riêng.
- User trong browser context khác không mở được notebook admin bằng đổi URL.
- User tạo, mở/reload, sửa và xóa notebook của mình.
- User thu hồi phiên hiện tại, trở về login.
- Admin logout, trở về login; không có JavaScript pageerror trong bài kiểm thử.
- Hai tab cùng thiếu cookie access vẫn refresh thành công; logout một tab đưa cả hai về login.
- Logout/login sang user khác trong tab thứ nhất không giữ notebook/admin state cũ ở tab thứ hai.

Ba bài E2E này không bao phủ hết browser, mobile, accessibility hoặc mọi tình huống nhiều tab/lỗi.
Các process của smoke luôn được dừng, database tạm được dọn; không dừng server của người dùng.
Logs runtime nằm trong `.local/`, không đưa lên Git.

Trong lần chạy lại đã phát hiện lỗi dọn SQLite tạm trên Windows: browser/HTTP đạt nhưng
file còn bị giữ tại thời điểm cleanup. Đã sửa dừng cây process **theo đúng PID do smoke tạo**,
retry có giới hạn khi Windows nhả file và chỉ in kết quả thành công sau cleanup.
Chạy lại toàn bộ smoke/browser đạt; đã kiểm tra không còn server test và dọn file synthetic
còn sót từ lần thất bại. Không kill tất cả process Python/Node trên máy.

### Kiểm tra lại sau khi người dùng bật Docker

- Docker Engine **29.9.3** đã kết nối được; lúc bắt đầu không có container/image hiện có.
- Pull và chạy image `postgres:17.7-alpine`, digest
  `sha256:bb377b7239d2774ac8cc76f481596ce96c5a6b5e9d141f6d0a0ee371a6e7c0f2`.
- Script tạo container tên riêng với label test, random loopback port, memory limit và tmpfs,
  không dùng `.env`, credentials thật hoặc named volume.
- Migration roundtrip và schema check chỉ chạy trong DB rỗng do script sở hữu, trước khi seed.
  Không downgrade hay xóa database có sẵn.
- HTTP/Chrome/owner isolation/CSRF đạt trên PostgreSQL; hai refresh đồng thời cùng token
  chứng minh fail-closed. Rà soát sâu tiếp theo dùng 2 worker, 12 login đồng thời, các vòng
  refresh/disable và PUT/DELETE, kiểm tra forwarded IP giả, DB outage/recovery và restart BE.
- Đã dọn container sau kiểm thử; kiểm tra `docker ps -a` và `docker volume ls` không còn tài nguyên test.
   Image được giữ trong cache. Sau đợt test này, theo yêu cầu riêng của người dùng, đã dựng
   PostgreSQL local có volume cho ứng dụng; xem [thiết lập local](05_local_postgresql.md).
   Các smoke tiếp theo vẫn chỉ dùng container/database tạm riêng.

## 5. Chưa kiểm chứng và vấn đề còn mở

1. **Toàn bộ hạ tầng RAG:** chưa pull/start/kiểm chứng Redis, search, storage và RAG readiness cùng nhau.
   PostgreSQL stage 2 đã đạt trong phạm vi smoke riêng, không tự đóng các gate hạ tầng khác.
2. **Hai external-integration tests** của stage 1 mặc định skip; chưa bật khi hạ tầng chưa sẵn sàng.
3. Soak/stress lớn hơn, các race/fault khác và persistence với dữ liệu nghiệp vụ lớn còn cần test tiếp.
   Restart/recreate PostgreSQL local đã giữ được migration/foundation record trên named volume;
   không thay kiểm thử backup/restore hoặc vận hành production.
4. TLS thật, deploy qua reverse proxy thật, topology/browser fallback ngoài Chrome cần review/test.
5. Chưa có load dài hạn/backup/restore, full security audit, MFA/SSO hoặc password recovery.
6. Có Starlette TestClient/httpx deprecation warning; không làm test fail, cần theo dõi nâng dependencies.
7. CI remote cần xác minh theo commit trên GitHub Actions; chưa deploy production.

## 6. Tiêu chí đánh giá đúng

**Đạt trong phạm vi local:** code FE/BE trên SQLite và PostgreSQL hoạt động, test quyền owner/admin/phiên,
migration/schema, một số race/fault được chọn trên 2 worker và 3 luồng Chrome đã đạt.
**Chưa đạt nghiệm thu toàn bộ môi trường đích:** concurrency/load rộng hơn, hạ tầng và security review
còn thiếu bằng chứng. Không suy ra production-ready từ số test đạt.

Kết luận rà soát, lỗi đã sửa và phạm vi dùng ổn định: [04_stability_review.md](04_stability_review.md).

## 7. Kiểm tra lại trước commit bàn giao stage 2

**Ngày:** 30/11/2026, sau khi đã refactor backend theo nghiệp vụ.

- Chạy lại Ruff, mypy (34 files), pytest (74 đạt, 2 skipped), FE lint/types,
  Vitest (28 đạt) và Vite build: tất cả đạt.
- Foundation HTTP smoke và stage 2 SQLite HTTP smoke: đạt.
- Chạy lại `smoke_stage2.py --postgres --regression --workers 2 --browser --browser-channel chrome`:
  24 regression case đạt, 3 Chrome E2E đạt; migration roundtrip/schema check,
  owner/admin isolation, các race được chọn, DB outage/recovery và restart BE đạt.
- `uv lock --check`: đạt; npm runtime audit báo 0 vulnerabilities tại thời điểm chạy,
  không thay đánh giá bảo mật đầy đủ.
- Commit bàn giao bao gồm FE/BE stage 2, migration, backend refactor, tests/CI và tài liệu.
  Không đưa `.env` thật, mật khẩu local, DB, volume, dependency cache hoặc output test lên Git.
- Không đổi dữ liệu/phiên/tài khoản trong DB ứng dụng để kiểm thử. Các test nghiệp vụ sử dụng dữ liệu synthetic riêng.

Hai test toàn hạ tầng vẫn skip, warning TestClient Starlette/httpx vẫn còn.
Không suy ra production-ready hoặc CI remote đã đạt từ những kiểm tra local này.
