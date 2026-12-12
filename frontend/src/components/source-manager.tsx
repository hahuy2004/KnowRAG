import { useEffect, useRef, useState, type FormEvent } from "react";
import type { z } from "zod";
import { api, downloadFile, errorMessage, noContent } from "@/lib/http";
import { chunkPageSchema, documentPageSchema, sourcePageSchema, sourceSchema, uploadSchema, type Source } from "@/lib/source-contracts";

const statuses: Record<Source["status"], string> = {
  queued: "Đang chờ", processing: "Đang xử lý", ready: "Đã trích xuất", failed: "Lỗi xử lý", cancelled: "Đã hủy"
};
const stages: Record<string, string> = {
  queued: "Chờ worker", downloading: "Đọc file gốc", parsing: "Trích xuất và chia đoạn",
  publishing: "Lưu kết quả", ready: "Hoàn tất", failed: "Thất bại", cancelled: "Đã hủy"
};
const errors: Record<string, string> = {
  needs_ocr: "PDF có trang ảnh chưa đọc được. OCR chưa có ở stage 3.",
  encrypted_pdf: "PDF có mật khẩu, chưa hỗ trợ giải mã.",
  empty_content: "Không trích xuất được nội dung văn bản.",
  invalid_pdf: "PDF lỗi hoặc không đọc được.",
  invalid_encoding: "File cần mã hóa UTF-8.",
  content_limit: "Nội dung vượt giới hạn xử lý.",
  page_limit: "PDF vượt giới hạn số trang.",
  artifact_limit: "Kết quả trích xuất vượt giới hạn.",
  parser_timeout: "Đã quá thời gian xử lý cho phép.",
  parser_crashed: "Bộ đọc tài liệu đã dừng bất thường.",
  storage_unavailable: "Kho file tạm thời không sẵn sàng.",
  worker_lost: "Worker bị gián đoạn; đang thử phục hồi hoặc đã hết số lần tự thử.",
  owner_inactive: "Tài khoản chủ sở hữu đang bị khóa.",
  checksum_mismatch: "File gốc không khớp checksum đã lưu."
};

function DocumentPreview({ base, source, revision }: { base: string; source: Source; revision: number }) {
  const [mode, setMode] = useState<"chunks" | "document">("chunks");
  const [page, setPage] = useState(1);
  const [chunks, setChunks] = useState<z.infer<typeof chunkPageSchema> | null>(null);
  const [document, setDocument] = useState<z.infer<typeof documentPageSchema> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const path = `${base}/${source.id}/${mode}?page=${page}&page_size=10`;
    const read = mode === "chunks"
      ? api(path, chunkPageSchema, { signal: controller.signal }).then(value => { if (!controller.signal.aborted) { setChunks(value); setError(null); } })
      : api(path, documentPageSchema, { signal: controller.signal }).then(value => { if (!controller.signal.aborted) { setDocument(value); setError(null); } });
    void read.catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)); });
    return () => controller.abort();
  }, [base, source.id, mode, page, revision, retry]);
  const data = mode === "chunks" ? chunks : document;
  return <section className="panel source-preview" aria-label="Nội dung trích xuất">
    <h3>{source.title}</h3>
    <p className="muted">Phiên bản {source.version_number} · {source.version_id}</p>
    <div className="toolbar">
      <button className="refresh-button" disabled={mode === "chunks"} aria-pressed={mode === "chunks"} onClick={() => { setMode("chunks"); setPage(1); setError(null); setChunks(null); }}>Các đoạn</button>
      <button className="refresh-button" disabled={mode === "document"} aria-pressed={mode === "document"} onClick={() => { setMode("document"); setPage(1); setError(null); setDocument(null); }}>Văn bản gốc đã trích xuất</button>
      <button className="refresh-button" onClick={() => { setChunks(null); setDocument(null); setError(null); setRetry(value => value + 1); }}>Tải lại nội dung</button>
    </div>
    {error && <p role="alert" className="form-error">{error}</p>}
    {!data && !error && <p role="status">Đang tải nội dung…</p>}
    {data?.items.map(item => <article className="source-excerpt" key={item.id}>
      <small>{item.page ? `Trang ${item.page}` : "Văn bản"} · {item.section || item.id}</small>
      <pre>{item.text}</pre>
    </article>)}
    {data && <div className="toolbar">
      <button className="refresh-button" disabled={page <= 1} onClick={() => { setPage(page - 1); setChunks(null); setDocument(null); setError(null); }}>Trang trước</button>
      <span>Trang {page} · {data.total} mục</span>
      <button className="refresh-button" disabled={page * 10 >= data.total} onClick={() => { setPage(page + 1); setChunks(null); setDocument(null); setError(null); }}>Trang sau</button>
    </div>}
    <p className="muted">Đây là nội dung trích xuất. Tìm kiếm nằm ở phần bên dưới; chưa có chat hoặc citation viewer. Bộ đếm lexical không phải token của model.</p>
  </section>;
}

export function SourceManager({ notebookId }: { notebookId: string }) {
  const base = `/notebooks/${notebookId}/sources`;
  const [data, setData] = useState<z.infer<typeof sourcePageSchema> | null>(null);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const uploadKey = useRef(crypto.randomUUID());
  const input = useRef<HTMLInputElement | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const value = await api(`${base}?page=${page}&page_size=10`, sourcePageSchema, { signal: controller.signal });
        if (controller.signal.aborted) return;
        const lastPage = Math.max(1, Math.ceil(value.total / 10));
        if (page > lastPage) {
          setPage(lastPage); setSelected(null);
          return;
        }
        setData(value);
        if (value.items.some(item => ["queued", "processing"].includes(item.status))) timer = setTimeout(() => void load(), 2000);
      } catch (error) { if (!controller.signal.aborted) setError(errorMessage(error)); }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [base, page, revision]);
  function reload() { setError(null); setRevision(value => value + 1); }
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!files.length) return;
    if (files.length > 5 || files.some(file => file.size > 30 * 1024 * 1024) ||
        files.reduce((sum, file) => sum + file.size, 0) > 100 * 1024 * 1024) {
      setError("Tối đa 5 file/lần, 30 MB/file và tổng 100 MB."); return;
    }
    setUploading(true); setError(null);
    const body = new FormData();
    files.forEach(file => body.append("files", file));
    try {
      await api(base, uploadSchema, { method: "POST", body, headers: { "Idempotency-Key": uploadKey.current } });
      setFiles([]); uploadKey.current = crypto.randomUUID();
      if (input.current) input.current.value = "";
      setPage(1); reload();
    } catch (error) { setError(errorMessage(error)); }
    finally { setUploading(false); }
  }
  async function action(source: Source, operation: "cancel" | "retry" | "delete" | "rename" | "download", title?: string) {
    setBusy(source.id); setError(null);
    try {
      const path = `${base}/${source.id}`;
      if (operation === "download") await downloadFile(`${path}/download`, source.filename);
      else if (operation === "delete") {
        await api(path, noContent, { method: "DELETE" });
        setDeleting(null); if (selected === source.id) setSelected(null);
      } else await api(operation === "rename" ? path : `${path}/${operation}`, sourceSchema, {
        method: operation === "rename" ? "PATCH" : "POST",
        ...(operation === "rename" ? { body: JSON.stringify({ title }) } : {})
      });
      setRenaming(null); reload();
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(null); }
  }
  const preview = data?.items.find(source => source.id === selected && source.status === "ready");
  return <section className="source-manager" aria-label="Nguồn tài liệu">
    <div className="section-title"><div><h2>Nguồn tài liệu</h2><p className="muted">PDF có chữ, TXT và Markdown UTF-8. Không gửi tài liệu nhạy cảm khi chưa được phép.</p></div>
      <button className="refresh-button" onClick={reload}>Làm mới tài liệu</button></div>
    <form className="panel stack-form" onSubmit={event => void upload(event)}>
      <label>Chọn tài liệu<input ref={input} type="file" multiple accept=".pdf,.txt,.md" disabled={uploading}
        onChange={event => { setFiles(Array.from(event.target.files ?? [])); uploadKey.current = crypto.randomUUID(); }} /></label>
      <small>Tối đa 5 file/lần · 30 MB/file · tổng 100 MB. Giới hạn server có thể thấp hơn.</small>
      <button className="primary-button" disabled={uploading || !files.length}>{uploading ? "Đang gửi file…" : "Upload tài liệu"}</button>
    </form>
    {error && <p role="alert" className="form-error">{error}</p>}
    {!data && !error && <p role="status">Đang tải tài liệu…</p>}
    {data?.total === 0 && <p className="muted">Notebook chưa có tài liệu.</p>}
    <div className="source-list">{data?.items.map(source => <article className="panel source-card" key={source.id}>
      <h3>{source.title}</h3>
      <small>{source.kind.toUpperCase()} · {(source.size_bytes / 1024).toFixed(1)} KB · phiên bản {source.version_number}</small>
      <p role="status">{statuses[source.status]} · {stages[source.stage] || "Đang xử lý"} · {source.progress}%</p>
      {["queued", "processing"].includes(source.status) && <progress max={100} value={source.progress} aria-label={`Tiến độ ${source.title}`} />}
      {source.error_code && <p className="form-error">{errors[source.error_code] || "Không xử lý được tài liệu. Có thể thử lại."}</p>}
      <div className="toolbar">
        <button className="refresh-button" disabled={!!busy} onClick={() => void action(source, "download")}>Tải xuống</button>
        <button className="refresh-button" disabled={!!busy} onClick={() => setRenaming(source.id)}>Đổi tên</button>
        {source.status === "ready" && <button className="refresh-button" onClick={() => setSelected(source.id)}>Xem nội dung</button>}
        {["queued", "processing"].includes(source.status) && <button className="refresh-button" disabled={!!busy} onClick={() => void action(source, "cancel")}>Hủy xử lý</button>}
        {["failed", "cancelled"].includes(source.status) && <button className="refresh-button" disabled={!!busy} onClick={() => void action(source, "retry")}>Thử lại</button>}
        <button className="danger-button" disabled={!!busy} onClick={() => setDeleting(source.id)}>Xóa tài liệu</button>
      </div>
      {renaming === source.id && <form className="stack-form" onSubmit={event => {
        event.preventDefault(); void action(source, "rename", String(new FormData(event.currentTarget).get("title")));
      }}><label>Tên tài liệu<input name="title" defaultValue={source.title} maxLength={255} required disabled={!!busy} /></label>
        <div className="toolbar"><button className="primary-button" disabled={!!busy}>Lưu tên</button>
          <button type="button" className="refresh-button" onClick={() => setRenaming(null)}>Bỏ qua</button></div></form>}
      {deleting === source.id && <section role="alertdialog" aria-label="Xác nhận xóa tài liệu">
        <p>Xóa tài liệu này? Quyền truy cập bị chặn ngay; file được dọn nền, không có hoàn tác.</p>
        <button className="danger-button" disabled={!!busy} onClick={() => void action(source, "delete")}>Xác nhận xóa tài liệu</button>
        <button className="refresh-button" disabled={!!busy} onClick={() => setDeleting(null)}>Không xóa</button>
      </section>}
    </article>)}</div>
    {data && data.total > 10 && <div className="toolbar">
      <button className="refresh-button" disabled={page <= 1} onClick={() => { setPage(page - 1); setSelected(null); }}>Tài liệu trước</button>
      <span>Trang {page} · {data.total} tài liệu</span>
      <button className="refresh-button" disabled={page * 10 >= data.total} onClick={() => { setPage(page + 1); setSelected(null); }}>Tài liệu sau</button>
    </div>}
    {preview && <DocumentPreview key={preview.id} base={base} source={preview} revision={revision} />}
  </section>;
}
