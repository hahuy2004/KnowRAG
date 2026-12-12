# API và bảo mật — Stage 4

## Công dụng

Tìm evidence trong notebook của người đang đăng nhập. Giữ cookie/session/Origin/CSRF stage 2,
không có API key/bearer token trong FE, không có quyền đọc notebook người khác cho admin.

Base: `/api/v1/notebooks/{notebook_id}/search`.

| Method/path | Công dụng | Phần chưa triển khai / lưu ý |
|---|---|---|
| `GET /sources` | Danh sách nguồn và trạng thái index trong space hiện tại | Trả tối đa 1000 rows; hạn mức notebook mặc định 200 nguồn, chỉ version 1 |
| `POST /sources/{source_id}/reindex` | Tạo/reset job, trả 202 | Chỉ ingestion-ready; queued/indexing trả 409; không sửa nội dung tài liệu |
| `POST ` | Chạy retrieval, trả evidence | Có CSRF/Origin dù là tìm kiếm; chưa tạo câu trả lời |

Ví dụ body:

```json
{
  "query": "Chính sách hoàn tiền là gì?",
  "source_ids": null,
  "mode": "hybrid",
  "top_k": 5,
  "expand": true
}
```

- `query`: 1–1000 ký tự, không chỉ whitespace.
- `mode`: `bm25`, `dense`, `hybrid`.
- `top_k`: 1–20; candidate pool từ cấu hình server, client không gửi DSL ES.
- `source_ids: null` hoặc không gửi: tất cả nguồn trong notebook.
- `source_ids: []`: **không nguồn nào**, kết quả rỗng, không gọi model/ES.
- Có ID không được phép: 404 cả request, không chuyển thành tìm mọi nguồn.

Response gồm `requested_mode`, `used_mode`, `space_id`, số nguồn selected/indexed,
`degraded`, `warnings`, `elapsed_ms` và `results`.

Mỗi evidence có unit/source/version/chunk IDs, tên nguồn/filename lấy từ DB, exact text/span ký tự,
page/bbox/section nếu có, score RRF, lexical/dense rank và `context`.
Rank không phải xác suất đúng; page null cho văn bản không có trang, không tự bịa page.
Offsets là vị trí trong **text của parent chunk**, không phải byte offset trong file PDF/TXT gốc.
Đơn vị offset là Unicode code point của Python, không phải UTF-16 code unit của JavaScript.

## Quyền và fencing

1. Xác thực user/session; POST kiểm tra trusted Origin và token CSRF gắn phiên.
2. Kiểm notebook owner từ DB, kể cả khi truy vấn có scope rỗng.
3. Chỉ lấy build đã published của nguồn còn hoạt động, đúng owner/notebook/space.
4. Cả BM25 và kNN filter owner + notebook + space + danh sách build đã được DB cho phép;
   mỗi build gắn đúng source/version trong DB, không dùng ID filter do client tự khai.
5. Sau ES/model I/O, đọc lại source/chunk/job để đối chiếu owner/notebook/version/build,
   exact span/text và unit identity. Kiểm lại user/session còn hiệu lực.
6. Context chỉ lấy chunk ordinal kề trong cùng version và parent element, qua evidence đã xác minh.

Xóa source/notebook chặn search ngay ở DB; physical cleanup ES chạy nền có grace.
Index có dữ liệu cũ không khiến nguồn đã xóa được phép đọc. Không log query, text, vector,
credentials hoặc exception SQL/raw HTTP body.

## Lỗi và degraded mode

| Tình huống | Kết quả |
|---|---|
| Cờ retrieval tắt, thiếu digest | 503 cấu hình, không tạo vector giả |
| Sai revision/space/dimension hoặc vector lỗi | Fail closed; không âm thầm đổi model |
| Model không có/không liên lạc được, fallback bật | BM25-only + cảnh báo, nguồn index lexical-only có status `degraded` |
| Model lỗi, fallback tắt | 503; worker retry hữu hạn nếu lỗi tạm |
| ES không sẵn sàng/index thiếu/partial failure | Lỗi, không giả kết quả thành công |
| Search quá deadline | 504 |
| Hết slot search | 429, không xếp hàng không giới hạn |
| User bị khóa/phiên revoke trong khi search | Không trả evidence sau kiểm tra lại; 401 |

Dense mode chỉ tìm trong các build đủ embedding; nếu còn nguồn lexical-only thì đánh dấu
phạm vi suy giảm. Khi không có vector query/phạm vi dense khả dụng và cho phép fallback,
hệ thống chuyển hẳn sang BM25, không ghép vector cũ hoặc giả vào kết quả.

## Phần chưa triển khai / lưu ý

Local loopback không thay thế TLS/auth mạng production. Admission theo process,
chưa có cluster-wide rate limit. Browser dừng chờ không thu hồi được request inference
đã gửi tới runtime; thread inference giữ semaphore riêng cho đến khi I/O kết thúc.
Không bảo đảm hủy native inference ngay lập tức hoặc xóa RAM model theo user.
