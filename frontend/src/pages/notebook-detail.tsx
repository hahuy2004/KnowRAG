import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, errorMessage, noContent } from "@/lib/http";
import { notebookSchema, type Notebook } from "@/lib/workspace-contracts";
import { SourceManager } from "@/components/source-manager";
import { EvidenceSearch } from "@/components/evidence-search";

export function NotebookDetailPage() {
  const { notebookId } = useParams();
  const navigate = useNavigate();
  const [notebook, setNotebook] = useState<Notebook | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void api(`/notebooks/${notebookId}`, notebookSchema, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setNotebook(value); })
      .catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)); });
    return () => controller.abort();
  }, [notebookId]);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true); setError(null);
    try {
      const value = await api(`/notebooks/${notebookId}`, notebookSchema, {
        method: "PUT", body: JSON.stringify({ title: data.get("title"), description: data.get("description") })
      });
      setNotebook(value); setEditing(false);
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  async function remove() {
    setBusy(true); setError(null);
    try {
      await api(`/notebooks/${notebookId}`, noContent, { method: "DELETE" });
      navigate("/notebooks", { replace: true });
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <section className="workspace-content">
    <Link className="text-link" to="/notebooks">← Notebook của tôi</Link>
    {error && <p role="alert" className="form-error">{error}</p>}
    {!notebook && !error && <p role="status">Đang tải notebook…</p>}
    {notebook && <>
      <div className="section-title"><div><h1>{notebook.title}</h1><p className="muted">{notebook.description}</p></div>
        <div className="toolbar"><button className="refresh-button" onClick={() => setEditing(!editing)}>Chỉnh sửa</button>
          <button className="danger-button" onClick={() => setConfirmDelete(true)}>Xóa notebook</button></div></div>
      {editing && <form className="panel stack-form" onSubmit={event => void save(event)}>
        <label>Tên notebook<input name="title" defaultValue={notebook.title} required maxLength={200} disabled={busy} /></label>
        <label>Mô tả<textarea name="description" defaultValue={notebook.description} maxLength={2000} disabled={busy} /></label>
        <button className="primary-button" disabled={busy}>Lưu thay đổi</button></form>}
      {confirmDelete && <section className="panel" role="alertdialog" aria-labelledby="delete-title">
        <h2 id="delete-title">Xóa notebook này?</h2><p>Notebook sẽ bị xóa khỏi database. Thao tác không có chức năng hoàn tác.</p>
        <div className="toolbar"><button className="danger-button" disabled={busy} onClick={() => void remove()}>Xác nhận xóa</button>
          <button className="refresh-button" disabled={busy} onClick={() => setConfirmDelete(false)}>Hủy</button></div></section>}
      <SourceManager notebookId={notebook.id} />
      <EvidenceSearch key={notebook.id} notebookId={notebook.id} />
      <div className="notebook-shell">
        <section className="panel"><h2>Hội thoại</h2><p className="muted">Chưa có chat AI. Dự kiến stage 5.</p></section>
        <section className="panel"><h2>Dẫn chứng</h2><p className="muted">Chưa có trình xem tài liệu hoặc citation.</p></section>
      </div>
    </>}
  </section>;
}
