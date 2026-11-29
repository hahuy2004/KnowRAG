# Kiến trúc định hướng và hợp đồng khái niệm

**Trạng thái:** `PROPOSED` · **Phạm vi:** định hướng stage 0, chưa phải LLD/OpenAPI/DDL.

## 1. Quyết định kiến trúc đề xuất

| Mã | Định hướng | Lý do / đánh đổi |
|---|---|---|
| ARCH-01 | Web → App API → RAG API, worker xử lý nền | Rõ trách nhiệm, nhưng cần contract/version và observability liên service |
| ARCH-02 | PostgreSQL là nguồn sự thật cho nghiệp vụ/quyền/job | Cần đồng bộ search projection và xử lý partial failure |
| ARCH-03 | Object storage lưu file gốc/artifact bất biến | Không phụ thuộc filesystem của một worker; cần backup/quyền URL |
| ARCH-04 | Celery + Redis/Valkey; durable job/outbox/reconciliation | Giao tác vụ có thể trùng; idempotency bắt buộc |
| ARCH-05 | Elasticsearch cho BM25/vector; model/index có version | Một engine hybrid; sizing/license/version phải review |
| ARCH-06 | Native parser và Docling/OCR, canonical output chung | Giữ ngữ nghĩa định dạng, đổi lại adapter cần test |
| ARCH-07 | Provider adapters, streaming/cancellation xuyên suốt | Đổi model được nhưng không tự tương thích embedding spaces |

Đây chưa phải phê duyệt sản phẩm/công nghệ cuối cùng. Quyết định ở `07`; version dependencies và schema thực thi chốt ở stage 1.

## 2. Component và ranh giới

```text
                    Browser
                       |
                  App API
           /           |           \
   PostgreSQL     Object Store     RAG API
   ACL / jobs     Raw / artifacts    |
        |                            +--> Search
       Outbox                        +--> Model endpoints
        |
   Broker / Workers
        |
   Parse -> Chunk -> Embed -> Stage index -> Publish version
```

- Browser không gọi Elasticsearch, DB, object console hoặc RAG debug trực tiếp.
- App chịu trách nhiệm xác thực user, resolve quyền và nghiệp vụ.
- RAG nhận scope đã kiểm chứng từ caller tin cậy; không nhận arbitrary ES query từ browser.
- Worker chạy với service identity tối thiểu quyền, xử lý theo job/source/version.
- Không bắt buộc API gọi API cho mọi bước trong một worker; tránh thêm queue/poll layer không cần thiết.

## 3. Định danh và thực thể

| Thực thể/ID | Bất biến cần giữ |
|---|---|
| `user_id`, `notebook_id` | Client không tự tạo quyền từ ID |
| `storage_scope_id` | Phạm vi lưu vật lý/logic, không đồng nghĩa quyền xem cả kho |
| `source_id` | Không lấy filename làm danh tính |
| `document_version_id` | Nội dung đã publish không sửa tại chỗ |
| `artifact_id`, `element_id` | Truy được về source/version và parser revision |
| `chunk_id` | Gắn với version/chunker; không giả định ổn định khi thay cách chunk |
| `embedding_space_id` | Model revision + encoding/preprocessing + dimension |
| `job_id`, `attempt_id` | Phân biệt công việc logic và lần thử |
| `acl_revision`, `corpus_revision` | Phục vụ invalidation/tái xác thực, không thay auth check |
| `conversation_id`, `message_id`, `citation_id` | Có chủ sở hữu và provenance |

Không thiết kế chi tiết kiểu UUID/ULID, bảng/index DB hoặc enum API tại stage 0; stage 1 hoàn thiện trong giới hạn các invariant này.

## 4. Luồng upload và publish

1. App xác thực quyền upload và quota.
2. Nhận stream có limit, tạo ID và lưu bản gốc bền vững.
3. Ghi source/version/job/outbox; lỗi giữa object storage và DB phải có cleanup/reconciliation.
4. Dispatch qua broker; worker acquire job/lease.
5. Parse thành elements; lưu warnings/page coverage.
6. Chunk và embedding; không sinh vector giả khi provider lỗi.
7. Index staging theo version; kiểm tra các điều kiện publish.
8. Chuyển active version theo cơ chế nhất quán, truy vấn chỉ chọn version đang hợp lệ.
9. Invalidate revision/cache; cleanup version cũ theo retention.

**Không có distributed transaction nguyên tử tự nhiên giữa DB, object storage, broker và ES.** Thiết kế chi tiết cần idempotency, trạng thái trung gian, retry và reconciliation.

## 5. State machine khái niệm

```text
accepted -> queued -> processing -> publishing -> ready
                    |                    |
                    +-> failed <---------+
                    +-> cancel_requested -> cancelled

ready -> deleting -> deleted
processing/publishing -> deleting -> deleted

processing -> degraded_searchable
  chỉ khi chính sách cho phép và các bảo đảm text/scope/version vẫn đạt
```

- Progress chỉ mô tả công đoạn, không phải điều kiện bảo mật hoặc readiness duy nhất.
- Job completed không tự chứng minh source đã searchable đúng.
- Nền xóa/version phải có từ MVP; UI quản lý nhiều phiên bản hoàn thiện stage 7.
- `degraded_searchable` không được dùng để che parser mất nội dung nghiêm trọng.

## 6. Luồng chat

1. Xác thực user; kiểm tra conversation/notebook.
2. Resolve tập source/version ready/degraded hợp lệ theo policy.
3. Giao tập đó với source selection; rỗng thì dừng, không bỏ filter.
4. Lấy history trong phạm vi được phép sử dụng hiện tại.
5. Contextualize nếu cần, cùng deadline tổng.
6. BM25/dense cùng filter; RRF; rerank/expansion theo cấu hình.
7. Pack context với evidence IDs và budget token.
8. LLM stream; validation ID/evidence; phát citation update.
9. Lưu response status và usage; cancel upstream khi client dừng.

Tóm tắt dùng cùng scope nhưng đọc đủ phần nguồn cần tổng hợp; không bắt buộc qua hybrid top-k.

## 7. Hợp đồng khái niệm

| Contract | Dữ liệu tối thiểu đề xuất |
|---|---|
| Source | ID, notebook links, active version, processing/searchability state, display name |
| Job | Source/version, stage, progress, attempt, timestamps, typed error, cancellation |
| Retrieval scope | Actor, storage scope, notebook, allowed source/version set, revision |
| Retrieval result | Source/version/chunk, text, evidence locator, ranking/mode, warnings |
| Citation | Evidence IDs, excerpt, source/version, page/span/sheet/slide/cell/crop locator |
| Chat event | Request/message ID, sequence, event type, payload, final response status |
| Error | Code, retriable flag, safe message, trace ID; không lộ raw upstream secret |

Event types ứng viên: `status`, `answer_delta`, `citation_update`, `error`, `complete`, `heartbeat`. Không đóng băng tên endpoint/event trước review contract ở stage 1.

## 8. Canonical document model

- Document metadata: source/version/checksum, parser/config revision, detected language.
- Elements: heading/paragraph/table/image, text, reading order, parent/section.
- Locator: PDF page index/label, bbox; DOCX paragraph; PPTX slide; XLSX sheet/cell range.
- Artifact refs: bản gốc, PDF preview nếu có, ảnh/crop.
- Quality signals: missing pages, OCR confidence nếu đáng tin, warnings, extraction mode.

Ví dụ số trang in trong PDF khác page index vật lý cần được giữ riêng. Citation không được đoán page từ chunk position.

## 9. Công nghệ chưa chốt

Model/revision/quantization; parser/OCR backend; phiên bản Elasticsearch; cách lưu vector/replica; queue sizing; số process; limits; signed scope; cơ chế atomic activation ở app/search; observability backend.

Địa chỉ dịch vụ, port, model và giới hạn tải phải được xác định theo môi trường đã được cấp quyền, yêu cầu bảo mật và kết quả kiểm thử; không mặc định có sẵn hạ tầng.
