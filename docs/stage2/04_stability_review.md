# Rà soát độ ổn định Stage 2

**Ngày:** 30/11/2026 · **Phạm vi:** local development, dữ liệu synthetic, SQLite/PostgreSQL,
FE React/Vite, auth/session/notebook/admin. Không phải kiểm toán production độc lập.

## 1. Kết luận để đọc trước

**Sau các bản sửa, chưa còn lỗi chặn luồng stage 2 trong phạm vi đã kiểm thử. Có thể dùng
làm nền local cho stage 3.** Không thể nói “ổn định hết mọi tình huống” hoặc production-ready:
chưa soak/load dài hạn, persistence/backup/restore, mọi race/network fault hoặc security audit độc lập.

Đánh giá dựa trên việc đọc code, test hồi quy, database thật, nhiều worker/tab và fault injection;
không chỉ chạy lại những test happy-path đã có.

## 2. Phát hiện và xử lý

| ID | Vấn đề / rủi ro | Xử lý | Bằng chứng |
|---|---|---|---|
| R2-01 | Header CSRF có byte không ASCII gây `TypeError` và HTTP 500 | Kiểm tra ASCII/độ dài trước constant-time comparison; dữ liệu sai trả 403 | Test mới thất bại trước bản sửa, đạt sau sửa trên SQLite và PostgreSQL |
| R2-02 | `page` cực lớn gây overflow khi tạo SQL offset thay vì 422 | Giới hạn page 1–1.000.000 ở list notebook/admin | Test mới tái hiện 500 trước sửa; sau sửa trả 422 |
| R2-03 | Đổi phiên/tài khoản ở tab khác có thể giữ state cũ hoặc nhận 401 trễ của phiên cũ | Epoch phiên, bỏ response cũ, BroadcastChannel không chứa secret và remount state theo identity | FE unit và Chrome 2-tab logout/account-switch đạt |
| R2-04 | Anonymous boot 401 phát broadcast không cần thiết, có thể làm tab khác kẹt kiểm tra phiên khi login | Không broadcast anonymous 401; revalidate tab dưới lock dùng chung với login/logout/refresh | Đã bắt lỗi trong Chrome test; sau sửa, bộ deep test đạt 2 lần liên tiếp |
| R2-05 | Counter login nhiều bước có cửa sổ race lúc tạo/reset bucket, có thể trả 429 quá sớm | Atomic upsert cho PostgreSQL/SQLite | 12 request cùng username: đúng 10 × 401 và 2 × 429 trên 2 worker; cửa sổ hết hạn cho phép thử lại |
| R2-06 | Lock auth không có thứ tự chung với admin disable; mutation notebook có thể đọc row vừa bị xóa | Lock user → session → refresh, recheck active sau verify; khóa notebook khi PUT/DELETE | 5 vòng refresh-vs-disable và 5 vòng PUT-vs-DELETE trên PostgreSQL, không lỗi 500/503 |
| R2-07 | Hash mật khẩu đồng thời có thể tăng RAM nhanh | Semaphore 2 tác vụ password/worker | Test instrument verify đo tối đa 2 tác vụ; không phải benchmark RAM hoặc DDoS test |
| R2-08 | Chờ DB lâu hoặc lỗi khi đóng session có thể không trả 503 đúng | Timeout pool/connect/command 5 giây; bao cả context close trong xử lý lỗi | Fake cleanup failure trả 503 không lộ lỗi; pause DB thật trả 503, unpause dùng lại phiên được |
| R2-09 | Uvicorn mặc định có thể tin forwarded header từ loopback proxy, ảnh hưởng IP limiter | Lệnh/script local dùng `--no-proxy-headers`; deployment sau phải thiết kế trusted proxy riêng | Gửi forwarded IP giả và kiểm tra DB: không tạo bucket theo IP giả |

R2-01/02/04 có lỗi đã tái hiện cụ thể. Những mục hardening/lock/rate-limit là củng cố dựa trên
code review và test race được chọn; không khẳng định mọi race cũ đã được tái hiện hoặc loại bỏ hết.
Không sửa policy đã chốt: không public signup; admin không có bypass notebook riêng.
SQLite không có row-lock `FOR UPDATE` tương đương PostgreSQL; các kết luận mutation race trên
PostgreSQL không được suy ra thành bảo đảm concurrency tương tự cho SQLite.

## 3. Bằng chứng kiểm thử cuối

| Lớp | Kết quả |
|---|---|
| Bộ Python mặc định | **74 pass, 2 skipped** |
| Bộ FE unit/component/client | **28 pass**, 4 test files |
| Python lint/types | Đạt; Mypy 21 source files |
| FE lint/types/build | Đạt |
| Bộ regression tài khoản khi bật PostgreSQL | **24 pass**: 20 case dùng DB PostgreSQL riêng; 4 case DB thiếu/lỗi/bootstrap dùng SQLite hoặc fake/không DB |
| PostgreSQL deep smoke, **2 worker** | Đạt **2 lần độc lập liên tiếp** sau bản sửa cuối; mỗi lần dùng container/database mới |
| Chrome thật | **3 test pass mỗi lần**: nghiệp vụ, refresh/logout 2 tab, đổi account không giữ state cũ |
| Migration/schema | Upgrade → downgrade stage 1 → upgrade head, Alembic check không schema drift trên DB test |
| DB outage/recovery | Pause đúng container test; request trả 503; unpause rồi `/auth/me` lại 200 |
| Restart BE | Dừng đúng cây process do smoke tạo, mở lại 2 worker; cookie/session trước restart vẫn được BE xác nhận |
| Cleanup | Container/DB/process test được dọn; `.env`, server và volume của người dùng không bị reset |

Lệnh đã chạy:

```powershell
.\.venv\Scripts\python.exe scripts/smoke_stage2.py --postgres --regression --workers 2 --browser --browser-channel chrome
```

24 test ở chế độ PostgreSQL không có nghĩa cả 74 test Python đều đã chuyển sang PostgreSQL.
Case cookie Secure trong TestClient là kiểm tra flag với HTTPS giả lập, không phải kiểm chứng TLS thật.
Race tests có số vòng nhỏ và được chọn; không phải thử tải nhiều người dùng hay chạy liên tục nhiều giờ.

## 4. Phạm vi đã đọc/kiểm tra

- **BE:** input/output contracts, hash/token storage, expiry/replay/logout/revoke, CSRF/Origin/CORS,
  role/ownership, login throttle, khóa giao dịch, database lifecycle và lỗi/timeout.
- **FE:** routing, anonymous/auth state, trạng thái loading/error, retry/abort, dữ liệu cũ sau đổi phiên,
  nhiều tab, cookie-based auth và không lưu bearer/password vào localStorage/sessionStorage.
- **Database:** constraints/indexes, migration và schema drift, bootstrap/purge; không dùng database thật
  có dữ liệu để chạy test phá hủy.
- **Hướng dẫn/CI:** startup flags, khả năng chạy lại kiểm thử, danh sách phần chưa triển khai.
  CI đã bổ sung deep PostgreSQL regression nhưng chưa xác minh kết quả remote.

## 5. Còn gì trước production hoặc nghiệm thu vận hành?

1. Soak/load dài hạn, hạn mức notebook/session, resource budgeting và mọi race còn lại.
2. Backup/restore, nâng cấp/rollback và persistence với dữ liệu nghiệp vụ đại diện.
   PostgreSQL local đã giữ migration/foundation record qua restart/recreate với named volume,
   xem [05_local_postgresql.md](05_local_postgresql.md); DB regression vẫn dùng tmpfs riêng.
   Kiểm tra local này không thay nghiệm thu phục hồi và vận hành production.
3. TLS thật, reverse proxy/trusted forwarding, cookie/domain deployment, nhiều host và clock sync.
4. Password change/reset, account recovery, MFA/SSO hoặc policy enterprise nếu release cần.
5. Audit trail actor/target, monitoring/alert, vulnerability/license review đầy đủ và penetration/security review độc lập.
6. Browser/mobile/accessibility ngoài Chrome; fallback browser thiếu Web Locks/BroadcastChannel.
   Browser thiếu BroadcastChannel không được hứa đồng bộ UI tức thì; server vẫn kiểm tra quyền.
7. Redis/search/storage/RAG integration (hai test external hạ tầng hiện skip), CI remote và full deployment.

Những mục trên không bị che bằng số test pass. Chúng không đồng nghĩa notebook/auth local đang hỏng,
nhưng là lý do không gọi bản này “ổn định toàn bộ” hoặc public ứng dụng.

**Bàn giao Git:** xem lịch sử commit/push để xác định phiên bản; kết quả kiểm tra lại trước commit
được ghi tại [03_test_report.md](03_test_report.md#7-kiểm-tra-lại-trước-commit-bàn-giao-stage-2).
Commit/push không đồng nghĩa đã deploy hoặc đạt các gate production ở trên.
