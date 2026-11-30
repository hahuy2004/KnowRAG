import { useEffect, useState } from "react";
import type { z } from "zod";
import { useAuth } from "@/auth";
import { api, errorMessage, noContent } from "@/lib/http";
import { sessionsSchema } from "@/lib/workspace-contracts";

export function SessionsPage() {
  const { forget } = useAuth();
  const [data, setData] = useState<z.infer<typeof sessionsSchema> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void api("/auth/sessions", sessionsSchema, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)); });
    return () => controller.abort();
  }, [revision]);
  async function revoke(id: string, current: boolean) {
    setBusy(true); setError(null);
    try {
      await api(`/auth/sessions/${id}`, noContent, { method: "DELETE" });
      if (current) forget();
      else { setData(null); setRevision(value => value + 1); }
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <section className="workspace-content"><h1>Phiên đăng nhập</h1>
    <p className="muted">Tối đa 100 phiên còn hiệu lực gần nhất. Thu hồi phiên có tác dụng tại Backend,
      không chỉ xóa cookie trên trình duyệt.</p>
    {error && <p role="alert" className="form-error">{error}</p>}
    {!data && !error && <p role="status">Đang tải phiên…</p>}
    <ul className="account-list">{data?.items.map(session => <li className="panel" key={session.id}>
      <div><strong>{session.current ? "Phiên hiện tại" : "Phiên khác"}</strong>
        <p className="muted">Tạo: {new Date(session.created_at * 1000).toLocaleString("vi-VN")}<br />
          Hết hạn: {new Date(session.expires_at * 1000).toLocaleString("vi-VN")}</p></div>
      <button className="danger-button" disabled={busy} onClick={() => void revoke(session.id, session.current)}>Thu hồi phiên</button>
    </li>)}</ul>
  </section>;
}
