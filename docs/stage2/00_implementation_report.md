# Báo cáo code đã triển khai — Stage 2

**Ngày:** 30/11/2026 · **Phạm vi:** phát triển local, chỉ tài khoản/dữ liệu synthetic khi kiểm thử.
**Trạng thái:** đã code, kiểm thử SQLite và PostgreSQL thật trong container tạm; chưa nghiệm thu production.

## Stage này thực hiện việc gì?

**Stage 2 xây tài khoản, notebook cá nhân và nền phân quyền.** Stage 1 chỉ có bộ khung,
chẩn đoán hệ thống và contracts. Stage này bổ sung việc lưu tài khoản/notebook, đăng nhập
và kiểm tra ai được phép thực hiện từng thao tác.

Các nhóm việc:

1. Xây xác thực đăng nhập và vòng đời phiên: hết hạn, refresh, đăng xuất, thu hồi.
2. Cho admin tạo/khóa/mở khóa tài khoản thường, nhưng không được đọc notebook riêng của họ.
3. Cho mỗi tài khoản quản lý notebook của mình qua cả giao diện và API.
4. Thêm bảng/migration và kiểm thử chống truy cập chéo tài khoản.
5. Viết hướng dẫn chạy, bootstrap admin và bàn giao rõ phần còn cần kiểm chứng.

**Người dùng hiện có thể làm gì?** Đăng nhập → xem/tìm danh sách notebook → tạo notebook →
mở/đổi tên/sửa mô tả/xóa → xem/thu hồi phiên → đăng xuất. Admin có thêm màn hình quản lý tài khoản.

## Tóm tắt chức năng đã code

- **FE:** màn hình đăng nhập; routing và route cần đăng nhập; dashboard notebook có tìm kiếm,
  phân trang/loading/error/empty; tạo/sửa/xóa có xác nhận; notebook shell; trang phiên; trang admin.
- **BE:** API auth, session, user administration và notebook CRUD; Argon2id; access/refresh
  opaque tokens; cookie HttpOnly; CSRF/Origin; refresh rotation/replay detection; ownership check.
- **Database:** migration `0002_accounts_notebooks` tạo 5 bảng nghiệp vụ/kỹ thuật; giữ migration stage 1.
- **RAG API:** vẫn là service nền stage 1. **Không có xử lý tài liệu, embedding, retrieval hoặc gọi model.**
- **Kiểm thử sau rà soát:** 74 test Python và 28 test FE đạt; 3 bài Chrome E2E thật đã đạt;
  build/lint/types và HTTP smoke được chạy local. PostgreSQL migration/schema, owner isolation,
  CSRF, refresh/logout và hai request refresh đồng thời đã đạt. Hai test toàn bộ hạ tầng vẫn skip.
  Deep regression PostgreSQL 2 worker đạt hai lần liên tiếp, gồm một số race, DB outage/recovery
  và giữ phiên qua restart BE. Chi tiết tại [04_stability_review.md](04_stability_review.md).
- **Chưa xác nhận:** đầy đủ Docker runtime cho Redis/search/storage/RAG, CI remote, TLS/production,
  tải lớn hoặc kiểm toán bảo mật toàn hệ thống.

**Cách đọc bảng:** “Công dụng” giải thích chức năng dùng làm gì; “Phần chưa triển khai / lưu ý”
không phải là chức năng đã có. Test PostgreSQL trong container tạm cũng không thay nghiệm thu production.

## 1. FE đã code chức năng gì?

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| FE2-01 | Trang đăng nhập | Đăng nhập bằng tài khoản do admin cấp; báo lỗi an toàn | `frontend/src/pages/login.tsx` | Không có đăng ký công khai, SSO hoặc quên mật khẩu |
| FE2-02 | Routing, kiểm tra phiên và route cần đăng nhập | Khôi phục phiên khi mở/reload; chuyển về login khi hết quyền; chặn màn admin với user thường | `frontend/src/App.tsx`, `frontend/src/auth.tsx` | Route guard FE không thay kiểm tra quyền BE |
| FE2-03 | Danh sách notebook, tìm theo tên, phân trang | Xem dữ liệu notebook thật thuộc tài khoản hiện tại | `frontend/src/pages/notebooks.tsx` | Không tìm trong nội dung tài liệu; chưa có tài liệu |
| FE2-04 | Form tạo notebook | Lưu tên/mô tả xuống database qua BE | Trang notebooks | Không cho browser gửi owner ID để tự chọn chủ sở hữu |
| FE2-05 | Mở, sửa tên/mô tả và xác nhận xóa notebook | Quản lý notebook riêng | `frontend/src/pages/notebook-detail.tsx` | Xóa thật, chưa có thùng rác/khôi phục; chưa có file phải purge |
| FE2-06 | Notebook shell | Chia khung nguồn tài liệu, hội thoại và dẫn chứng để phát triển tiếp | Trang notebook detail | Chỉ là shell; không có upload, chat, viewer/citation hoặc dữ liệu giả |
| FE2-07 | Trang quản lý tài khoản của admin | Tạo user thường, xem danh sách/phân trang, khóa/mở khóa | `frontend/src/pages/admin-users.tsx` | Không tạo role admin từ FE; chưa có email mời hoặc UI reset mật khẩu |
| FE2-08 | Trang phiên đăng nhập | Xem tối đa 100 phiên còn hiệu lực gần nhất và thu hồi phiên | `frontend/src/pages/sessions.tsx` | Chưa nhận diện thiết bị, vị trí IP hoặc có cảnh báo đăng nhập |
| FE2-09 | API client typed, CSRF, refresh/retry một lần, loại phản hồi của phiên cũ | Giữ giao diện khi access hết hạn và không áp dữ liệu cũ sau đổi tài khoản | `frontend/src/lib/http.ts`, `workspace-contracts.ts` | Single-flight; login/logout/refresh dùng chung Web Lock nếu hỗ trợ; vẫn có fallback theo tab |
| FE2-12 | BroadcastChannel đồng bộ login/logout/đổi user giữa tab | Xóa trạng thái notebook riêng và revalidate identity khi phiên đổi | `frontend/src/auth.tsx`, layout | Đã test Chrome; browser thiếu BroadcastChannel cần reload để đồng bộ UI, BE vẫn kiểm tra quyền |
| FE2-10 | Giao diện responsive, loading/error/empty và logout chờ BE | Không báo thao tác thành công khi BE thất bại; dùng được ở nhiều kích thước màn hình | Layout, pages, styles | Chưa có đánh giá accessibility toàn diện hoặc đủ mọi browser/mobile |
| FE2-11 | Giữ trang kiểm tra hệ thống tại `/system` | Xem trạng thái hạ tầng và danh sách chức năng stage 2 | System dashboard | Trang chẩn đoán public local; không trả secret hoặc dữ liệu notebook |

**Không lưu password, access token hoặc refresh token vào localStorage/sessionStorage.**
Access/refresh ở cookie HttpOnly; CSRF token ở cookie đọc được bởi JavaScript và được BE đối chiếu.

## 2. BE đã code chức năng gì?

Backend hiện chia theo nghiệp vụ, tách router/schemas/service; xem
[báo cáo refactor và kiểm thử](06_backend_refactor.md). API và DB schema không đổi.

| ID | Chức năng đã code | Công dụng | File/thư mục | Phần chưa triển khai / lưu ý |
|---|---|---|---|---|
| BE2-01 | Login và `/auth/me` | Xác thực tài khoản, trả thông tin user/phiên an toàn | `backend/auth/`, `backend/core/security.py`, `backend/core/dependencies.py` | Không trả password hash hoặc access/refresh thô trong JSON; CSRF token được phép đọc bởi FE |
| BE2-02 | Access 15 phút; phiên tối đa 7 ngày | Giới hạn thời gian sử dụng phiên | AuthSession + settings | TTL cấu hình được trong phạm vi validation; phiên không trượt thêm 7 ngày mỗi lần refresh |
| BE2-03 | Refresh rotation và phát hiện token cũ bị dùng lại | Đổi access/refresh; dùng lại refresh đã tiêu thụ sẽ thu hồi cả phiên | `backend/auth/service.py` | Fail closed; hai refresh đồng thời không được phối hợp có thể buộc đăng nhập lại |
| BE2-04 | Logout và thu hồi phiên cụ thể | Vô hiệu hóa phiên ở DB, không chỉ xóa cookie FE | Auth routes | Request mới bị chặn; không tuyên bố hủy thao tác đã xác thực và đang chạy |
| BE2-05 | Hash mật khẩu Argon2id; chỉ lưu digest token | Không lưu mật khẩu hoặc bearer token thô trong DB | `backend/core/security.py` | Chưa có MFA, password reset/change hoặc tích hợp nhà cung cấp danh tính |
| BE2-06 | CSRF + Origin allowlist, cookie HttpOnly/SameSite | Kiểm tra thao tác ghi và chống request từ origin không tin cậy | Security + shared application | `Secure=false` chỉ cho HTTP loopback; chưa nghiệm thu TLS/production |
| BE2-07 | Giới hạn login theo username và IP bằng atomic upsert | Không mất bộ đếm hoặc trả 429 giả khi nhiều request tạo/reset bucket | LoginBucket + auth | 10 lượt/username, 50 lượt/IP/5 phút; 12 request đồng thời trên 2 worker đã test; không thay WAF/DDoS review |
| BE2-08 | API admin tạo/list/khóa/mở khóa user | Cấp tài khoản nội bộ và thu hồi phiên khi thay trạng thái | `backend/users/` | User thường bị 403; không đổi role hoặc khóa admin qua API này |
| BE2-09 | Notebook CRUD, tìm tên, phân trang | Lưu dữ liệu notebook thật, mọi truy vấn giới hạn theo owner từ phiên | `backend/notebooks/` | Admin không có bypass; notebook ngoài quyền trả 404 |
| BE2-10 | Typed input/output, validation và lỗi an toàn | Chặn field ngoài hợp đồng, ID sai hoặc dữ liệu quá dài | `schemas.py` trong từng module, `backend/core/schemas.py`, shared error handling | Không phải bảo đảm tuyệt đối chống mọi lỗi bảo mật |
| BE2-11 | Kết nối DB theo lifecycle và 503 khi chưa cấu hình/thiếu migration | Không giả notebook/auth đang hoạt động nếu DB chưa sẵn sàng | `backend/db/session.py`, `backend/main.py` | Không tự migrate hoặc tạo schema khi API mở |
| BE2-12 | CLI bootstrap admin và purge dữ liệu phiên hết hạn | Khởi tạo admin rõ ràng, bảo trì session/refresh/login counters | `backend/cli.py` | Không có password mặc định; purge là lệnh thủ công, chưa có scheduler |
| BE2-13 | Giới hạn 2 tác vụ password/worker, timeout DB, khóa theo thứ tự thống nhất | Giảm đột biến RAM, chờ DB vô hạn và lỗi race trong auth/notebook | Main, auth, admin, DB, notebook | Chỉ một số case concurrency/fault đã được kiểm chứng, không phải soak/load test production |

## 3. Database đã thêm gì?

| Bảng | Công dụng |
|---|---|
| `users` | Username chuẩn hóa, tên hiển thị, password hash, role và trạng thái |
| `auth_sessions` | Owner phiên, digest access/CSRF, thời điểm hết hạn và thu hồi |
| `refresh_tokens` | Digest refresh, phiên tương ứng và dấu đã tiêu thụ để phát hiện replay |
| `login_buckets` | Bộ đếm giới hạn login có thời hạn |
| `notebooks` | Tên/mô tả notebook, owner, thời điểm tạo/cập nhật |

Migration giữ nguyên `system_metadata` của stage 1. Foreign keys được bật cả khi test SQLite.
Đã kiểm tra stage 1 → stage 2 → downgrade stage 1 → upgrade lại trên DB tạm.
Đã chạy thêm migration lên head → về stage 1 → lên head và `alembic check` trên PostgreSQL
trong container do smoke tạo; không có schema drift được phát hiện.
**Downgrade stage 2 xóa dữ liệu tài khoản, phiên và notebook; không dùng trên dữ liệu thật
nếu chưa có kế hoạch backup/rollback.**

## 4. RAG, quyền dữ liệu và hạ tầng

- Không có thay đổi nghiệp vụ RAG, tải model hoặc ingest corpus.
- Scope/evidence contracts stage 1 vẫn còn; stage 2 không nhận scope tự cấp từ client để đọc tài liệu.
- Đã có nền identity/owner để stage 3 nối source với notebook. **Chưa có bảng source grants,
  ACL chia sẻ hoặc kiểm thử quyền trên nguồn/retrieval thực**, vì chưa có những endpoint đó.
- Chỉ cần DB để dùng auth/notebook; không bắt buộc chạy Redis/search/storage/RAG cho luồng này.
- `/health/ready` vẫn kiểm tra bộ hạ tầng đầy đủ, có thể 503 dù auth/notebook đang chạy được.
  `readiness_scope=infrastructure_only`, `business_features_ready=false` không phải kết quả nghiệm thu nghiệp vụ stage 2.
- Người dùng đã bật Docker Engine. Đã kiểm thử bằng `postgres:17.7-alpine` trong container tạm
  với port loopback ngẫu nhiên và tmpfs; không dùng `.env` hoặc volume của người dùng.
  Compose config đã được Docker Compose kiểm tra, nhưng chưa khởi chạy Redis/search/storage/RAG.

## 5. Phần không thuộc stage 2

Upload/parsing/OCR/chunking, embedding/search, chat/LLM/streaming, citation viewer, note/summary,
chia sẻ notebook/tài liệu, SSO/MFA/password recovery, production deployment hoặc security sign-off.

## 6. Kết quả bàn giao và phần còn lại

**Đã chứng minh local:** luồng FE/BE/database trên SQLite và PostgreSQL tạm hoạt động với dữ liệu
synthetic; API owner/admin isolation, CSRF, refresh/replay/logout, migration/schema và Chrome E2E đạt.
Một tình huống hai refresh đồng thời trên PostgreSQL đã kiểm chứng fail-closed.
**Chưa thể coi stage 2 nghiệm thu đầy đủ trên môi trường đích:** còn soak/load, nhiều topology/race/fault khác,
toàn bộ hạ tầng, CI remote và review bảo mật trước mở truy cập.

Xem [báo cáo kiểm thử](03_test_report.md) và [cách chạy](01_local_setup.md). Chưa commit/push
hoặc deploy trong lần xây stage 2 này.
