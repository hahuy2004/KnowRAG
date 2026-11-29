# Sổ quyết định, rủi ro và câu hỏi cần xác nhận

**Phiên bản:** 0.2 · **Ngày:** 28/11/2026  
**Trạng thái chung:** mọi quyết định dưới đây còn `PROPOSED/TBD`; chưa có sign-off.

## 1. Quy trình ra quyết định

1. Người có thẩm quyền đọc phương án và đánh đổi.
2. Ghi lựa chọn, owner, người duyệt, ngày và bằng chứng.
3. Nếu dời: ghi lý do, deadline/mốc stage và giới hạn công việc được tiếp tục.
4. Cập nhật tài liệu nguồn sự thật theo `README`.
5. Thay đổi scope/security/SLO sau duyệt phải ghi impact và version, không sửa âm thầm.

Không coi “chưa trả lời” hoặc việc tài liệu được tạo là đồng ý.

## 2. Decision register

| ID | Quyết định cần chốt | Đề xuất ban đầu | Người duyệt theo vai trò | Hạn chốt | Trạng thái |
|---|---|---|---|---|---|
| DEC-01 | Scope release đầu | MVP text-first stage 0–5; Office/shared sau | Chủ sản phẩm | Trước stage 1 | PROPOSED |
| DEC-02 | Dữ liệu có được ra provider/evaluator ngoài? | Không nếu chưa được duyệt theo data class | Chủ dữ liệu + bảo mật | Trước dùng dữ liệu/model | PROPOSED |
| DEC-03 | Chính sách tài khoản | Nội bộ: admin/invite tạo trước; đăng ký công khai không mặc định bật | Chủ sản phẩm + bảo mật | Trước stage 2 | PROPOSED |
| DEC-04 | Role và quyền admin đọc nội dung | Tách quản trị kỹ thuật và quyền đọc; có thể kiêm role có audit | Chủ sản phẩm + bảo mật | Trước stage 1 thiết kế auth | PROPOSED |
| DEC-05 | Revoke với request/stream/URL đang chạy | Request mới tái xác thực; cơ chế dừng stream/TTL cần chốt | Chủ dữ liệu + kỹ thuật | Trước stage 7; baseline trước stage 1 | TBD |
| DEC-06 | Retention/xóa/backup/legal hold | Quy định riêng raw, artifact, index, log, history, backup | Chủ dữ liệu + vận hành | Trước dùng dữ liệu thật | TBD |
| DEC-07 | History/note/summary sau revoke/delete | Không dùng làm context mới ngoài quyền; cách hiển thị cần duyệt | Chủ dữ liệu + sản phẩm | Trước core; baseline trước stage 1 | PROPOSED |
| DEC-08 | Ngôn ngữ MVP và core | Core VI/EN/JA; ngôn ngữ ưu tiên MVP cần chọn | Chủ sản phẩm | Trước dataset/MVP | TBD |
| DEC-09 | Corpus/golden set khởi đầu và quyền sử dụng | Phân tầng theo dữ liệu mục tiêu, reviewer thật và holdout độc lập | Chủ dữ liệu + QA | Exit stage 0 hoặc conditional-go giới hạn | TBD |
| DEC-10 | Máy dev/repo/CI/network/model access | Dev-lite, Linux containers khi phù hợp; xác nhận tài nguyên và quyền truy cập trước khi cấu hình | Hạ tầng + kỹ thuật | Trước stage 1 | TBD |
| DEC-11 | Workload và tiêu chí phi chức năng | Điền `06`, chọn target đo theo `05` | Chủ sản phẩm + hạ tầng | Baseline trước stage 1; hoàn thiện trước load test | TBD |
| DEC-12 | Ngân sách/model thử và production | Adapter-first; model thử được duyệt trước, production chốt qua benchmark | Chủ ngân sách + kỹ thuật | Trước gọi API/thuê/tải model | TBD |
| DEC-13 | Identity/version/job/search projection | Giữ invariant trong `02`, chốt schema chi tiết stage 1 | Kỹ thuật | Review trước stage 1 | PROPOSED |
| DEC-14 | Go/conditional-go/hold stage 1 | Hiện tại HOLD; cần G0-01..08 | Chủ sản phẩm + chủ dữ liệu + kỹ thuật | Exit stage 0 | TBD |
| DEC-15 | Target chất lượng và quy tắc chấm | Duyệt protocol stage 0; target từng release chốt trước nghiệm thu liên quan | Sản phẩm + QA + RAG | Theo `05` | PROPOSED |

## 3. Câu hỏi P0 — cần trả lời trước khi dựng sản phẩm

1. Ai là chủ sản phẩm và ai có quyền duyệt sử dụng tài liệu?
2. Bản đầu chọn PDF text/TXT/MD hay bắt buộc Office/scan/shared ngay?
3. Người dùng đầu tiên là cá nhân/nhóm nào? Câu hỏi quan trọng nhất họ cần giải quyết?
4. Dữ liệu nào được phép dùng để phát triển? Có bản public/synthetic thay thế khi chờ duyệt nội bộ không?
5. Có cho phép gọi model/LLM judge ngoài tổ chức không; nếu có, loại dữ liệu/provider nào?
6. Tài khoản do admin cấp, invite, đăng ký hay SSO? Có bắt buộc hệ danh tính doanh nghiệp từ đầu không?
7. Technical admin có được đọc tài liệu riêng tư hay chỉ quản trị dịch vụ?
8. Có máy dev, GPU hoặc model endpoint nào thật sự được cấp? Ai cấp quyền?
9. Có bao nhiêu tài liệu/trang hiện tại và ước lượng bao nhiêu người hỏi cùng lúc?
10. Ai cung cấp/chấm câu hỏi và evidence; dữ liệu được giữ bao lâu?

## 4. Câu hỏi P1 — cần chốt trước release tương ứng

- Chất lượng và thời gian phản hồi nào là chấp nhận được theo tác vụ?
- Thu hồi quyền có phải dừng stream đang chạy ngay không? URL download sống bao lâu?
- History/note đã lưu có bị ẩn/redact khi nguồn bị thu hồi không?
- Khi nguồn bị xóa nhưng đang ở backup, chính sách phục hồi/xóa tiếp là gì?
- Bảng Excel cần đọc hiểu hay tính toán/lọc tổng hợp?
- Citation phải tới trang, đoạn, bbox hay cell?
- Triển khai offline hoàn toàn hay có egress allowlist?
- Ai nhận alert, xử lý ngoài giờ và chịu trách nhiệm restore?
- Khi model/search lỗi, có chấp nhận chế độ text/BM25-only không?

## 5. Risk register

Mức độ dưới đây là đánh giá định tính sơ bộ, chưa phải kết quả kiểm toán.

| ID | Rủi ro | Mức | Hành động giảm thiểu | Owner vai trò / mốc |
|---|---|---|---|---|
| R-01 | Scope quá rộng, không có MVP rõ | Cao | Duyệt DEC-01; ưu tiên theo use case | Sản phẩm / stage 0 |
| R-02 | Dùng dữ liệu/model không được phép | Rất cao | DEC-02/06/09; không egress trước duyệt | Chủ dữ liệu, bảo mật / trước corpus |
| R-03 | Source filter/cache/history làm lộ dữ liệu | Rất cao | Scope contract, deny-empty, test mọi bề mặt | Backend/RAG/QA / stage 2–9 |
| R-04 | Parser mất bảng/scan/ngữ nghĩa Office | Cao | Corpus đại diện, quality signals, native adapters | RAG / stage 3–6 |
| R-05 | Citation gần nghĩa nhưng không hỗ trợ claim | Cao | Claim/evidence rubric và human review | RAG, nghiệp vụ / stage 5–9 |
| R-06 | GPU thiếu/chung workload làm chậm | Cao | Hardware inventory, token/load profile, admission control | Hạ tầng / stage 0,4–10 |
| R-07 | Retry/xóa/version gây dữ liệu rác hoặc hồi sinh | Cao | Idempotency, tombstone, activation/reconciliation | Backend/RAG / stage 3–7 |
| R-08 | Benchmark leakage/sai metric dẫn tới chọn sai | Cao | Source-family split, manifests, ablation, raw outputs | QA/RAG / xuyên suốt |
| R-09 | Self-host chi phí cao hơn dự kiến | Trung bình–cao | TCO, budgets, model sizing và usage metering | Ngân sách/hạ tầng / trước chi phí |
| R-10 | Không có người chấm nghiệp vụ | Cao | Chỉ định reviewer/adjudicator trước mở rộng corpus | Sản phẩm / stage 0 |
| R-11 | Yêu cầu, quyết định và cấu hình giữa các tài liệu thiếu nhất quán | Trung bình | Version tài liệu, truy vết requirement/decision và review thay đổi | Kỹ thuật / stage 0 |
| R-12 | Demo có code nhưng không vận hành được | Cao | Release gate, runbook, restore/load/fault tests | Kỹ thuật/vận hành / stage 9–10 |
| R-13 | License/dependency/model không phù hợp | Cao | License/security review trước chọn artifact | Kỹ thuật/pháp chế nếu có / stage 1+ |

Người thật, deadline lịch và bằng chứng đóng rủi ro: `TBD`; ghi vào biên bản khi phân công.

## 6. Mẫu biên bản quyết định

```text
Decision ID:
Status: PROPOSED / APPROVED / REJECTED / DEFERRED
Question:
Options reviewed:
Chosen option:
Reason and trade-offs:
Impacted requirements/documents:
Data/security/cost impact:
Owner:
Approver(s):
Approval date and evidence:
Deferred conditions/deadline (if any):
```

Không có chữ ký hoặc phê duyệt được điền sẵn.

## 7. Mẫu kết luận chuyển stage

```text
Stage: 0 -> 1
Decision: GO / CONDITIONAL-GO / HOLD
Approved scope:
Allowed data:
Allowed providers:
Open blockers:
Accepted deferrals with owners and dates:
Conditions that must NOT be bypassed:
Approvers and evidence:
```

**Hiện tại:** chưa có biên bản được duyệt; báo cáo `00` giữ trạng thái HOLD.
