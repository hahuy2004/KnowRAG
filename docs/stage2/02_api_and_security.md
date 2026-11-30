# API, phân quyền và bảo mật Stage 2

## 1. Chính sách người dùng đã chọn

Ngày 30/11/2026, người dùng xác nhận trong trao đổi triển khai:

| Quyết định | Lựa chọn áp dụng |
|---|---|
| Cấp tài khoản | Admin tạo user thường; không mở đăng ký công khai |
| Notebook riêng | Chỉ owner được list/read/update/delete; admin không có bypass |
| Phiên | Access mặc định 15 phút; phiên/refresh tối đa 7 ngày; rotation, replay detection và revoke tại BE |

Đây là baseline triển khai local theo yêu cầu, không thay sign-off bảo mật, dữ liệu hoặc production.
Không sửa hồ sơ stage 0 thành “đã duyệt toàn bộ”.

## 2. API đã code

Tất cả path dưới đây thuộc BE, prefix `/api/v1`. RAG không có các endpoint này.

| Method/path | Công dụng | Điều kiện |
|---|---|---|
| `POST /auth/login` | Đăng nhập bằng username/password, set cookie | Trusted Origin, rate limit, DB có schema |
| `GET /auth/me` | User hiện tại, CSRF token, thời hạn phiên | Access/session hợp lệ và user active |
| `POST /auth/refresh` | Rotation access/refresh | Refresh hợp lệ + Origin/CSRF |
| `POST /auth/logout` | Revoke phiên và xóa cookie | Refresh/session hợp lệ + Origin/CSRF, dùng được khi access đã hết hạn |
| `GET /auth/sessions` | Tối đa 100 phiên còn hiệu lực gần nhất của mình | Access hợp lệ |
| `DELETE /auth/sessions/{uuid}` | Thu hồi một phiên của mình | Access + Origin/CSRF; phiên người khác trả 404 |
| `GET /notebooks?q=&page=1&page_size=12` | List/tìm substring theo title/phân trang của mình | Access; page 1–1.000.000, page size 1–100 |
| `POST /notebooks` | Tạo notebook, owner lấy từ identity BE | Access + Origin/CSRF |
| `GET /notebooks/{uuid}` | Đọc notebook riêng | Access + owner |
| `PUT /notebooks/{uuid}` | Thay title/description | Access + owner + Origin/CSRF; không phải partial PATCH |
| `DELETE /notebooks/{uuid}` | Xóa notebook riêng | Access + owner + Origin/CSRF |
| `GET /admin/users?page=1&page_size=20` | List tài khoản | Admin; page 1–1.000.000, page size 1–100 |
| `POST /admin/users` | Tạo user thường | Admin + Origin/CSRF; không nhận field role |
| `PATCH /admin/users/{uuid}` | Khóa/mở khóa user thường | Admin + Origin/CSRF; revoke mọi phiên của user |

Các status chính: 200/201/204 thành công; 401 chưa xác thực; 403 thiếu quyền/CSRF;
404 không có/không được xem; 409 trùng username; 422 invalid/extra fields; 429 login limit;
503 DB chưa sẵn sàng. Error envelope và request ID kế thừa stage 1, không echo input/password/DSN.

### Hợp đồng dữ liệu

- User create: `username` 3–64 ký tự `[a-zA-Z0-9_.-]`, chuẩn hóa lowercase;
  `display_name` 1–120; `password` 12–128. Login password tối đa 128.
- Notebook create/PUT: `title` sau trim không rỗng, tối đa 200; `description` tối đa 2000, mặc định rỗng.
- Không nhận `owner_id`, `role` hoặc `scope` do client tự cấp.
- Timestamp nghiệp vụ là Unix seconds UTC; FE đổi sang giờ địa phương khi hiển thị.
- Schemas business ở `backend/auth/schemas.py`, `backend/users/schemas.py` và
  `backend/notebooks/schemas.py`; input primitives chung ở `backend/core/schemas.py`.
  FE Zod ở `frontend/src/lib/workspace-contracts.ts`.
  Contracts source/evidence stage 1 vẫn là chuẩn bị, không phải endpoint đọc tài liệu.

## 3. Cơ chế session thực tế

**Không dùng JWT trong bản này.** Access và refresh là token opaque 256-bit, tạo bằng
`secrets.token_urlsafe(32)`. Browser giữ cookie; DB chỉ giữ SHA-256 digest token.
Mỗi API bảo vệ tra DB để kiểm tra session, expiry, revoke và trạng thái user.

1. Login verify Argon2id (64 MiB, 3 iterations, parallelism 4), tạo session và một refresh digest.
2. Access sống 900 giây mặc định; session hết hạn tuyệt đối sau 604800 giây, không trượt khi refresh.
3. Refresh khóa bản ghi giao dịch, dùng conditional update để tiêu thụ token cũ một lần.
4. Tạo access/refresh mới; access cũ không còn hợp lệ.
5. Dùng lại refresh đã consumed → revoke cả session. Digest cũ được giữ đến khi session hết TTL.
6. Logout/revoke/disable user có hiệu lực với request mới ở BE. Không có cơ chế cancel request
   đã vượt qua bước xác thực và đang chạy; chưa có stream/SSE cần hủy.
7. CLI purge dọn session hết TTL và dữ liệu liên quan; expiry không phụ thuộc việc đã chạy purge.

Đã kiểm chứng hai refresh đồng thời dùng cùng token trên PostgreSQL: một trả 200, một trả 401;
request sau dùng cookie thắng cũng bị 401 do replay đã thu hồi cả phiên.
Rà soát sâu đã bổ sung 2 worker, login burst, refresh/disable và PUT/DELETE đồng thời, DB tạm
ngưng rồi phục hồi và session qua restart BE. Khóa auth theo thứ tự user → session → refresh;
notebook mutation khóa row trước thay đổi. Chưa thay stress/soak test hoặc mọi race có thể xảy ra.
Chưa có grace window retry refresh; mất response sau rotation có thể yêu cầu login lại.

## 4. Cookie, CSRF và FE

| Cookie | HttpOnly | Path | Công dụng |
|---|---|---|---|
| `da_access` | Có | `/api` | Xác thực các API bảo vệ |
| `da_refresh` | Có | `/api/v1/auth` | Refresh/logout |
| `da_csrf` | Không | `/` | FE lấy token để gửi `X-CSRF-Token` |

Cookie host-only, `SameSite=Lax`. Local HTTP dùng `Secure=false`, có setting cho HTTPS;
environment production vẫn bị từ chối. Cookie path giảm bề mặt gửi, không phải ranh giới
phân quyền; BE luôn kiểm tra session.

Tất cả thao tác ghi notebook/admin/session yêu cầu trusted `Origin` và CSRF header khớp
cookie **và digest ở session**. Login cũng yêu cầu trusted Origin để chống login CSRF.
CORS credentials chỉ cho origins explicit; không wildcard. Vite proxy giữ browser gọi cùng origin.

FE không lưu bearer/password trong localStorage hoặc sessionStorage. Khi access hết hạn,
API client thử refresh một lần; có single-flight trong tab và một Web Lock chung cho login/logout/refresh
khi browser hỗ trợ. BroadcastChannel chỉ gửi tín hiệu phiên đổi, không gửi bearer/password/user data.
Phản hồi thuộc epoch phiên cũ bị bỏ; tab khác xóa state riêng và đọc lại identity dưới cùng lock.
401 lúc boot anonymous không phát broadcast để tránh hủy login đang chạy ở tab khác.
BE trả lỗi revoke thì FE không giả logout thành công.

## 5. Phân quyền thật tại BE

- Identity lấy từ access digest → session → user, không lấy user ID trong request body.
- Mọi truy vấn notebook có `owner_id == identity.user.id`; read/update/delete ngoài quyền đều 404.
- Role admin chỉ cho quản lý tài khoản. Nó không thêm quyền đọc notebook của người khác.
- Admin chỉ tạo user thường; extra field `role=admin` bị 422.
- API không cho khóa hoặc đổi role admin. Bootstrap admin chỉ qua CLI local có quyền DB,
  bị chặn nếu đã có admin/marker; marker unique chống bootstrap hai lần.
- Khóa hoặc mở khóa user đều revoke phiên cũ. Mở khóa không phục hồi phiên đã bị revoke.
- Nền source grants/ACL chia sẻ chưa có bảng hoặc route; không tuyên bố helper scope đã là ACL đầy đủ.

## 6. Giới hạn login và triển khai

LoginBucket trong DB: 10 lượt/username và 50 lượt/IP trong cửa sổ 300 giây, tính cả lượt thành công.
Atomic upsert xử lý create/reset/increment; 12 lượt đồng thời đã kiểm chứng đúng 10 lượt 401,
2 lượt 429 trên 2 worker. Password hashing/verification được giới hạn 2 tác vụ đồng thời mỗi worker.
Username/IP được dùng qua digest key; không log raw password hoặc token. IP lấy từ kết nối,
không tự tin header do browser gửi khi chạy với `--no-proxy-headers` như hướng dẫn;
đã kiểm tra forwarded IP giả không tạo bucket cho IP đó. Khi qua proxy local nhiều user có thể cùng IP;
trước triển khai thật phải review trusted proxies/rate limit policy.

Login/session/notebook phụ thuộc DB; không cần Redis cho session stage 2. Rate limit này không
thay distributed edge protection, WAF, body-size/concurrency tuning hoặc load/security test.

Pool acquisition/connect/command timeout của DB trong ứng dụng là 5 giây cho PostgreSQL;
SQLite có busy timeout tương ứng. Đây không phải timeout tổng của cả request.
Lỗi query hoặc đóng session đều được đổi thành 503 an toàn. Case pause DB đã trả 503 rồi
kết nối hồi phục sau unpause; không tuyên bố mọi loại lỗi network/failover đã được bao phủ.

Chưa có: password change/reset, MFA/SSO, email/invite flow, audit journal actor/target chuyên biệt,
quản lý admin sau bootstrap, production TLS/cookie domain topology, backup/restore, RBAC nâng cao,
grant chia sẻ tài liệu hoặc security assessment độc lập. Request logs/request ID không phải audit
trail đầy đủ cho hệ thống production.
