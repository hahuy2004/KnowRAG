# Biểu mẫu thu thập thông tin stage 0

Các CSV đi kèm **chỉ có header**, chưa chứa corpus, câu hỏi gán nhãn hay thông số máy thật. Không tính chúng là dữ liệu khảo sát đã hoàn tất.

## 1. Cách dùng

1. Điền qua bảng tính hỗ trợ UTF-8 hoặc editor CSV; import bằng UTF-8 nếu Excel tự đoán sai tiếng Việt.
2. Giữ ID ổn định; không đổi ID chỉ vì đổi filename.
3. Giá trị chưa biết để trống hoặc `unknown` theo schema; không điền số 0 để thay “chưa đo”.
4. Không đặt file nhạy cảm/secret trong thư mục docs. CSV chỉ tham chiếu kho dữ liệu được duyệt.
5. Với nội dung bắt đầu `=`, `+`, `-`, `@`, bảo đảm phần mềm bảng tính coi là text để tránh CSV formula injection.
6. Lưu một bản review/frozen có revision khi đã duyệt; biểu mẫu hiện tại chưa phải bản frozen.

## 2. Document inventory

[document_inventory.csv](document_inventory.csv)

- Mỗi dòng là một file/version dùng trong dataset.
- `relative_path` tính từ dataset root đã được duyệt, không tính từ thư mục templates.
- `bytes`, `page_count`, `sha256` chỉ điền sau khi đo trên đúng version.
- `usage_permission`: `pending`, `approved`, `rejected`; chỉ điền approved khi có người/bằng chứng.
- `external_provider_allowed`: `true`, `false`, `unknown`; unknown không cho phép egress.
- `source_family_id` gom các bản gần nhau để tránh leakage giữa split.
- Người duyệt quyền ghi trong `permission_approved_by`, ngày ISO trong `permission_approved_at`; notes ghi reference phê duyệt, không secret.

## 3. Evaluation questions

[evaluation_questions.csv](evaluation_questions.csv)

- Một dòng là một câu hỏi trong một actor/scope cụ thể.
- `expected_outcome`: `answer`, `abstain`, `deny`, `clarify`.
- `selected_source_ids_json`: `null` nghĩa không chọn thủ công, dùng toàn bộ tập **đã được cấp quyền**; `[]` nghĩa chọn rỗng, không tìm nguồn nào; `["S1"]` nghĩa chọn cụ thể.
- `evidence_json`: JSON array chứa source/version/locator/quote; cần reviewer kiểm tra trên file gốc.
- `forbidden_source_ids_json`: metadata chấm quyền, không đưa vào prompt sản phẩm.
- JSON string trong CSV phải escape dấu `"` bằng `""` và bọc ô trong dấu `"`.
- `review_status`: `draft`, `reviewed`, `disputed`, `excluded`; reviewer và lý do cần ghi thật.
- Trường hợp deny không nên buộc response tiết lộ source trái quyền có tồn tại.

## 4. Infrastructure inventory

[infrastructure_inventory.csv](infrastructure_inventory.csv)

- Mỗi dòng là một tài nguyên/máy/môi trường được phép khảo sát.
- Đơn vị RAM/VRAM/disk thống nhất **GiB**; không ghi số không rõ GB/GiB.
- Nhiều loại GPU có thể dùng nhiều dòng với cùng resource ID và notes.
- `access_status`: `not_requested`, `requested`, `granted`, `denied`, `unknown`.
- `survey_status`: `not_surveyed`, `reported`, `verified`; reported là người khác cung cấp, verified cần bằng chứng đo.
- Không đặt IP nội bộ chi tiết nếu policy docs không cho phép; có thể dùng inventory reference.
- `surveyed_at` dùng thời gian ISO; ngày chưa khảo sát để trống.

## 5. Kiểm tra trước review

- ID không trùng ngoài ý định; source/version trong evidence tồn tại trong manifest.
- Evidence không dùng filename thay version ID.
- Quyền sử dụng và data class không bị bỏ qua.
- Không trộn example/synthetic với nhãn thật mà không đánh dấu.
- Không có API key, mật khẩu, dữ liệu Restricted hoặc nội dung trái quyền.
