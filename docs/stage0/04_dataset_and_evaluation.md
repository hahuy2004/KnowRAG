# Corpus, Golden Dataset và protocol đánh giá

**Trạng thái:** `PROPOSED` · **Corpus nghiệp vụ đã được duyệt:** chưa có  
**Kết quả benchmark mới:** chưa có. Các kích thước mẫu dưới đây là kế hoạch, không phải dữ liệu đã thu thập.

## 1. Mục tiêu

Tạo bằng chứng để biết hệ thống sai ở parser, chunking/retrieval, context, generation hay citation. Không chọn model chỉ dựa vào demo thuận lợi.

Corpus phải đại diện cho tài liệu mà người dùng mục tiêu thực sự khai thác. Chỉ nhận test source có quyền sử dụng rõ ràng; ghi domain, định dạng và hạn chế của từng nhóm nguồn.

## 2. Các lớp dataset

| Lớp | Đầu vào | Ground truth | Chẩn đoán |
|---|---|---|---|
| Parsing | File gốc/trang | Text, bảng, reading order, locator được kiểm tra | Mất/sai nội dung trước search |
| Retrieval | Corpus + câu hỏi + scope | Qrels và evidence IDs | Tìm/xếp hạng evidence |
| Generation | Câu hỏi + context cố định | Đáp án, claims/support | LLM/prompt độc lập retrieval |
| Citation | Answer/claim + evidence | Claim–evidence support và locator | Gắn nguồn đúng và đủ |
| End-to-end | File → query | Đáp án/evidence có quyền | Toàn pipeline |
| Security | Actors/grants/source fixtures | Allow/deny và phần không được tiết lộ | Cô lập và revoke |

Benchmark công khai như MIRACL/BEIR/RAGBench chỉ bổ sung chẩn đoán. Chúng không thay thế câu hỏi nghiệp vụ, quyền hoặc parser trên tài liệu nội bộ.

## 3. Kế hoạch thu thập

### 3.1. Phân tầng cần có

- Ngôn ngữ: VI/EN/JA theo phạm vi release; không suy từ điểm EN sang VI/JA.
- Format: PDF text, scan, TXT/MD; Office và multimodal cho core.
- Nội dung: quy trình, hướng dẫn, bảng/số liệu, thuật ngữ/mã định danh, biểu đồ/sơ đồ.
- Độ khó: một đoạn, nhiều đoạn/trang, nhiều nguồn, thiếu đáp án, mâu thuẫn và phiên bản.
- Lỗi đầu vào: corrupt/encrypted/empty, layout lạ; chỉ dùng file kiểm thử an toàn và được duyệt.
- Quyền: cá nhân, chung notebook khác grants, source không thuộc notebook, revoked/deleted.

### 3.2. Quy mô theo mục đích

- **Smoke đề xuất:** tối đa khoảng 20 query được chọn có chủ đích để kiểm tra pipeline, không đo chất lượng tổng quát.
- **Pilot đề xuất:** tối đa khoảng 200 query sau khi chốt phân tầng, ngân sách và nhân lực gán nhãn.
- **Release set:** cỡ mẫu và phân bố `TBD`, dựa trên domain/rủi ro; phải được duyệt trước kết luận chất lượng.
- Phải ghi số câu/file thật sự nhận được và đã review; không điền “200 mẫu” nếu mới có kế hoạch.

Stage 0 không bắt buộc hoàn tất toàn bộ benchmark core. Cần có tập khởi đầu hợp lệ, người gán nhãn và kế hoạch hoàn thiện từng release.

## 4. Quy trình dữ liệu

1. Chủ dữ liệu cho phép sử dụng cho dev/test/evaluation và xác định provider policy.
2. Điền inventory: ID, classification, language, version, size, pages, quyền và checksum.
3. Lưu raw ở vị trí kiểm soát, read-only theo quy trình; không nhét file nội bộ vào Git mặc định.
4. Tạo bản redacted nếu cần; bản redacted là artifact/version khác, không dùng checksum bản gốc thay cho nó.
5. Người có quyền đọc nguồn soạn câu hỏi, expected outcome, đáp án và evidence locator.
6. Reviewer độc lập kiểm tra câu quan trọng; bất đồng cần adjudication và lưu lý do.
7. Chia tuning/dev/test theo source family/version; tránh câu gần trùng hoặc cùng tài liệu rơi cả tuning và holdout.
8. Freeze manifest + labels; thay nhãn phải bump dataset revision.
9. Khi thay quyền/xóa dữ liệu, xác định ảnh hưởng tới dataset/artifact/run đã lưu.

LLM có thể hỗ trợ tạo câu hỏi nếu được phép, nhưng **không tự phê duyệt nhãn do chính nó sinh**.

## 5. Schema tài liệu

Biểu mẫu: [templates/document_inventory.csv](templates/document_inventory.csv).

| Trường | Ý nghĩa |
|---|---|
| `source_id`, `document_version_id` | ID dataset ổn định; không dùng filename làm khóa |
| `relative_path` | Đường dẫn trong kho dữ liệu đã duyệt, không phải URL public |
| `file_type`, `language` | Format/ngôn ngữ; cho phép mixed/unknown có chú thích |
| `bytes`, `page_count` | Đã đo mới điền; Office chưa có trang thì để trống/ghi N/A trong notes |
| `sha256` | Hash file đúng version, 64 ký tự hex khi đã tính |
| `data_class`, `owner` | Phân loại và người chịu trách nhiệm |
| `usage_permission`, `external_provider_allowed` | Quyền dùng; `unknown` không có nghĩa cho phép |
| `source_family_id`, `split` | Nhóm chống leakage và dev/tuning/test |
| `status` | collected/permission_pending/labeling/reviewed/frozen/excluded |

## 6. Schema câu hỏi và evidence

Biểu mẫu: [templates/evaluation_questions.csv](templates/evaluation_questions.csv).

- `question_id`, `dataset_split`, `language`, `question_type`, `question_text`.
- `actor_fixture_id`, `notebook_fixture_id`, `selected_source_ids_json`.
- `expected_outcome`: `answer`, `abstain`, `deny` hoặc `clarify`.
- `expected_answer`: biến thể đáp án hợp lệ; không buộc khớp chuỗi nếu task không phải exact match.
- `evidence_json`: danh sách source/version/locator/quote đã kiểm tra.
- `forbidden_source_ids_json`: fixture dùng để kiểm tra không vượt quyền, không gửi field này vào prompt của ứng dụng.
- `review_status`, `reviewer`, `notes`.

Ví dụ schema dưới đây **hoàn toàn giả lập**, không có file nguồn thật và không được tính là Golden Set:

```json
{
  "question_id": "EXAMPLE-Q-001",
  "dataset_split": "dev",
  "language": "vi",
  "question_type": "single_evidence",
  "question_text": "Báo cáo thử nghiệm phải được nộp vào thứ mấy?",
  "actor_fixture_id": "EXAMPLE-USER-A",
  "notebook_fixture_id": "EXAMPLE-NB-A",
  "selected_source_ids": ["EXAMPLE-SOURCE-001"],
  "expected_outcome": "answer",
  "expected_answer": "Thứ Sáu.",
  "evidence": [
    {
      "source_id": "EXAMPLE-SOURCE-001",
      "document_version_id": "EXAMPLE-V1",
      "locator": {"page_index_1_based": 2},
      "quote": "Báo cáo thử nghiệm phải được nộp vào thứ Sáu."
    }
  ],
  "review_status": "example_only"
}
```

JSON này minh họa cấu trúc; cột CSV tương ứng dùng JSON string theo quy tắc CSV ở `templates/README.md`.

## 7. Qrels và relevance

- Định nghĩa retrieval unit trước khi chấm: document/page/chunk/element.
- Khi đổi chunker, dùng locator/evidence gốc để map sang chunk mới; không sao chép chunk IDs cũ một cách máy móc.
- Có thể chọn graded relevance 0/1/2, nhưng phải có hướng dẫn và calibration trước labeling.
- Không tự nâng relevance vì model retrieve được một đoạn “có vẻ liên quan”.
- Unjudged không luôn đồng nghĩa irrelevant; báo rõ nếu qrels chưa đủ.
- Query có scope cụ thể chỉ chấm trên corpus hợp lệ trong scope đó, đồng thời công bố kích thước candidate scope.

## 8. Protocol run

Mỗi run phải có:

1. Run ID, thời điểm, code revision hoặc build ID.
2. Dataset revision/checksum, split, sample count và số mẫu lỗi/bị loại.
3. Parser/chunker/tokenizer/model/prompt/reranker/index revisions.
4. Candidate scope, top-k, filters, context budget, seed nếu áp dụng.
5. Hardware/model endpoint, concurrency, queue load, cache warm/cold.
6. Raw prediction/evidence/citations, typed errors, usage và timings.
7. Evaluator/version/rubric, người review và xử lý bất đồng.

Thay một biến khi chạy ablation. Không so các run dùng khác generator/evaluator/corpus rồi quy toàn bộ cải thiện cho chunker.

## 9. Cách báo cáo

- Parsing: edit distance/completeness/table/reading order, ghi chiều tốt lên của metric.
- Retrieval: Recall@K, MRR/nDCG, evidence coverage, no-result rate.
- Generation: correctness/faithfulness/relevance/abstention; đọc đúng định nghĩa metric.
- Citation: valid IDs, hỗ trợ claim, phủ claims cần dẫn nguồn, locator accuracy và mở được evidence.
- Vận hành: queue wait, retrieval, TTFT, completion, p50/p95, errors/429/cost.
- Tách theo language/format/task; báo cả macro và sample-weighted khi phù hợp, ghi công thức.
- Busy/timeout/fallback là kết quả vận hành riêng, không tính lẫn thành câu trả lời đúng.
- Báo uncertainty/cỡ mẫu và giới hạn; smoke không dùng tuyên bố SLA hoặc chất lượng toàn bộ.

## 10. Điều kiện dataset stage 0 sẵn sàng

- Có người sở hữu, quyền sử dụng và nơi lưu được duyệt.
- Có manifest đầu tiên với checksum thực, không chỉ template.
- Có câu hỏi khởi đầu và evidence được người có quyền kiểm tra.
- Có negative/ACL fixtures và ít nhất một tình huống không có đáp án.
- Có split/review policy và kế hoạch mở rộng; cỡ mẫu cuối được ghi ở `DEC-09`.

**Trạng thái hiện tại:** các điều kiện dữ liệu thật chưa được xác nhận; không đánh dấu hoàn tất.
