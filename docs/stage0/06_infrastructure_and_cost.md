# Khảo sát hạ tầng, workload và chi phí

**Trạng thái:** `DRAFT — CHƯA KHẢO SÁT SERVER ĐÍCH`

## 1. Những gì đã biết và chưa biết

- `OBSERVED`: workspace đang được thao tác trên Windows; đây không phải thông số server production.
- `PROPOSED`: tách app, xử lý tài liệu và model theo nhu cầu tải; chưa chốt số máy hoặc cấu hình triển khai.
- `TBD`: quyền dùng các host đó, server đích thực tế, GPU/VRAM, RAM/disk, network, ngân sách.

Không tự truy cập máy, cài phần mềm, tải model, mở firewall hay đo tải server khi chưa được chủ hạ tầng cho phép.

## 2. Workload cần thu thập

| Biến | Cần điền | Vì sao quan trọng |
|---|---|---|
| Số tài khoản / active ngày | TBD | Quy mô sản phẩm, không bằng concurrency |
| Concurrent conversations / generations | TBD | Capacity model |
| Query arrival rate trung bình/peak | TBD | Queue/admission control |
| Input/output tokens p50/p95 | TBD | TTFT, completion, KV cache và cost |
| Số file/trang hiện có, tăng trưởng/tháng | TBD | Batch ingestion/storage |
| Upload file/ngày, burst lớn nhất | TBD | Queue wait/parsing |
| Size/page distribution | TBD | Không sizing chỉ theo mean |
| Tỷ lệ text/scan/table/image/Office | TBD | CPU/GPU và parser routing |
| Ngôn ngữ, tài liệu dài, số source/notebook | TBD | Analyzer, candidate scope và context |
| Quyền source/user và biến động grants | TBD | Chi phí filter/cache invalidation |
| Tần suất summary/VLM/re-ingest | TBD | Tải khác chat |
| Update/delete/retention | TBD | Version storage, purge và backup |
| Offline/egress restrictions | TBD | Model artifacts, fonts, OCR, updates |

Nguồn ước lượng phải ghi rõ: analytics thật, khảo sát nghiệp vụ hoặc giả định. Không trộn giả định và số đo.

## 3. Hardware inventory

Dùng [templates/infrastructure_inventory.csv](templates/infrastructure_inventory.csv).

Mỗi máy/môi trường cần: vai trò, OS, CPU, RAM, disk type/free, GPU/count/VRAM, driver/CUDA compatibility, network, container runtime, owner, quyền truy cập, vị trí backup và tình trạng khảo sát.

**Không ghi mật khẩu/private key/API key vào CSV.** Chỉ ghi tham chiếu đến hệ quản lý secrets hoặc đầu mối cấp quyền.

## 4. Profile triển khai ứng viên

| Profile | Mục tiêu | Thành phần | Giới hạn |
|---|---|---|---|
| Dev-lite | Dựng nền stage 1 | UI/API/DB/queue/search local; model endpoint riêng | Không đại diện performance production |
| Local full | Debug end-to-end | Thêm parser/model nếu phần cứng đủ | Cạnh tranh tài nguyên với IDE/OS |
| Split app/RAG | Pilot nội bộ | App/DB tách worker/search/model | Một host RAG vẫn là failure domain lớn |
| Production scaled | SLA/capacity cụ thể | Phân tách workload, replicas/cluster nếu cần | Chỉ chọn sau load test và phân tích chi phí |

Docker Compose có thể phù hợp pilot hoặc một số production workload; Kubernetes không phải điều kiện mặc định. Single-node không tự có HA.

## 5. Sizing bằng mô hình, chưa phải số cam kết

### 5.1. Ingestion

```text
service_capacity_ideal ≈ parallel_slots / mean_service_time
queue_delay phụ thuộc arrival rate, burst, variance, retry và resource contention
```

Đây chỉ là gần đúng. Nhân đôi worker không bảo đảm gấp đôi throughput khi cùng GPU/disk.

### 5.2. Generation

```text
required_active_slots ≈ arrival_rate × mean_service_time
```

Quan hệ gần đúng để khảo sát tải ổn định, không phải công thức bảo đảm p95. Cần input/output token distribution, continuous batching, context length và KV cache.

### 5.3. Search/storage

```text
raw_vector_bytes = chunk_count × dimensions × bytes_per_component
total_storage =
  raw_files + previews/images + parsed_artifacts + search_index
  + retained_versions + replicas + snapshots/backups + headroom
```

Ví dụ minh họa: 1.000.000 vector × 1.024 chiều × 4 bytes = 4.096.000.000 bytes, khoảng 4,096 GB thập phân chỉ cho giá trị vector thô. Đây không phải kích thước ES index thực tế; HNSW/text/metadata/copies/quantization làm footprint khác.

### 5.4. GPU

VRAM gồm weights, activations/workspace, KV cache, batches và runtime overhead. Không chọn GPU chỉ bằng số tham số model. Parsing/VLM/embedding/rerank/generation dùng chung GPU phải có budget tổng.

## 6. Mô hình chi phí

| Khoản | Cách tính/thu thập |
|---|---|
| Hardware self-host | Khấu hao/thuê + điện + storage + network + bảo trì |
| Model API | Input/output/embedding/image usage × đơn giá hợp đồng hiện hành |
| Evaluation | Số sample × judge calls/tokens; human review time |
| Re-ingest | Corpus/version count × parse/embed/VLM cost |
| Backup/DR | Dung lượng, replication, restore drill và thời gian vận hành |
| Nhân lực | Dev, dữ liệu/gán nhãn, QA, vận hành, bảo mật |
| Headroom | Burst, retry, failures và tăng trưởng |

Giá hiện hành, tiền tệ, thuế và ngân sách: `TBD`. Không suy rằng self-host luôn rẻ hơn API; so tổng chi phí ở cùng workload và quality target.

## 7. Kiểm tra khả thi trước stage 1

- Có máy dev và quyền dùng runtime/registry phù hợp.
- Có repository/CI hoặc phương án tạm đã duyệt.
- Có policy tải dependency/model/font/OCR assets và license.
- Có endpoint model thử hoặc kế hoạch spike tách biệt được duyệt.
- Dataset thử không vi phạm privacy; ngoại tuyến/online được chốt.
- Người phụ trách hạ tầng đã nhận việc; không chỉ ghi hostname.

## 8. Việc hoãn tới stage sau

Đo VRAM thực, tokens/s, HNSW memory, query p95, 429 rate, capacity tổng và failure recovery thực hiện khi có pipeline. Stage 0 chỉ chuẩn bị workload, mẫu đo, budget và quyết định profile khởi đầu.
