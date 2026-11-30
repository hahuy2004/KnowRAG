import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "@/lib/http";
import { notebookPageSchema, notebookSchema } from "@/lib/workspace-contracts";
import type { z } from "zod";

export function NotebooksPage() {
  const [data, setData] = useState<z.infer<typeof notebookPageSchema> | null>(null);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void api(`/notebooks?q=${encodeURIComponent(query)}&page=${page}&page_size=12`, notebookPageSchema,
      { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)); });
    return () => controller.abort();
  }, [query, page, revision]);
  function reload() { setData(null); setError(null); setRevision(value => value + 1); }
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setBusy(true); setError(null);
    try {
      await api("/notebooks", notebookSchema, { method: "POST",
        body: JSON.stringify({ title: values.get("title"), description: values.get("description") }) });
      setCreating(false); setPage(1); reload();
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <section className="workspace-content">
    <div className="section-title"><div><div className="eyebrow">MY NOTEBOOKS</div>
      <h1>Notebook của tôi</h1><p className="muted">Không gian riêng của bạn. Tài liệu và hội thoại sẽ có ở giai đoạn sau.</p></div>
      <button className="primary-button" onClick={() => setCreating(true)}>Tạo notebook</button></div>
    <form className="toolbar" role="search" onSubmit={event => {
      event.preventDefault();
      setData(null); setError(null); setPage(1);
      setQuery(String(new FormData(event.currentTarget).get("q") ?? ""));
      setRevision(value => value + 1);
    }}>
      <label className="search-label">Tìm notebook<input name="q" maxLength={200} placeholder="Tìm theo tên notebook…" /></label>
      <button className="refresh-button">Tìm kiếm</button>
      <button className="refresh-button" type="button" onClick={reload}>Tải lại</button>
    </form>
    {error && <p role="alert" className="form-error">{error}</p>}
    {creating && <section className="panel editor-panel" aria-label="Tạo notebook mới">
      <h2>Tạo notebook mới</h2><form className="stack-form" onSubmit={event => void create(event)}>
        <label>Tên notebook<input name="title" required maxLength={200} disabled={busy} /></label>
        <label>Mô tả<textarea name="description" maxLength={2000} disabled={busy} /></label>
        <div className="toolbar"><button className="primary-button" disabled={busy}>Tạo</button>
          <button className="refresh-button" type="button" disabled={busy} onClick={() => setCreating(false)}>Hủy</button></div>
      </form></section>}
    {!data && !error && <p role="status">Đang tải notebook…</p>}
    {data?.items.length === 0 && <div className="empty-state"><strong>Chưa có notebook phù hợp</strong>
      <p>Tạo notebook mới hoặc thử một tên tìm kiếm khác.</p></div>}
    <div className="notebook-grid">{data?.items.map(item => <Link className="panel notebook-card"
      key={item.id} to={`/notebooks/${item.id}`}><div className="eyebrow">NOTEBOOK CÁ NHÂN</div>
      <h2>{item.title}</h2><p>{item.description || "Chưa có mô tả"}</p>
      <small>Cập nhật: {new Date(item.updated_at * 1000).toLocaleString("vi-VN")}</small></Link>)}</div>
    {data && <div className="toolbar pagination"><span>{data.total} notebook · Trang {page}</span>
      <button className="refresh-button" disabled={page <= 1} onClick={() => { setData(null); setPage(page - 1); }}>Trước</button>
      <button className="refresh-button" disabled={page * data.page_size >= data.total}
        onClick={() => { setData(null); setPage(page + 1); }}>Sau</button></div>}
  </section>;
}
