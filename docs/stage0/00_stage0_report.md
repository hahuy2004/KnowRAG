# Báo cáo chi tiết giai đoạn 0

**Ngày:** 28/11/2026 · **Phiên bản:** 0.2 · **Trạng thái:** `DRAFT`  
**Đối tượng:** chủ sản phẩm, người sở hữu dữ liệu, nhóm kỹ thuật và QA.

## 1. Tóm tắt điều hành

Sản phẩm mới được định hướng là trợ lý khai thác tài liệu theo notebook: người dùng đưa nguồn vào, hỏi đáp, kiểm tra citation và tổng hợp tri thức. Tên thương mại chưa được xác định. Độ khó chủ yếu nằm ở dữ liệu đầu vào, phân quyền, evidence và vận hành, không chỉ ở tích hợp LLM.

Giai đoạn 0 cần trả lời sáu câu hỏi:

1. Hệ thống phục vụ ai, giải quyết việc gì?
2. Bản đầu làm đến đâu và chủ động chưa làm gì?
3. Dữ liệu nào được xử lý, ai được xem, model được gọi ở đâu?
4. Dùng tập tài liệu/câu hỏi nào để kiểm chứng?
5. Có phần cứng, workload và ngân sách nào?
6. Ai duyệt kết quả và dựa trên tiêu chí gì?

**Kết luận hiện tại:** đã có cơ sở để đề xuất đặc tả, nhưng **chưa đủ dữ liệu và phê duyệt để kết luận stage 0 hoàn tất hoặc cam kết lịch/capacity**.

## 2. Phạm vi công việc đã thực sự thực hiện

| Công việc | Trạng thái | Giới hạn |
|---|---|---|
| Xác định bài toán và phạm vi ban đầu | `PROPOSED` trong bộ hồ sơ | Chưa có kết quả phỏng vấn người dùng hoặc sign-off |
| Lập roadmap toàn hệ thống | `OBSERVED` có file trong workspace | Là kế hoạch đề xuất, không phải tiến độ implementation |
| Soạn bộ tài liệu stage 0 | `OBSERVED` trong lần bàn giao này | Chưa có người nghiệp vụ/bảo mật phê duyệt |
| Lập danh sách quyết định và rủi ro | `OBSERVED` có sổ theo dõi | Owner và phương án cuối cùng cần xác nhận |
| Corpus tài liệu nghiệp vụ | `TBD` | Chưa được chủ dữ liệu cung cấp/duyệt |
| Golden dataset có nhãn thật | `TBD` | Mới có protocol và biểu mẫu |
| Khảo sát hạ tầng đích | `TBD` | Không suy từ máy Windows đang mở workspace |
| Benchmark hoặc load test | Chưa thực hiện | Không có số đo mới |
| Code sản phẩm | Chưa triển khai | Không có app/API/worker/model service trong bàn giao stage 0 |

Đây là trạng thái chuẩn bị cho một sản phẩm phát triển từ đầu. Việc soạn đặc tả không đồng nghĩa các chức năng hoặc hạ tầng đã được triển khai.

## 3. Cơ sở yêu cầu và khả năng truy vết

### 3.1. Cơ sở lập đặc tả

- Định hướng sản phẩm: trợ lý tài liệu AI có notebook, quản lý nguồn, hỏi đáp và citation.
- Các đặc tả chức năng và phi chức năng là đề xuất để chủ sản phẩm review.
- Use case, corpus, policy dữ liệu, workload và phần cứng cần được xác nhận bằng khảo sát và phê duyệt.
- Chưa có dữ liệu thực nghiệm hoặc số liệu vận hành của sản phẩm để dùng làm baseline.
- Mọi yêu cầu bổ sung cần ghi người đề xuất, lý do, mức ưu tiên, tiêu chí nghiệm thu và người duyệt.

### 3.2. Lộ trình

Yêu cầu được quản lý trong `01_requirements.md`; thứ tự thực hiện và bàn giao được ghi trong `08_execution_and_handoff.md`. Thay đổi phạm vi cần cập nhật yêu cầu và sổ quyết định tương ứng.

### 3.3. Phân biệt ba loại thông tin

- **Yêu cầu đã xác nhận:** có người có thẩm quyền duyệt và tiêu chí nghiệm thu.
- **Giả định/đề xuất:** dùng để định hướng thiết kế, chưa được coi là quyết định cuối cùng.
- **Đã kiểm chứng gì:** chỉ những hoạt động có artifact và bằng chứng.

Ví dụ: một mức concurrency dùng để lập kế hoạch không phải capacity đã đo. Chỉ chốt khả năng phục vụ sau khi có workload, phần cứng và kết quả kiểm thử phù hợp.

## 4. Phân tích bài toán và giá trị

### 4.1. Bài toán

Tài liệu phân tán, định dạng đa dạng, nhân viên mất thời gian tra cứu và khó xác định nguồn chính xác. LLM tổng quát không tự có dữ liệu nội bộ và có thể tạo câu trả lời có vẻ hợp lý nhưng không được tài liệu hỗ trợ.

### 4.2. Giá trị dự kiến

- Giảm thao tác đọc/tìm thủ công trong tập nguồn đã chọn.
- Trả lời có evidence để người dùng tự kiểm chứng.
- Dùng chung kho tri thức mà không nhân bản mọi tài liệu cho từng tài khoản.
- Tách lịch sử cá nhân khỏi dữ liệu chia sẻ.
- Kiểm soát vị trí xử lý, chi phí và quyền truy cập.

Đây là giả thuyết giá trị cần đo sau pilot. **Chưa có dữ liệu để hứa tiết kiệm bao nhiêu phần trăm thời gian.**

### 4.3. Người dùng dự kiến

| Nhóm | Nhu cầu | Cần xác nhận |
|---|---|---|
| Người dùng nghiệp vụ | Hỏi, kiểm tra nguồn, lưu ghi chú | Phòng ban, ngôn ngữ, câu hỏi quan trọng |
| Người quản trị tri thức | Quản lý nguồn và quyền chia sẻ | Có tách khỏi admin kỹ thuật không? |
| Admin kỹ thuật | Cấu hình provider, giám sát, xử lý sự cố | Có quyền xem nội dung riêng tư không? |
| Người đánh giá/QA | Xác nhận đáp án và evidence | Ai có năng lực/chấp thuận dữ liệu để chấm? |

## 5. Kết luận thiết kế sơ bộ

### 5.1. Nguyên tắc kiến trúc đề xuất

- App và RAG có ranh giới trách nhiệm rõ.
- Ingestion chạy nền; chat giữ đường realtime.
- Hybrid BM25/dense và citation giữ provenance.
- Tóm tắt toàn nguồn là luồng riêng, không giả thành top-k retrieval.
- Đánh giá parser, retrieval, generation và vận hành theo từng lớp.

### 5.2. Các rủi ro thiết kế phải kiểm soát từ đầu

| Rủi ro thiết kế | Ảnh hưởng | Hướng đề xuất |
|---|---|---|
| Chỉ giới hạn notebook nhưng thiếu quyền theo source | Lộ nội dung trong cùng kho/notebook | Authorized scope và filter source/version ở mọi đường |
| Tin ID do client khai báo mà chưa kiểm tra quyền | Truy cập dữ liệu ngoài phạm vi được cấp | Backend resolve quyền; service identity và scope contract |
| Cache không theo dõi thay đổi quyền/dữ liệu | Trả dữ liệu sau thu hồi quyền/xóa | Gắn ACL/corpus revision và tái xác thực |
| Che lỗi embedding bằng vector không có ngữ nghĩa | Search suy giảm nhưng không được nhận biết | Trạng thái embedding pending/failed; BM25-only có kiểm soát |
| Coi semantic similarity là xác nhận citation đúng | Nguồn gần nghĩa chưa chắc hỗ trợ claim | Evidence ID, vị trí gốc, validation theo mức rủi ro |
| Parser làm mất cấu trúc gốc của từng định dạng | Mất ngữ nghĩa Office/MD, tăng chi phí | Parser theo định dạng, canonical model chung |
| Streaming chỉ ở UI, không xuyên suốt pipeline | Không giảm thời gian chờ token đầu | Streaming xuyên suốt, cancellation |
| Retry/job/version không có invariant rõ | Trùng job, chunk cũ tồn tại, xóa bị hồi sinh | Idempotency, version activation, tombstone và recovery |

Chi tiết ở `02` và `03`. Đây là đề xuất, chưa phải ADR được duyệt.

## 6. Kế hoạch chứng minh chất lượng và quy mô

- Xây Golden Dataset đại diện cho người dùng, ngôn ngữ và định dạng của sản phẩm.
- Đo riêng parser, retrieval, generation, citation và end-to-end.
- Ghi manifest cho từng run: dataset, model, prompt, cấu hình, phần cứng, concurrency và lỗi.
- Kiểm tra quyền trên các đường search, summary, file, ảnh, cache và history.
- Đo capacity trên workload được duyệt, gồm cả chat và ingestion chạy cùng lúc.
- Đánh giá riêng từng cấu hình self-host/API; không suy rộng chất lượng giữa các cấu hình.
- Chưa có benchmark thực thi; mọi target và capacity vẫn cần xác nhận.

**Hành động stage 0:** thống nhất protocol, dữ liệu khởi đầu và cách chốt target. Kiểm chứng thực nghiệm diễn ra ở các stage triển khai sau; không dùng giả định thiết kế làm cam kết nghiệm thu.

## 7. Các khoảng trống quyết định

### Mức chặn trước stage 1

- Người có thẩm quyền duyệt, scope release đầu và nhóm user.
- Dữ liệu nào được dùng trong dev/test; có được ra ngoài không?
- Chính sách tài khoản và nguyên tắc admin/quyền nội dung.
- Môi trường phát triển, repository, nguồn model tạm và người phụ trách.
- Corpus khởi đầu hợp lệ và người sẽ gán nhãn.
- Cách đo/nghiệm thu và các giá trị tối thiểu cần quyết định trước khi triển khai.

### Mức có thể dời có điều kiện

- Model production cuối cùng, cấu hình GPU production chi tiết.
- Ngưỡng p95/throughput production sau pilot.
- SSO, connector, agent, visual retrieval, drift.
- SLA/RPO/RTO cuối cùng nếu chưa có production release, nhưng phải có mốc chốt trước deploy.

Việc dời phải có owner và mốc trong decision register; không để `TBD` vô thời hạn.

## 8. Ranh giới stage 0 và code

| Stage 0 làm | Stage 0 không mặc định làm |
|---|---|
| PRD, use case, policy, sơ đồ, mô hình dữ liệu khái niệm | Backend route, UI chạy thật, ORM models |
| Schema biểu mẫu và ví dụ minh họa | Database migration và search mapping thực thi |
| Golden-set protocol và kế hoạch benchmark | Tuyên bố benchmark đã chạy |
| Kế hoạch khảo sát GPU/model | Tải model, cài CUDA, thuê GPU |
| Checklist và backlog có tiêu chí hoàn tất | Dựng Compose/CI/deploy |

Thử nghiệm nhỏ chỉ được bổ sung khi có giả thuyết, dữ liệu đã duyệt, ngân sách, thời hạn và đầu ra riêng. Không dùng “spike” để lách bước phê duyệt dữ liệu.

## 9. Công cụ và kiến thức cho giai đoạn này

- **Công cụ chính:** Markdown, bảng tính/CSV, sơ đồ Mermaid/draw.io, wireframe nếu cần, công cụ checksum cục bộ.
- **Công cụ không bắt buộc cài ở stage 0:** Elasticsearch, Docker GPU, vector DB, model server, framework RAG.
- **Kiến thức:** phân tích yêu cầu; RAG/grounding/citation; authentication/authorization; privacy; thiết kế đánh giá; capacity/cost basics.
- **Con người:** chủ sản phẩm, chủ dữ liệu, kỹ thuật, bảo mật, QA và hạ tầng. Có thể kiêm nhiệm nhưng phải ghi ai chịu trách nhiệm.

## 10. Kết luận và đề nghị hành động

**Readiness hiện tại: `HOLD — chưa duyệt chuyển stage 1`.** Đây là trạng thái quản trị đề xuất, không phải lỗi kỹ thuật hoặc kết luận bất khả thi.

Thứ tự tiếp theo:

1. Review scope và trả lời các câu hỏi P0 ở `07`.
2. Điền ba biểu mẫu trong `templates/`.
3. Duyệt chính sách dữ liệu trước khi bổ sung corpus hoặc gọi provider.
4. Gán owner cho yêu cầu/nhãn/tiêu chí; chọn các giá trị mục tiêu khởi đầu.
5. Review checklist ở `08`, ghi quyết định go/conditional-go/no-go ở `07`.

**Bộ tài liệu đã được soạn; giai đoạn 0 ngoài thực tế vẫn cần xác nhận dữ liệu và phê duyệt để hoàn tất.**
