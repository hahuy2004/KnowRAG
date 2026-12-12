import { useEffect, useRef, useState, type FormEvent } from "react";
import type { z } from "zod";
import { api, errorMessage } from "@/lib/http";
import { indexPageSchema, indexReadSchema, searchReadSchema } from "@/lib/retrieval-contracts";

const labels: Record<string, string> = {
  not_indexed: "Chưa index", queued: "Chờ index", indexing: "Đang index",
  ready: "Tìm kiếm được", degraded: "Chỉ từ khóa", failed: "Index lỗi", deleted: "Đã xóa"
};
const warnings: Record<string, string> = {
  some_sources_not_indexed: "Một số nguồn chưa index xong nên chưa có trong kết quả.",
  some_sources_lexical_only: "Một số nguồn chỉ có tìm từ khóa, chưa có embedding.",
  query_embedding_unavailable: "Model tạm thời không sẵn sàng; đang dùng tìm từ khóa.",
  text_budget_reached: "Đã chạm giới hạn độ dài dẫn chứng."
};

export function EvidenceSearch({ notebookId }: { notebookId: string }) {
  const base = `/notebooks/${notebookId}/search`;
  const [sources, setSources] = useState<z.infer<typeof indexPageSchema> | null>(null);
  const [selected, setSelected] = useState<string[] | null>(null);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"bm25" | "dense" | "hybrid">("hybrid");
  const [topK, setTopK] = useState(5);
  const [expand, setExpand] = useState(true);
  const [result, setResult] = useState<z.infer<typeof searchReadSchema> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const value = await api(`${base}/sources`, indexPageSchema, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setSources(value);
        setSelected(previous => previous === null ? null :
          previous.filter(id => value.items.some(item => item.source_id === id)));
        // Deletion/reindex invalidates evidence that may still be displayed locally.
        setResult(previous => previous && previous.results.every(hit =>
          value.items.some(item => item.source_id === hit.source_id && ["ready", "degraded"].includes(item.status)
            && item.build_id !== null && hit.unit_id.startsWith(item.build_id + "-"))
        ) ? previous : null);
        timer = setTimeout(() => void load(), 5000);
      } catch (error) { if (!controller.signal.aborted) setError(errorMessage(error)); }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [base, revision]);
  useEffect(() => () => pending.current?.abort(), []);
  function invalidate() { pending.current?.abort(); setBusy(false); setResult(null); setError(null); }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    invalidate();
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    try {
      const value = await api(base, searchReadSchema, {
        method: "POST", signal: controller.signal,
        body: JSON.stringify({ query, mode, top_k: topK, expand, source_ids: selected })
      });
      if (!controller.signal.aborted) setResult(value);
    } catch (error) { if (!controller.signal.aborted) setError(errorMessage(error)); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function reindex(sourceId: string) {
    invalidate(); setBusy(true);
    const controller = new AbortController();
    pending.current = controller;
    try {
      await api(`${base}/sources/${sourceId}/reindex`, indexReadSchema, { method: "POST", signal: controller.signal });
      if (!controller.signal.aborted) setRevision(value => value + 1);
    } catch (error) { if (!controller.signal.aborted) setError(errorMessage(error)); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <section className="panel evidence-search" aria-label="Tìm dẫn chứng">
    <h2>Tìm nội dung trong tài liệu</h2>
    <p className="muted">Tìm đoạn liên quan, chưa tạo câu trả lời AI. Chỉ tìm trong nguồn riêng của notebook này.</p>
    {error && <p role="alert" className="form-error">{error}</p>}
    <button className="refresh-button" onClick={() => { invalidate(); setRevision(value => value + 1); }}>Làm mới trạng thái index</button>
    {sources && <>
      <details>
        <summary>Nguồn tìm kiếm ({selected === null ? "tất cả" : selected.length})</summary>
        <div className="toolbar">
          <button className="refresh-button" onClick={() => { invalidate(); setSelected(null); }}>Tất cả nguồn</button>
          <button className="refresh-button" onClick={() => { invalidate(); setSelected([]); }}>Bỏ chọn tất cả</button>
        </div>
        {sources.items.length === 0 && <p>Chưa có tài liệu. Hãy upload ở phần trên.</p>}
        {sources.items.map(item => <div className="search-source" key={item.source_id}>
          <label><input type="checkbox" checked={selected === null || selected.includes(item.source_id)}
            onChange={event => {
              invalidate();
              const current = selected ?? sources.items.map(source => source.source_id);
              setSelected(event.target.checked ? [...current, item.source_id] : current.filter(id => id !== item.source_id));
            }} />{item.title} — {labels[item.status]}
          </label>
          {item.status === "indexing" && <small>{item.cursor}/{item.total_units} đoạn nhỏ</small>}
          {item.error_code && <small> · {item.error_code}</small>}
          {item.ingestion_status === "ready" && !["queued", "indexing"].includes(item.status) &&
            <button className="refresh-button" disabled={busy} onClick={() => void reindex(item.source_id)}>Index lại {item.title}</button>}
        </div>)}
      </details>
      <form className="stack-form" onSubmit={event => void submit(event)}>
        <label>Câu hỏi tìm kiếm<textarea required maxLength={1000} value={query}
          onChange={event => { invalidate(); setQuery(event.target.value); }} /></label>
        <div className="toolbar">
          <label>Chế độ<select value={mode} onChange={event => { invalidate(); setMode(event.target.value as typeof mode); }}>
            <option value="hybrid">Kết hợp (RRF)</option><option value="bm25">Từ khóa (BM25)</option><option value="dense">Ngữ nghĩa (dense)</option>
          </select></label>
          <label>Số kết quả<input type="number" min={1} max={20} value={topK}
            onChange={event => { invalidate(); setTopK(Math.min(20, Math.max(1, Number(event.target.value) || 1))); }} /></label>
          <label><input type="checkbox" checked={expand}
            onChange={event => { invalidate(); setExpand(event.target.checked); }} />Thêm đoạn lân cận</label>
        </div>
        <div className="toolbar">
          <button className="primary-button" disabled={busy || !query.trim()}>Tìm dẫn chứng</button>
          {busy && <button type="button" className="refresh-button" onClick={invalidate}>Dừng chờ</button>}
        </div>
      </form>
      <small className="muted">Model: {sources.model} · embedding space: {sources.space_id}</small>
    </>}
    {busy && <p role="status">Đang thực hiện…</p>}
    {result && <section aria-label="Kết quả tìm kiếm">
      <p>{result.results.length} kết quả · {result.used_mode} · {result.elapsed_ms} ms · {result.indexed_sources}/{result.selected_sources} nguồn đã index</p>
      {result.degraded && <p role="status">Chế độ suy giảm: không đủ embedding cho toàn bộ phạm vi.</p>}
      {result.warnings.map(code => <p className="muted" key={code}>{warnings[code] ?? code}</p>)}
      {result.results.length === 0 && <p>Không có đoạn phù hợp trong phạm vi đã chọn.</p>}
      {result.results.map(hit => <article className="source-excerpt" key={hit.unit_id}>
        <h3>{hit.title}</h3>
        <small>{hit.filename} · {hit.page ? `Trang ${hit.page}` : "Văn bản"} · {hit.section ?? "Không có tiêu đề mục"}</small>
        <pre>{hit.text}</pre>
        <details><summary>Thông tin kiểm tra</summary>
          <p>Version: {hit.version_id} · chunk: {hit.chunk_id}</p>
          <p>Vị trí ký tự: {hit.char_start}–{hit.char_end} · RRF: {hit.score.toFixed(5)} · BM25 rank: {hit.lexical_rank ?? "—"} · dense rank: {hit.dense_rank ?? "—"}</p>
          {hit.context.map(context => <pre key={context.chunk_id}>{context.text}</pre>)}
        </details>
      </article>)}
    </section>}
  </section>;
}
