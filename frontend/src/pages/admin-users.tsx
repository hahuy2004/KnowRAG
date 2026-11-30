import { useEffect, useState, type FormEvent } from "react";
import type { z } from "zod";
import { api, errorMessage } from "@/lib/http";
import { userPageSchema, userSchema, type User } from "@/lib/workspace-contracts";

export function AdminUsersPage() {
  const [data, setData] = useState<z.infer<typeof userPageSchema> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void api(`/admin/users?page=${page}&page_size=20`, userPageSchema, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)); });
    return () => controller.abort();
  }, [page, revision]);
  function reload() { setData(null); setError(null); setRevision(value => value + 1); }
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true); setError(null);
    try {
      await api("/admin/users", userSchema, { method: "POST", body: JSON.stringify({
        username: values.get("username"), display_name: values.get("display_name"), password: values.get("password")
      }) });
      form.reset(); setPage(1); reload();
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  async function toggle(user: User) {
    setBusy(true); setError(null);
    try {
      await api(`/admin/users/${user.id}`, userSchema, { method: "PATCH",
        body: JSON.stringify({ is_active: !user.is_active }) });
      reload();
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <section className="workspace-content">
    <h1>Quản lý tài khoản</h1>
    <p className="muted">Admin cấp tài khoản, không có quyền đọc notebook riêng của người khác.
      Khóa tài khoản sẽ thu hồi các phiên đăng nhập của tài khoản đó.</p>
    {error && <p role="alert" className="form-error">{error}</p>}
    <form className="panel stack-form" onSubmit={event => void create(event)}>
      <h2>Tạo người dùng</h2>
      <label>Tên đăng nhập<input name="username" required minLength={3} maxLength={64}
        pattern="[a-zA-Z0-9_.\-]+" autoComplete="off" disabled={busy} /></label>
      <label>Tên hiển thị<input name="display_name" required maxLength={120} disabled={busy} /></label>
      <label>Mật khẩu ban đầu<input name="password" type="password" required minLength={12}
        maxLength={128} autoComplete="new-password" disabled={busy} /></label>
      <p className="muted">Mật khẩu 12–128 ký tự. Chuyển mật khẩu cho người dùng bằng kênh riêng an toàn.
        Stage 2 chưa có email mời hoặc tự đổi/quên mật khẩu.</p>
      <button className="primary-button" disabled={busy}>Tạo tài khoản</button>
    </form>
    {!data && !error && <p role="status">Đang tải tài khoản…</p>}
    <ul className="account-list">{data?.items.map(user => <li className="panel" key={user.id}>
      <div><strong>{user.display_name}</strong><p className="muted">{user.username} · {user.role} · {user.is_active ? "Đang hoạt động" : "Đã khóa"}</p></div>
      {user.role !== "admin" && <button className={user.is_active ? "danger-button" : "refresh-button"} disabled={busy}
        onClick={() => void toggle(user)}>{user.is_active ? "Khóa tài khoản" : "Mở khóa"}</button>}
    </li>)}</ul>
    {data && <div className="toolbar pagination"><span>{data.total} tài khoản · Trang {page}</span>
      <button className="refresh-button" disabled={page <= 1} onClick={() => { setData(null); setPage(page - 1); }}>Trước</button>
      <button className="refresh-button" disabled={page * data.page_size >= data.total}
        onClick={() => { setData(null); setPage(page + 1); }}>Sau</button></div>}
  </section>;
}
