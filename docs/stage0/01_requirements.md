# Đặc tả yêu cầu — Stage 0

**Trạng thái:** `PROPOSED` · **Ngày:** 28/11/2026 · **Người duyệt:** `TBD`

## 1. Mục tiêu và giới hạn

Xây trợ lý hỏi đáp trên nguồn tài liệu được cấp quyền, có citation kiểm chứng, xử lý nền và lịch sử riêng. Không coi việc LLM trả lời trôi chảy là bằng chứng chính xác.

| Mục tiêu | Chỉ số cần thu | Khi xác nhận |
|---|---|---|
| Tra cứu nhanh hơn cách thủ công | Thời gian hoàn thành tác vụ, tỷ lệ phải mở tài liệu lại | Pilot, so sánh cùng tác vụ |
| Trả lời bám nguồn | Correctness, grounded claims, abstention | Benchmark + human review |
| Citation kiểm chứng được | Citation correctness/coverage, vị trí và quyền nguồn | Stage 5 trở đi |
| Dữ liệu không vượt quyền | Test isolation ở mọi đường truy xuất | Stage 2 trở đi |
| Vận hành có kiểm soát | Latency, queue lag, lỗi, recovery, cost | Stage 3–10 |

Chưa gán mục tiêu cải thiện số học cho giá trị nghiệp vụ; người nghiệp vụ cần xác nhận baseline.

## 2. Thuật ngữ

- **Notebook:** không gian làm việc/collection; không tự đồng nghĩa tenant bảo mật.
- **Source:** danh tính tài liệu; tên hiển thị có thể đổi, ID không đổi.
- **Document version:** bản nội dung bất biến của source.
- **Ready:** phiên bản đã qua các điều kiện publish cần thiết, có thể tìm theo chế độ đã công bố.
- **Degraded:** khả năng suy giảm được ghi rõ, ví dụ BM25-only vì embedding chưa sẵn sàng.
- **Evidence:** đoạn/bảng/ảnh hoặc vị trí nguồn hỗ trợ một nhận định.
- **Citation:** liên kết từ nhận định về evidence cụ thể và quyền mở nguồn.
- **Authorized scope:** phạm vi do backend xác định sau kiểm tra quyền.
- **Core:** bản đầy đủ theo roadmap; **MVP** là lát cắt text-first kết thúc stage 5.

## 3. Actors và quyền nguyên tắc

1. **User:** quản lý notebook cá nhân, dùng source thuộc quyền.
2. **Knowledge admin:** quản lý kho/shared notebook theo quyền được giao.
3. **Technical admin:** quản lý cấu hình/vận hành; không mặc định được xem mọi tài liệu riêng tư.
4. **Evaluator:** truy cập corpus đã được duyệt để gán nhãn/chấm.
5. **Service account:** app/worker/RAG gọi nhau theo danh tính dịch vụ, không thay cho danh tính user.

Việc có tách knowledge/technical admin thành hai role thực thi hay không: `DEC-04` cần duyệt.

## 4. Phạm vi theo release

### 4.1. MVP đề xuất

- Auth và notebook cá nhân.
- PDF có text, TXT, MD; scan được phát hiện và thông báo nếu chưa hỗ trợ.
- Source list/rename/preview/download/delete, job progress/retry/cancel.
- Chunk, embedding thật, BM25/dense/RRF và lọc source/version.
- Chat streaming thật, history riêng, source selection, citation.
- Logging/test/isolation và giới hạn tải cơ bản.

**Không được** âm thầm ingest PDF scan không đọc được rồi gắn ready. OCR adapter có thể có sớm, nhưng chưa cam kết toàn bộ scan trong MVP.

### 4.2. Core sau MVP

Office, OCR/layout nâng cao, rerank, UI/answer VI/EN/JA hoàn thiện, notes/summary, Shared Notebook, source grants, version lifecycle, cache có invalidation, multimodal và debug/admin UI.

### 4.3. Production gates

Security review, file scanning/sandbox phù hợp, load/fault tests, monitoring/alert, backup/restore drill, TLS/secrets, deployment/rollback và vận hành có owner.

### 4.4. Ngoài scope mặc định

SSO/connector, temporal/agent/GraphRAG, training foundation model, audio/video, web search, mobile native và HA cluster nếu chưa có quyết định bổ sung.

## 5. Yêu cầu chức năng và truy vết

`Must/Should/Could` dưới đây là ưu tiên đề xuất; chưa có sign-off.

| ID | Yêu cầu | Ưu tiên / release | Roadmap | Nghiệm thu |
|---|---|---|---|---|
| REQ-01 | Xác thực, refresh/logout và kiểm tra role/ownership | Must / MVP | APP-01..03 | AT-01 |
| REQ-02 | CRUD notebook cá nhân và phân trang | Must / MVP | APP-05..07 | AT-02 |
| REQ-03 | Upload an toàn, giới hạn configurable, lưu source/version/checksum | Must / MVP | DOC-01..02 | AT-03 |
| REQ-04 | Job bền vững, progress, retry, cancel, idempotency | Must / MVP | DOC-04..05,13 | AT-04 |
| REQ-05 | PDF text/TXT/MD thành nội dung có cấu trúc/provenance | Must / MVP | DOC-06..07 | AT-05 |
| REQ-06 | Tìm BM25/dense/hybrid trong source/version hợp lệ | Must / MVP | RAG-01..05 | AT-06 |
| REQ-07 | Chat streaming, stop, history riêng và phản hồi lỗi có kiểu | Must / MVP | CHAT-01..03 | AT-07 |
| REQ-08 | Citation về ID/vị trí thật; từ chối khi không có evidence | Must / MVP | CITE-01..03 | AT-08 |
| REQ-09 | Xem/download/rename/delete source; delete không bị worker hồi sinh | Must / MVP | DOC-03 | AT-09 |
| REQ-10 | Office/OCR/table và ngôn ngữ VI/EN/JA | Must / Core | DOC-08..11, CHAT-04 | AT-10 |
| REQ-11 | Rerank và context expansion có budget | Should / Core | RAG-04,06..08 | AT-11 |
| REQ-12 | Notes, summary theo nguồn chọn và provenance | Must / Core | NOTE-01..02, SUM-01..04 | AT-12 |
| REQ-13 | Shared Notebook, grants, link/unlink, history riêng | Must / Core | SHARE-01..06 | AT-13 |
| REQ-14 | Version activation/retention, cache và quyền thay đổi | Must / Core | DOC-12, RAG-10, CITE-04 | AT-14 |
| REQ-15 | Evidence hình ảnh, caption/VLM và citation ảnh | Must / Core; có thể dời bằng quyết định | MM-01..04 | AT-15 |
| REQ-16 | Provider config có quyền, không lộ key; mock không dùng production | Must / MVP nền, Core UI | RAG-09, OPS-03 | AT-16 |
| REQ-17 | Job/debug UI, trace/metrics và audit theo quyền | Must / Core | OPS-01..03,09..10 | AT-17 |
| REQ-18 | Rate limit, quota, deadline và backpressure | Must / Production; nền từ MVP | OPS-04..05 | AT-18 |
| REQ-19 | CI/CD, secrets/TLS, monitoring, backup/restore | Must / Production | OPS-06..09 | AT-19 |
| REQ-20 | Evaluation reproducible và release gates | Must / xuyên suốt | QA-01..02 | AT-20 |

Các khoảng ID trong cột roadmap là tham chiếu nhóm, không phải tên API.

## 6. Use case ưu tiên

### UC-01 — Hỏi một chi tiết trong tài liệu cá nhân

- **Tiền điều kiện:** user đăng nhập; source được phép đọc; version đã searchable.
- **Luồng:** mở notebook → chọn source → hỏi → hệ thống tìm evidence → stream → mở citation.
- **Ngoại lệ:** thiếu evidence thì nói rõ không tìm thấy; source chưa ready thì báo trạng thái.
- **Dữ liệu lưu:** question, response status, citations, model/prompt/version, trace; theo retention được duyệt.
- **Liên quan:** REQ-01..08.

### UC-02 — Upload lại hoặc xóa khi đang xử lý

- **Luồng:** source có ID ổn định; bản mới có version khác; retry không nhân đôi active version.
- **Ngoại lệ:** crash/cancel/delete không publish nội dung đã bị hủy/xóa.
- **Liên quan:** REQ-03..05,09,14.

### UC-03 — Hỏi tiếp “còn phần thứ hai?”

- **Luồng:** dùng history riêng để hiểu tham chiếu; truy xuất lại trong quyền hiện tại.
- **Giới hạn:** history không biến thành bằng chứng hợp lệ nếu nguồn đã bị thu hồi.
- **Liên quan:** REQ-07..08,14.

### UC-04 — Hai người chung notebook nhưng khác quyền

- **Luồng:** A chỉ có S1; B chỉ có S2. Search/summary/citation/ảnh/cache đều tôn trọng phạm vi riêng.
- **Ngoại lệ:** không tiết lộ tên, số lượng, excerpt hoặc URL nguồn không được cấp.
- **Liên quan:** REQ-12..15; test nguồn quyền âm tính.

### UC-05 — Tóm tắt một tập nguồn

- **Luồng:** người dùng chọn nguồn hợp lệ; tạo job; stuffing/map-reduce; lưu note AI có provenance.
- **Ngoại lệ:** không gọi top-k rồi tuyên bố tóm tắt toàn bộ; nguồn/quyền đổi cần stale/revalidation policy.
- **Liên quan:** REQ-12,14.

### UC-06 — Model hoặc search đang bận

- **Luồng:** deadline/admission control; thông báo busy/timeout; history lưu đúng status.
- **Ngoại lệ:** không trình bày fallback dịch vụ như câu trả lời có evidence thành công.
- **Liên quan:** REQ-07,16,18.

## 7. Yêu cầu phi chức năng

| ID | Quy tắc đề xuất | Giá trị mục tiêu |
|---|---|---|
| NFR-01 | Quyền được enforce trước retrieval/context/generation | Test bắt buộc; chi tiết `03` |
| NFR-02 | Latency đo riêng queue, retrieval, TTFT và completion | `TBD`, xem `05` |
| NFR-03 | Workload/upload và giới hạn tài nguyên rõ | `TBD`, xem `06` |
| NFR-04 | Không mất business job do API restart; retry không tạo kết quả trùng | Hành vi bắt buộc; test sau triển khai |
| NFR-05 | Log/trace đủ chẩn đoán nhưng không lưu secret/raw data tùy tiện | Chính sách `03`, retention `TBD` |
| NFR-06 | Raw artifact và version đủ tái lập evidence/index | Contract `02`, retention `TBD` |
| NFR-07 | Backup/restore có RPO/RTO được duyệt | `TBD` trước stage 10 |
| NFR-08 | Cấu hình/model/version/license được truy vết | Bắt buộc trước release tương ứng |
| NFR-09 | VI/EN/JA đo riêng; UI đúng ngôn ngữ | Phạm vi MVP vs Core cần duyệt |
| NFR-10 | Dữ liệu không ra provider ngoài khi chưa có phê duyệt | Guardrail mặc định được đề xuất |

## 8. Thông tin cần người dùng xác nhận

Scope text-first, chính sách tài khoản, các role, ngôn ngữ MVP, source sharing, dữ liệu nhạy cảm, model mode, workload, retention, SLA và người nghiệm thu. Toàn bộ câu hỏi/owner/deadline quản lý ở `07`; không gán giá trị ngầm trong code về sau.
