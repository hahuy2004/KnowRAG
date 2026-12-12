# Rà soát độ ổn định — Stage 4

## Công dụng

Ghi lại lỗi đã thực sự phát hiện trong kiểm thử và các invariant được kiểm tra,
không đồng nhất “code xong” với “đã ổn định production”.

## Lỗi đã tái hiện và sửa

### Mất warning khi fallback sang BM25

- **Tái hiện:** API test dùng model thật/index thật, sau đó khởi động một API phụ với
  endpoint embedding local không có server. Search trả `used_mode=bm25`, `degraded=true`,
  có evidence thật nhưng thiếu `query_embedding_unavailable`.
- **Nguyên nhân:** Pydantic sao chép list khi tạo `SearchRead`; code tiếp tục append vào list
  ban đầu thay vì list thuộc response. Cảnh báo sau lúc tạo response không tới client.
- **Sửa:** chuyển biến warnings sang `result.warnings` ngay sau khi tạo response.
- **Khóa lỗi:** unit tests buộc có warning khi query embedding lỗi và khi source lexical-only;
  full-infrastructure harness kiểm cùng warning qua lỗi kết nối thật.
- **Ảnh hưởng:** lỗi tính minh bạch trạng thái, không phải trả vector giả hoặc bỏ qua quyền.

## Các invariant đã kiểm tra

| Invariant | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| Empty scope không mở rộng thành all | Không tìm ngoài lựa chọn của người dùng | ID không được phép trả 404, không lọc âm thầm để che lỗi chọn nguồn |
| DB revalidation sau ES/model I/O | Loại nguồn đã xóa, build cũ, text/span hoặc scope không khớp | Không thu hồi bytes đã tới browser trước một lần xóa sau đó |
| User/session còn hiệu lực trước response | Chặn owner bị disable trong khi search | Không thay kiểm soát hạ tầng/network production |
| Publication lock user SHARE → source → job | Không publish sau disable/delete và tránh xung đột FK do khóa user quá mạnh | Races chạy trên PostgreSQL riêng; không suy từ SQLite |
| Recovery xoay build | Late worker không ghi đè build phục hồi | Byte cũ vẫn cần cleanup nền |
| Cursor đã tới cuối vẫn publish được | Không requeue vô hạn sau crash sát publication | Không embed lại chỉ để đổi trạng thái |
| Cleanup giữ marker/revisit | Xóa late write và không xóa build mới | Chưa retention/purge marker dài hạn |
| Sai digest/vector fail closed | Không tìm semantic trên vector sai space | Không bảo vệ khỏi local runtime/OS đã bị chiếm quyền |
| Thread slots giữ đến I/O kết thúc | Không giải phóng inference capacity chỉ vì browser/deadline thôi chờ | Không hủy native inference ngay lập tức |

Hai vấn đề khác của vòng kiểm tra đầu là **test/harness**, không được ghi thành lỗi nghiệp vụ:
test giả định index prefix mặc định dù harness dùng prefix riêng; và E2E đọc textContent của
checkbox thay vì label chứa trạng thái. E2E cũng được sửa để chờ API reindex/delete hoàn tất,
đối chiếu build mới sau reindex và không refresh danh sách giữa một DELETE còn đang chạy.
Đã sửa assertion/locator/synchronization và chạy lại.

## Phần chưa triển khai / lưu ý

Kết quả chính xác của từng bộ test nằm ở [test report](03_test_report.md).
Chưa soak/load test, chaos testing nhiều node, production deployment, remote CI hoặc review
dữ liệu nhạy cảm/license toàn stack. Không tuyên bố hybrid luôn tốt hơn dense từ corpus nhỏ.
