# Stage 0 — Yêu cầu, phạm vi và dữ liệu nghiệm thu

**Dự án:** Nền tảng trợ lý tài liệu AI — sản phẩm mới, chưa chốt tên thương mại  
**Ngày lập:** 28/11/2026  
**Phiên bản bộ tài liệu:** 0.2 — bản nháp để review  
**Trạng thái giai đoạn:** `DRAFT — CHƯA NGHIỆM THU`

**Cập nhật 29/11/2026:** người dùng đã yêu cầu và đã có code foundation ở [stage 1](../stage1/README.md). Những mô tả “chưa build code” bên dưới nói về phạm vi/bàn giao stage 0, không phủ nhận code stage 1 hiện có. Các phê duyệt dữ liệu/nghiệp vụ vẫn cần hoàn thiện.

## 1. Giai đoạn 0 có build code chưa?

**Chưa build code sản phẩm.** Giai đoạn 0 xác định bài toán, phạm vi, quyền dữ liệu, kiến trúc định hướng, nguồn thử và điều kiện nghiệm thu trước khi dựng ứng dụng.

Trong lần bàn giao này:

- Đã soạn báo cáo và các đặc tả bên dưới.
- Đã xác định các nhóm yêu cầu, giả định và quyết định cần xác nhận trước khi triển khai.
- Đã tạo biểu mẫu thu thập tài liệu, câu hỏi đánh giá và phần cứng.
- **Chưa tạo backend/frontend, database, container, model endpoint hoặc ingestion pipeline.**
- **Chưa thu thập corpus nghiệp vụ, chạy benchmark, khảo sát server hoặc được phê duyệt yêu cầu.**

Có thể thực hiện một thử nghiệm kỹ thuật nhỏ ở stage 0 nếu được thống nhất riêng. Mã thử nghiệm phải tách khỏi sản phẩm và không tự được coi là code production. Dựng repository ứng dụng, Compose và CI thuộc **stage 1**.

## 2. Danh sách tài liệu

| File | Nội dung | Ai cần đọc |
|---|---|---|
| [00_stage0_report.md](00_stage0_report.md) | Báo cáo phân tích, kết quả đã làm, khoảng trống và kết luận readiness | Chủ sản phẩm, kỹ thuật |
| [01_requirements.md](01_requirements.md) | Mục tiêu, người dùng, use case, phạm vi MVP/core, yêu cầu và truy vết | Nghiệp vụ, frontend, backend, QA |
| [02_architecture.md](02_architecture.md) | Kiến trúc định hướng, ranh giới service, định danh và luồng dữ liệu | Kiến trúc, backend, RAG, DevOps |
| [03_security_and_data_policy.md](03_security_and_data_policy.md) | Phân quyền, mô hình đe dọa, xử lý dữ liệu và chính sách cần duyệt | Chủ dữ liệu, bảo mật, backend |
| [04_dataset_and_evaluation.md](04_dataset_and_evaluation.md) | Thu thập corpus, gán nhãn evidence, protocol benchmark và kiểm soát leakage | Nghiệp vụ, RAG, QA |
| [05_acceptance_criteria.md](05_acceptance_criteria.md) | Tiêu chí stage 0, kịch bản nghiệm thu sản phẩm và SLO cần chốt | Chủ sản phẩm, QA, kỹ thuật |
| [06_infrastructure_and_cost.md](06_infrastructure_and_cost.md) | Phiếu khảo sát hạ tầng, sizing, workload, chi phí và giới hạn khảo sát | DevOps, hạ tầng, chủ sản phẩm |
| [07_decisions_risks_questions.md](07_decisions_risks_questions.md) | Decision register, risk register, câu hỏi cần trả lời | Người có quyền phê duyệt |
| [08_execution_and_handoff.md](08_execution_and_handoff.md) | Work packages, thứ tự thực hiện, vai trò, công cụ, checklist và bàn giao stage 1 | Toàn nhóm |
| [templates/README.md](templates/README.md) | Cách điền các biểu mẫu CSV | Người thu thập thông tin |

## 3. Quy ước trạng thái

- `OBSERVED`: thực sự quan sát trong workspace hoặc đã thực hiện ở lần soạn tài liệu.
- `REPORTED`: thông tin do người phụ trách cung cấp, chưa kiểm chứng bằng khảo sát hoặc đo thực tế.
- `PROPOSED`: đề xuất của bộ tài liệu, chưa được chủ dự án phê duyệt.
- `TBD`: chưa có thông tin hoặc chưa ra quyết định.
- `APPROVED`: chỉ dùng khi có người duyệt, ngày và bằng chứng phê duyệt.
- `DEFERRED`: được người có thẩm quyền đồng ý dời, kèm mốc và điều kiện quay lại.

Các từ **phải/không được** trong đặc tả là yêu cầu được đề xuất cho hệ thống tương lai, **không chứng minh chức năng hiện đã tồn tại**. Không có quyết định nào được tự đánh dấu `APPROVED` trong bản 0.2.

## 4. Đọc theo thứ tự nào?

1. Đọc báo cáo `00`, rồi yêu cầu `01`.
2. Review quyền/dữ liệu `03` trước khi cấp corpus hoặc dùng API bên ngoài.
3. Chốt bộ dữ liệu `04`, điều kiện nghiệm thu `05`, workload/hạ tầng `06`.
4. Trả lời các quyết định trong `07`.
5. Dùng kế hoạch `08` để hoàn thành stage 0 và duyệt chuyển stage 1.

**Nguồn sự thật khi cập nhật:** yêu cầu ở `01`; kiến trúc ở `02`; chính sách quyền ở `03`; protocol ở `04`; tiêu chí ở `05`; workload ở `06`; quyết định/phê duyệt ở `07`; trạng thái công việc ở `08`. Báo cáo `00` là ảnh chụp trạng thái tại thời điểm lập.

## 5. Điều kiện chuyển giai đoạn

Không coi việc có đủ file Markdown là đã hoàn thành stage 0. Cần scope được duyệt, chính sách dữ liệu/quyền được duyệt, corpus khởi đầu hợp lệ, kế hoạch nghiệm thu có người chịu trách nhiệm và môi trường stage 1 khả dụng. Chi tiết tại `05` và `08`.

Kế hoạch thực hiện: [08_execution_and_handoff.md](08_execution_and_handoff.md).
