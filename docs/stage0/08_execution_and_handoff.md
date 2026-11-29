# Kế hoạch thực hiện stage 0 và bàn giao stage 1

**Trạng thái:** `DRAFT` · **Code sản phẩm trong giai đoạn này:** không.

## 1. Cách tổ chức công việc

Stage 0 chia thành work packages có đầu vào, người làm, artifact và exit condition. Các role dưới đây là nhu cầu trách nhiệm, **chưa phải nhân sự đã được phân công**.

| Vai trò | Trách nhiệm | Người thực tế |
|---|---|---|
| Product owner | Chốt scope, user, mục tiêu, ưu tiên và go/no-go | TBD |
| Data owner | Cấp phép corpus, classification, retention và reviewer | TBD |
| Technical lead | Kiến trúc, khả thi, backlog, contract và estimate | TBD |
| RAG/data engineer | Phân tầng tài liệu, parser/model hypotheses, evaluation design | TBD |
| QA/evaluation lead | Acceptance cases, labeling/review và release evidence | TBD |
| Security reviewer | Threat model, admin policy, provider/egress và upload risks | TBD |
| Infrastructure owner | Máy, access, GPU, network, storage, CI và cost | TBD |

Một người có thể kiêm nhiều role; quyết định nhạy cảm cần người có thẩm quyền phê duyệt, không để assistant tự phê duyệt thay.

## 2. Work packages

| ID | Việc cần làm | Đầu ra | Vai trò thực hiện / duyệt | Trạng thái |
|---|---|---|---|---|
| S0-W01 | Phân tích bài toán sản phẩm mới và xác định giả định cần kiểm chứng | `00`, danh sách yêu cầu/quyết định mở | Kỹ thuật / sản phẩm review | Đã soạn, chưa duyệt |
| S0-W02 | Workshop user/use case/scope | `01`, DEC-01/08 | Sản phẩm + nghiệp vụ | Chờ xác nhận |
| S0-W03 | Chốt dữ liệu/quyền/provider/retention | `03`, DEC-02..07 | Chủ dữ liệu + bảo mật | Draft, chờ quyết định |
| S0-W04 | Khảo sát workload và hạ tầng được phép | `06`, hardware CSV, DEC-10..12 | Hạ tầng + kỹ thuật | Chưa khảo sát |
| S0-W05 | Thu thập corpus khởi đầu hợp lệ | Document inventory và file ở kho đã duyệt | Chủ dữ liệu + RAG | Chưa có corpus |
| S0-W06 | Gán nhãn câu hỏi/evidence, review mẫu | Questions CSV và review log | Nghiệp vụ + QA | Chưa có nhãn thật |
| S0-W07 | Duyệt protocol, targets/deadlines | `04`, `05`, DEC-15 | QA + sản phẩm + RAG | Đã soạn protocol, chưa duyệt |
| S0-W08 | Review kiến trúc/invariant/risks | `02`, DEC-13, risk owner | Kỹ thuật + bảo mật | Đã soạn, chưa duyệt |
| S0-W09 | Lập backlog stage 1 và kế hoạch resource | Mục 6 bên dưới, estimate có giả định | Technical lead + hạ tầng | Backlog nháp |
| S0-W10 | Review exit gates và ký chuyển stage | DEC-14, G0-01..08 | Sản phẩm + dữ liệu + kỹ thuật | Chưa nghiệm thu |

## 3. Thứ tự thực hiện đề xuất

1. Review báo cáo và scope trước, tránh thu thập hàng loạt tài liệu chưa đúng mục tiêu.
2. Chốt data/provider policy trước khi gửi file hoặc test model.
3. Khảo sát workload/hardware song song với thu thập dữ liệu **sau khi có quyền tương ứng**.
4. Gán nhãn mẫu, phát hiện loại câu hỏi/nguồn thật sự khó.
5. Review acceptance/architecture với dữ liệu vừa nhận, điều chỉnh phạm vi nếu cần.
6. Duyệt go/conditional-go/hold và kế hoạch stage 1.

Không ấn định ngày hoàn thành khi chưa có owner và khả năng cung cấp dữ liệu. Sau phân công, mỗi WP cần deadline và lịch review cụ thể.

## 4. Công cụ và kiến thức theo công việc

| Work package | Công cụ | Kiến thức cần |
|---|---|---|
| W01–02 | Markdown, bảng tính, công cụ đọc PDF, wireframe tùy chọn | Requirements, user stories, phân biệt MVP/core |
| W03 | Policy tables, threat-model diagram, decision log | ACL/RBAC, privacy, data lifecycle, service trust |
| W04 | CSV survey, công cụ inventory được cấp phép; GPU info khi có quyền | CPU/RAM/VRAM, workload distributions, storage/TCO |
| W05–06 | Kho dữ liệu kiểm soát, checksum, annotation sheet | Provenance, evidence, labeling, data minimization |
| W07 | Dataset schema, metric dictionary, acceptance matrix | Precision/recall, correctness/faithfulness, leakage, sampling |
| W08–09 | Mermaid/draw.io, architecture/ADR docs, task tracker | Distributed jobs, idempotency, versioning, API boundaries |
| W10 | Checklist, biên bản approval | Risk acceptance, scope/change control, release gates |

Chưa cần cài model server, chạy Elasticsearch hoặc viết frontend để hoàn thành những đầu ra này.

## 5. Khi nào được làm spike hoặc script?

Chỉ bổ sung sau khi đồng ý mục đích và phạm vi, ví dụ:

- Script thống kê số trang/checksum trên corpus được phép.
- Thử parse một vài loại tài liệu để quyết định native/Docling/OCR.
- Kiểm tra model endpoint/API format trên dữ liệu synthetic.
- Đo sơ bộ footprint để loại phương án không khả thi.

Mỗi spike cần hypothesis, owner, allowed data/providers, budget/timebox, output và tiêu chí dừng. Script không được tự upload dữ liệu ngoài, cài dependency hoặc tải model khi chưa được phép.

**Lần bàn giao hiện tại:** chỉ tài liệu/biểu mẫu và kiểm tra metadata/checksum cục bộ; không có spike parsing/model, không có script sản phẩm được thêm.

## 6. Backlog nháp để giao stage 1

Các ticket dưới đây **chưa được triển khai**:

| Ticket | Việc stage 1 | Definition of Done dự kiến |
|---|---|---|
| S1-01 | Khởi tạo repo/cấu trúc monorepo và README | Chạy được hướng dẫn trên máy mới đủ quyền |
| S1-02 | Skeleton App API/RAG API/frontend | Service khởi động; chưa giả có feature nghiệp vụ |
| S1-03 | Compose DB/queue/search/object storage | Health/readiness và volumes rõ; không lộ port không cần |
| S1-04 | Config local/staging, secret references | `.env.example` không chứa secret; validation rõ |
| S1-05 | Khung schema/API contracts | Source/version/job/scope/citation/error/events được review |
| S1-06 | ORM/migration nền | Migration forward trên database sạch, rollback strategy |
| S1-07 | Lint/type/unit/integration CI | CI pass; dependencies/artifacts được pin phù hợp |
| S1-08 | Structured logging/request trace IDs | Log an toàn, liên kết request liên service |
| S1-09 | Synthetic fixtures và test nền quyền | Không cần corpus chưa duyệt; deny-empty được đặc tả |
| S1-10 | Developer guide và rà license/dependencies | Nêu phiên bản được chọn, license review và known limits |

Không bắt đầu ticket chứa dữ liệu nhạy cảm trước khi G0-02 đạt; không xem backlog là sự cho phép deploy.

## 7. Checklist hoàn tất stage 0

- [x] Có báo cáo, draft requirements, architecture và policy.
- [x] Có dataset protocol, acceptance matrix và survey hạ tầng.
- [x] Có biểu mẫu để điền dữ liệu/câu hỏi/phần cứng.
- [x] Có decision/risk register và backlog stage 1 nháp.
- [ ] Người thật được chỉ định cho các role và WP.
- [ ] Scope/ngôn ngữ/tài khoản/admin policy được duyệt.
- [ ] Data/provider/retention policy được duyệt.
- [ ] Có corpus khởi đầu hợp lệ, inventory/checksum và nhãn đã review.
- [ ] Có workload/hạ tầng dev/model access/ngân sách được xác nhận.
- [ ] Protocol, cách chốt target và deadlines được chấp thuận.
- [ ] Rủi ro mở có owner và phương án.
- [ ] Ghi go/conditional-go/hold với người duyệt và bằng chứng.

Các checkbox `[x]` chỉ xác nhận **artifact đã được soạn**, không phải nội dung đã được chấp thuận hoặc sản phẩm đã pass test.

## 8. Gói bàn giao

Stage 1 nhận phiên bản tài liệu đã review, decision log, permitted data manifest, annotation samples, infrastructure/access references và acceptance baseline.

Những việc chưa chốt phải đi kèm: ID, ảnh hưởng, owner, mốc phải chốt và phạm vi công việc được phép tiếp tục. Không truyền bí mật qua Markdown/Git.

## 9. Quản lý thay đổi

- Thay scope: cập nhật `01`, roadmap và DEC tương ứng.
- Thay policy: cập nhật `03`, security tests và derived-data behavior.
- Thay dataset/label: bump revision/checksum, không sửa raw đã freeze.
- Thay SLO: ghi workload/hardware/quality trade-off và người duyệt.
- Báo cáo `00` giữ ngày snapshot; trạng thái mới ghi vào decision/WP/checklist rồi phát hành bản mới.
