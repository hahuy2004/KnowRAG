# Tiêu chí nghiệm thu và mục tiêu chất lượng

**Trạng thái:** `PROPOSED` · **Chưa có kết quả test thực thi.**

## 1. Tách ba lần nghiệm thu

1. **Stage 0:** duyệt yêu cầu/dữ liệu/quyền/kế hoạch để bắt đầu dựng nền.
2. **MVP/Core:** kiểm tra chức năng và chất lượng ứng dụng tại release tương ứng.
3. **Production:** thêm capacity, bảo mật, phục hồi và vận hành.

Có tài liệu stage 0 không chứng minh AT-01..20 đã pass. Không dùng checklist tài liệu thay test sản phẩm.

## 2. Exit gate stage 0

| Gate | Điều kiện | Bằng chứng cần | Trạng thái hiện tại |
|---|---|---|---|
| G0-01 | Scope MVP và ngoài scope rõ, có người duyệt | `01` + DEC-01 sign-off | Draft, chưa duyệt |
| G0-02 | Chính sách dữ liệu/provider/role được duyệt | `03` + DEC-02/03/04/09 | Chưa xác nhận |
| G0-03 | Chủ sản phẩm, chủ dữ liệu, QA, kỹ thuật có owner | Vai trò trong `08` được điền người thật | Chưa xác nhận |
| G0-04 | Corpus khởi đầu hợp lệ và nhãn mẫu có người review | Inventory/checksum/questions thật | Chưa có |
| G0-05 | Protocol đánh giá và cách chốt ngưỡng thống nhất | `04`, DEC-11/15 | Draft |
| G0-06 | Môi trường stage 1 và nguồn model thử khả dụng | `06`, DEC-10/12 | Chưa khảo sát |
| G0-07 | Các rủi ro/blocker có phương án và owner | `07` và work packages | Đã nhận diện, owner TBD |
| G0-08 | Kết luận go/conditional-go/no-go được ghi | DEC-14, người duyệt, ngày, ngoại lệ | Chưa có |

**Go:** các gate bắt buộc đạt. **Conditional-go:** chỉ dời hạng mục không chặn việc được phép làm, có owner/mốc; không được bỏ qua quyền sử dụng dữ liệu. **No-go/hold:** thiếu điều kiện bắt buộc.

Có thể duyệt làm nền stage 1 với dữ liệu synthetic/public đã được duyệt, trong khi corpus nội bộ tiếp tục chuẩn bị; phải ghi rõ không được dùng dữ liệu nội bộ chưa được cấp phép.

## 3. Kịch bản nghiệm thu sản phẩm

| ID | Kịch bản / hành vi cần chứng minh | Stage chốt |
|---|---|---|
| AT-01 | Login/refresh/logout/role đúng; đổi user ID không được mở phiên người khác | 2 |
| AT-02 | CRUD notebook của mình; không list/read/sửa/xóa notebook người khác | 2–3 |
| AT-03 | Upload đúng được tiếp nhận; sai loại/oversize/quota bị chặn không tạo job mồ côi | 3 |
| AT-04 | Dispatch trùng, crash/restart, cancel/retry không tạo hai active kết quả hoặc mất job logic | 3–7 |
| AT-05 | Parsed content/provenance của PDF text/TXT/MD khớp fixture; scan thiếu support không ready giả | 3 |
| AT-06 | Dense/BM25/fusion/expansion cùng scope; chọn một source không search source khác | 4 |
| AT-07 | Nội dung về trong lúc sinh; stop/disconnect hủy upstream và lưu đúng trạng thái | 5 |
| AT-08 | Citation ID/version/locator hợp lệ; không có đáp án thì abstain; không ép gắn nguồn gần nghĩa | 5–9 |
| AT-09 | Preview/download có quyền; rename không đổi identity; delete khi processing không hồi sinh | 3–7 |
| AT-10 | Office/OCR và VI/EN/JA đạt tiêu chí theo phân tầng đã duyệt | 6 |
| AT-11 | Rerank/expansion có fallback và budget; có số đo so sánh, không mặc định luôn tốt hơn | 6–9 |
| AT-12 | Notes CRUD; summary chỉ đọc nguồn chọn, giữ provenance, hỗ trợ cancel/retry | 6–7 |
| AT-13 | Shared grants khác nhau được giữ ở search/summary/file/image/history | 7 |
| AT-14 | Revoke/update/delete làm cache/artifact đúng policy; source mới ít chunk không lộ chunk cũ | 7 |
| AT-15 | Caption/ảnh giữ source/version/bbox; VLM đọc lại ảnh; ảnh thiếu thì nêu giới hạn | 8 |
| AT-16 | Provider thay được theo quyền; key không lộ; không gửi dữ liệu ra endpoint chưa duyệt | 5–10 |
| AT-17 | Debug/jobs/traces có quyền, typed errors và redaction; purge có quyền riêng | 3–10 |
| AT-18 | Tải vượt ngưỡng tạo backpressure/429 có kiểm soát; deadline/cancel bảo vệ GPU | 4–10 |
| AT-19 | Deploy/rollback, backup/restore, readiness/TLS/secrets/alert chạy đúng runbook | 10 |
| AT-20 | Run manifest đầy đủ, split không leakage, báo số mẫu/lỗi và human review theo policy | Xuyên suốt |

Các kịch bản nên được chuyển thành test cases có fixture, bước chạy, expected result và artifact khi triển khai, không chỉ tích checkbox thủ công.

## 4. Tiêu chí không thương lượng trong phạm vi test

- Không chấp nhận mẫu test vượt quyền đã biết chưa xử lý để đạt điểm chất lượng tổng.
- Scope rỗng không được mở toàn kho; source trái quyền không đi vào context/model/log debug thông thường.
- Citation không dùng ID tự bịa hoặc map theo filename gây nhầm.
- Không index vector pseudo-random/hash như embedding ngữ nghĩa thật.
- Busy/timeout phải có status riêng; không tính là successful answer.
- Test có evidence và người review; “UI trông đúng” không đủ.

Các phát biểu này là release constraints đề xuất. Pass bộ test không phải chứng minh không còn mọi lỗ hổng.

## 5. SLO/quality targets cần chốt

| ID | Metric và cách hiểu | Target | Owner đề xuất | Muộn nhất cần chốt |
|---|---|---|---|---|
| Q-01 | Recall@K trên release corpus/scope đã freeze | TBD | RAG lead + nghiệp vụ | Trước nghiệm thu stage 4 |
| Q-02 | Correctness của answer trên answerable set | TBD | Nghiệp vụ + QA | Trước nghiệm thu stage 5 |
| Q-03 | Abstention đúng trên unanswerable set; báo false refusal riêng | TBD | Nghiệp vụ + QA | Trước stage 5 |
| Q-04 | Citation correctness: supported citation/claim pairs được chấm | TBD | QA + nghiệp vụ | Trước stage 5 |
| Q-05 | Citation coverage: claims cần evidence được hỗ trợ và gắn nguồn | TBD | QA + nghiệp vụ | Trước stage 5 |
| Q-06 | Tỷ lệ mở đúng locator/version của citation hợp lệ | TBD | Frontend + QA | Trước stage 5 |
| Q-07 | Parse completeness/error theo format/language | TBD | RAG + QA | Trước release định dạng tương ứng |
| S-01 | Upload acknowledgement p95 sau nhận request, kích thước đã định | TBD | Backend + hạ tầng | Trước test stage 3 |
| S-02 | Ingest queue wait và xử lý riêng theo trang/format | TBD | RAG + hạ tầng | Sau spike, trước ingestion release |
| S-03 | Retrieval p95, gồm query encode/search/rerank nếu bật | TBD | RAG | Trước load test |
| S-04 | TTFT p95 từ app nhận câu hỏi tới answer delta đầu, không tính heartbeat/status | TBD | Kỹ thuật + sản phẩm | Trước chat release |
| S-05 | Completion p95 dưới giới hạn input/output cụ thể | TBD | Kỹ thuật + sản phẩm | Trước production |
| S-06 | Arrival rate/concurrency và accepted/429/error rate | TBD | Hạ tầng + sản phẩm | Trước production |
| O-01 | RPO/RTO của DB/object/search và tổng hệ thống | TBD | Vận hành + sản phẩm | Trước stage 10 |
| O-02 | Retention raw/history/log/backup | TBD | Chủ dữ liệu + bảo mật | Trước dùng dữ liệu thật |
| C-01 | Giới hạn chi phí query/ingest/evaluation/tháng | TBD | Chủ ngân sách | Trước dùng provider/GPU trả phí |

Không điền một con số “đẹp” thay `TBD` khi chưa có workload/phần cứng. Stage 0 phải duyệt quy trình chốt và deadline; những target chặn thiết kế cần được quyết định trước code liên quan.

## 6. Quy tắc đo để tránh hiểu sai

- TTFT là answer delta thực, không phải HTTP headers/“đang tìm kiếm”.
- p95 phải có số mẫu và concurrency; không lấy mean thay p95.
- Thành công HTTP/SSE không đồng nghĩa answer thành công.
- Retrieval Recall@K khác context recall do LLM judge chấm.
- Faithfulness không bằng correctness; câu bám nhầm nguồn vẫn có thể sai nghiệp vụ.
- Claim cần citation phải có định nghĩa; loại trừ câu xã giao có quy tắc nhất quán.
- Đếm lỗi/timeout mẫu bị loại riêng và báo cả tỷ lệ end-to-end.
- Qrels/dataset/scope khác nhau không so điểm trực tiếp.

## 7. Biên bản nghiệm thu cần ghi

Release/build ID; requirement/test IDs; môi trường; dataset revision; kết quả pass/fail/blocked/not-run; raw artifacts; known limitations; risk acceptance; người duyệt và ngày.

**Tại bản tài liệu này:** mọi AT đều `NOT RUN`; các target định lượng là `TBD`; G0-08 chưa có sign-off.
