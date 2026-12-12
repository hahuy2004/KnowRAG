# Chạy stage 4 ở local

## Công dụng

Bật embedding/tìm kiếm cho nguồn đã trích xuất, không thay tài khoản hoặc dữ liệu đã có.
Hoàn thành [setup stage 3](../stage3/01_local_setup.md) trước: private S3, PostgreSQL,
Valkey, migration và worker/dispatcher.

## 1. Chuẩn bị hạ tầng và model

Không ghi đè `.env` đang dùng. Cấu hình `ELASTIC_PASSWORD` và `DA_SEARCH_PASSWORD` cùng giá trị
local đủ mạnh; không đưa password vào Git hoặc chat.

```powershell
docker compose --env-file .env -f infra/compose.yaml --profile search --profile embedding up -d search embedding
docker compose --env-file .env -f infra/compose.yaml exec embedding ollama pull qwen3-embedding:0.6b
```

Nếu đã có Ollama ở `127.0.0.1:11434`, **không khởi động thêm container cùng port**.
Chạy lệnh pull trong runtime sẵn có nếu model chưa có. Runtime phục vụ tài liệu local;
download runtime/model dùng Internet, không có nghĩa cho phép gửi tài liệu ra API bên ngoài.

Baseline: Ollama `0.13.1`, Qwen3-Embedding `0.6b`, manifest khoảng 639 MB, vector 1024 chiều.
Ảnh Docker Ollama còn lớn hơn model; chuẩn bị dung lượng ổ đĩa và khoảng 5–6 GB RAM khả dụng
cho model + ES + DB/Valkey/S3/ứng dụng, thực tế phụ thuộc tải.

Model card: [Qwen/Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B)
(Apache-2.0); distribution [Ollama](https://ollama.com/library/qwen3-embedding:0.6b).
Đây là ghi nhận license của model, **không phải** phê duyệt pháp lý/supply chain của toàn bộ stack.

## 2. Pin model và bật cấu hình

```powershell
.\.venv\Scripts\python.exe -m backend.retrieval.cli probe
```

Lấy `DA_EMBEDDING_REVISION` từ output và thêm/sửa từng khóa trong `.env`:

```dotenv
DA_RETRIEVAL_ENABLED=true
DA_EMBEDDING_URL=http://127.0.0.1:11434
DA_EMBEDDING_MODEL=qwen3-embedding:0.6b
DA_EMBEDDING_REVISION=<64 ký tự hex lấy từ probe, không gồm dấu ngoặc>
DA_EMBEDDING_DIMENSIONS=1024
DA_SEARCH_URL=http://127.0.0.1:9200
DA_SEARCH_ENABLED=true
DA_RETRIEVAL_INDEX_PREFIX=knowrag-units
DA_RETRIEVAL_BM25_FALLBACK=true
```

Không dùng digest ví dụ như một giá trị mặc định. Tag model có thể thay đổi; adapter kiểm tra
digest trước/sau inference. Không tự pull khi API/worker khởi động.
Chỉ hỗ trợ embedding/search endpoints có hostname `localhost` hoặc `127.0.0.1`, không redirect/proxy môi trường.

## 3. Migration và khởi tạo index

Backup dữ liệu ứng dụng trước khi migrate. **Không chạy downgrade/reset trên DB đang có dữ liệu.**

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m backend.retrieval.cli init-index
```

Migration mới `0004_hybrid_retrieval` thêm bảng; không reset tài khoản, nguồn hoặc S3.
Lệnh init kiểm tra embedding thật trước, tạo strict mapping cho space hiện tại nếu chưa có;
không xóa/ghi đè index đã có. Nếu mapping không khớp, báo lỗi để điều tra.

Đổi digest/dimension/unit config/prefix tạo space/index mới. Dispatcher sẽ discover lại
các version đã parse cho space mới; UI chỉ tìm trong space hiện tại.

## 4. Chạy ứng dụng

Vẫn **4 terminal BE/FE/worker/dispatcher** theo stage 3. Restart các tiến trình sau khi đổi `.env`
hoặc code; không chỉ refresh browser. RAG HTTP diagnostics không bắt buộc.

Worker local Windows:

```powershell
.\.venv\Scripts\python.exe -m celery -A backend.jobs.celery_app:app worker --pool=solo --concurrency=1 --loglevel=WARNING --without-gossip --without-mingle
```

Dispatcher:

```powershell
.\.venv\Scripts\python.exe -m backend.jobs.dispatcher
```

Mở notebook → upload/chờ trích xuất → mở phần tìm nội dung → kiểm tra nguồn
“Tìm kiếm được” → nhập query. Có thể chọn nguồn, đổi mode, xem rank/span và index lại.
Nguồn “Chỉ từ khóa” cần model hoạt động trở lại và yêu cầu index lại nếu muốn dense/hybrid đầy đủ.

## Phần chưa triển khai / lưu ý

- Bật cờ không đồng nghĩa runtime/index/migration đã sẵn sàng.
- `GET /health/ready` vẫn là readiness hạ tầng tổng quát, không kiểm chứng model digest/index space.
  Dùng CLI init và API trạng thái nguồn để kiểm tra stage 4.
- Không dùng search/model endpoints công khai. Cần review TLS/auth/IAM/network nếu triển khai khác local.
- Script smoke dùng DB/container/index synthetic riêng, không tự migrate hay seed DB ứng dụng.
- Tắt retrieval khiến pipeline/cleanup retrieval không chạy; không được hiểu là đã xóa byte ES.
