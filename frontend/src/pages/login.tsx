import { useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { useAuth } from "@/auth";
import { errorMessage } from "@/lib/http";

export function LoginPage() {
  const { user, ready, login, bootError } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!ready) return <p className="loading-page" role="status">Đang kiểm tra phiên đăng nhập…</p>;
  if (user) return <Navigate to="/notebooks" replace />;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true); setError(null);
    try {
      await login(String(data.get("username")), String(data.get("password")));
      form.reset();
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <div className="login-screen"><section className="panel login-card">
    <div className="eyebrow">PERSONAL KNOWLEDGE WORKSPACE · STAGE 2</div>
    <h1>Đăng nhập</h1>
    <p className="muted">Dùng tài khoản do quản trị viên cấp. Chưa mở đăng ký công khai.</p>
    {(error || bootError) && <p role="alert" className="form-error">{error ?? bootError}</p>}
    <form onSubmit={event => void submit(event)} className="stack-form">
      <label>Tên đăng nhập<input name="username" autoComplete="username" required minLength={3}
        maxLength={64} pattern="[a-zA-Z0-9_.\-]+" disabled={busy} /></label>
      <label>Mật khẩu<input name="password" type="password" autoComplete="current-password"
        required maxLength={128} disabled={busy} /></label>
      <button className="primary-button" disabled={busy}>{busy ? "Đang đăng nhập…" : "Đăng nhập"}</button>
    </form>
    <p className="muted">Stage 4 có upload và tìm kiếm nội dung sau khi cấu hình hạ tầng/model local. Chưa có chat AI.</p>
    <Link className="text-link" to="/system">Xem trạng thái hệ thống</Link>
  </section></div>;
}
