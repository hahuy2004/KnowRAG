import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "@/auth";
import { errorMessage } from "@/lib/http";

export function WorkspaceLayout() {
  const { user, logout } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function signOut() {
    setBusy(true); setError(null);
    try { await logout(); }
    catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }
  return <div className="workspace">
    <aside className="sidebar">
      <NavLink className="brand" to="/notebooks"><span className="brand-mark">A</span>
        <span>Trợ lý tài liệu <small>PERSONAL WORKSPACE</small></span></NavLink>
      <div className="sidebar-section">KHÔNG GIAN CÁ NHÂN</div>
      <nav aria-label="Điều hướng ứng dụng">
        <NavLink className="nav-item" to="/notebooks">Notebook của tôi</NavLink>
        <NavLink className="nav-item" to="/sessions">Phiên đăng nhập</NavLink>
        {user?.role === "admin" && <NavLink className="nav-item" to="/admin/users">Quản lý tài khoản</NavLink>}
        <NavLink className="nav-item" to="/system">Kiểm tra hệ thống</NavLink>
      </nav>
      <div className="sidebar-note"><strong>Stage 4</strong>
        <p>Upload và tìm đoạn liên quan trong tài liệu riêng khi đã cấu hình model/index local. Chưa có chat AI.</p></div>
    </aside>
    <main>
      <header className="topbar"><span>{user?.display_name} · {user?.role === "admin" ? "Quản trị viên" : "Người dùng"}</span>
        <button className="refresh-button" onClick={() => void signOut()} disabled={busy}>
          {busy ? "Đang đăng xuất…" : "Đăng xuất"}</button></header>
      {error && <p className="form-error" role="alert">{error}</p>}
      <Outlet key={user?.id} />
    </main>
  </div>;
}
