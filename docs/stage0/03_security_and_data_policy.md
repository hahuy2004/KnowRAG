# Chính sách dữ liệu, phân quyền và threat model sơ bộ

**Trạng thái:** `PROPOSED — CẦN CHỦ DỮ LIỆU/BẢO MẬT DUYỆT`  
**Mục tiêu:** ngăn dữ liệu vượt quyền ở cả đầu vào, retrieval, generation và đầu ra phát sinh.

## 1. Chính sách mặc định đề xuất

- Deny by default; quyền thiếu/không resolve được không trở thành quyền toàn kho.
- Tài liệu nội bộ không gửi ra model/API/evaluator ngoài trước khi có phê duyệt rõ.
- Unknown classification không được mặc định là public.
- Dữ liệu tổng hợp, chunk, embedding, caption, history và log có thể chứa thông tin nhạy cảm; không chỉ file gốc mới cần bảo vệ.
- Admin kỹ thuật không tự có quyền đọc mọi nội dung cá nhân.
- Việc user cung cấp file để phân tích không đồng nghĩa quyền tái phân phối file hoặc dùng train model.

## 2. Phân loại dữ liệu để review

| Loại | Ví dụ | Quy tắc đề xuất |
|---|---|---|
| Public | Tài liệu đã công bố, license phù hợp | Vẫn kiểm tra quyền sử dụng và provider policy |
| Internal | Quy trình nội bộ | Self-host hoặc provider được duyệt theo loại dữ liệu |
| Confidential | Hợp đồng, thiết kế nhạy cảm | Hạn chế access/log/export; chủ dữ liệu phê duyệt |
| Restricted | Dữ liệu cá nhân đặc biệt, bí mật quan trọng | Không đưa vào pilot mặc định; cần review riêng |
| Unknown | Chưa phân loại | Quarantine về mặt quy trình; chưa cấp phép ingestion/evaluation |

Tên mức phân loại phải ánh xạ với policy thực tế của tổ chức, không thay thế đánh giá pháp lý.

## 3. Ma trận quyền khái niệm

| Hành động | Chủ notebook cá nhân | Thành viên shared | Knowledge admin có thẩm quyền | Technical admin |
|---|---|---|---|---|
| CRUD notebook cá nhân | Của mình | Không tự có | Không mặc định | Không mặc định |
| List/read/search source | Nguồn thuộc quyền | Chỉ nguồn được grant | Chỉ kho/phạm vi được giao | Chỉ nếu có grant riêng |
| Upload/link nguồn chung | Theo policy | Không mặc định | Theo phạm vi quản trị | Không mặc định |
| Cấp/thu hồi source grant | Theo policy chia sẻ | Không | Theo phạm vi quản trị | Không mặc định |
| Read conversation | Của mình | Của mình | Không mặc định đọc hội thoại thành viên | Không mặc định |
| Sửa provider/limits | Không | Không | Không mặc định | Có theo quyền quản trị |
| Purge/debug raw data | Không | Không | Quyền riêng nếu được duyệt | Quyền riêng và audit |

Đây là baseline đề xuất. Tổ chức có thể chọn mô hình khác nhưng phải ghi quyết định, dữ liệu bị ảnh hưởng và test tương ứng.

## 4. Công thức scope

```text
effective_sources =
  sources_linked_to_notebook
  ∩ sources_readable_by_actor
  ∩ sources_with_allowed_searchable_versions
  ∩ requested_selection
```

- Nếu không chọn nguồn thủ công: `requested_selection` là tập nguồn hợp lệ trong notebook, không phải toàn kho.
- Nếu client gửi source trái quyền: từ chối hoặc báo lỗi an toàn theo policy; không âm thầm mở rộng tập.
- Áp dụng trước search và trước lấy context; expand chỉ trong cùng source/version hợp lệ.
- Với shared storage, người hỏi và storage owner là hai khái niệm riêng.
- User/notebook headers do caller tin cậy gửi vẫn cần scope contract và service authentication.

## 5. Các bề mặt phải cùng chính sách

Search dense/BM25, parent/page expansion, query rewrite có history, summary, citation resolver, image proxy, preview/download, cache, debug API, tracing/export và artifact retrieval.

Không chỉ lọc UI. Không dùng việc giấu link làm access control. Không public bucket để viewer “dễ chạy”.

## 6. Thu hồi quyền, dữ liệu phát sinh và xóa

### 6.1. Hành vi đề xuất

- Request mới resolve quyền hiện hành; cache không bypass quyền.
- Thu hồi quyền làm mất quyền mở citation/file/ảnh tương ứng và vô hiệu hóa artifact tổng hợp không còn hợp lệ.
- Không đưa history chứa nguồn đã thu hồi vào context mới nếu chưa có policy revalidation phù hợp.
- Stream đang chạy: đề xuất kiểm tra tại boundary truy xuất/phát output và dừng khi phát hiện revoke; mức độ tức thời cần chốt.
- Signed scope/URL ngắn hạn không tự bảo đảm revoke tức thời; TTL và cơ chế kiểm tra phải được duyệt.
- Không hứa xóa thông tin user đã xem, copy hoặc lưu ngoài hệ thống.

### 6.2. Các quyết định còn mở

Hiển thị hay ẩn lịch sử cũ; redaction note/summary; thời gian purge artifact/cache/index; retention audit và backup; quyền legal hold; quy trình hỗ trợ sự cố. Theo `DEC-05`, `DEC-06`, `DEC-07` ở `07`.

Backup có thể giữ dữ liệu trong retention đã duyệt; restore cần áp dụng lại tombstone/revocation, không làm nguồn đã xóa hồi sinh.

## 7. Trust boundaries

1. Browser → App: input không tin cậy, auth/CSRF/CORS/validation.
2. App → RAG/worker: service identity, scope integrity, network restrictions.
3. Worker → file/converter: nội dung không tin cậy, sandbox/resources/network.
4. RAG → search/storage: least privilege, scoped access và safe queries.
5. RAG → model: dữ liệu có thể nhạy cảm, egress/provider policy.
6. System → log/debug/evaluator: tránh kênh rò rỉ phụ.

## 8. Threat register sơ bộ

| ID | Đe dọa | Kiểm soát cần thiết | Bằng chứng sau triển khai |
|---|---|---|---|
| TH-01 | Đổi ID đọc notebook/source khác | Ownership/ACL phía server | Isolation tests |
| TH-02 | Bỏ filter ở BM25/parent/summary | Scope abstraction, deny-empty | Test từng code path |
| TH-03 | Cache trả nội dung sau revoke | Revision + revalidation/invalidation | Revoke/cache tests |
| TH-04 | File độc hại/ZIP bomb/parser exploit | Scan, sandbox, limit, patching | Malformed-file/security tests |
| TH-05 | Prompt injection trong tài liệu | Treat source as data, không cấp tool ngoài scope | Adversarial corpus |
| TH-06 | Citation/URL đoán được | Resolver auth, không public object | Direct URL tests |
| TH-07 | Secret trong UI/log/debug | Secret store, redaction, admin scope | Secret scan/review |
| TH-08 | XSS qua Markdown/filename | Safe renderer, sanitization, CSP phù hợp | Browser security tests |
| TH-09 | Upload/chat làm cạn tài nguyên | Quota, admission/deadline, per-user limits | Load/abuse tests |
| TH-10 | Delete race/job retry hồi sinh source | Tombstone, version check, idempotency | Race/fault tests |
| TH-11 | Provider ngoài lưu/truyền dữ liệu không được phép | Approval, endpoint allowlist, contract review | Config/egress audit |
| TH-12 | LLM judge/log có dữ liệu nhạy cảm | Giữ cùng policy corpus, phân quyền evaluator | Evaluation run manifest |

Prompt không phải security boundary. LLM không được quyền tự mở rộng ACL hoặc thực hiện side effect chỉ vì tài liệu yêu cầu.

## 9. Tối thiểu cần duyệt trước khi dùng dữ liệu

- Chủ sở hữu dữ liệu và quyền dùng cho dev/test/benchmark.
- Data class, redaction và cách lưu local/remote.
- Model/evaluator nào được phép nhận loại dữ liệu nào.
- Ai được đọc raw/excerpt/trace/debug.
- Retention và cách xóa khỏi dataset.
- Quy trình báo lỗi/rò rỉ.

**Không lưu mật khẩu, API key, token hay raw Restricted data trong bộ tài liệu này.**
