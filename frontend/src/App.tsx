import { Link, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "@/auth";
import { SystemDashboard } from "@/components/system-dashboard";
import { WorkspaceLayout } from "@/components/workspace-layout";
import { AdminUsersPage } from "@/pages/admin-users";
import { LoginPage } from "@/pages/login";
import { NotebookDetailPage } from "@/pages/notebook-detail";
import { NotebooksPage } from "@/pages/notebooks";
import { SessionsPage } from "@/pages/sessions";

function Protected({ admin = false }: { admin?: boolean }) {
  const { user, ready } = useAuth();
  if (!ready) return <p role="status" className="loading-page">Đang kiểm tra phiên đăng nhập…</p>;
  if (!user) return <Navigate to="/login" replace />;
  if (admin && user.role !== "admin") return <Navigate to="/notebooks" replace />;
  return <Outlet />;
}

function DetailRoute() {
  const location = useLocation();
  return <NotebookDetailPage key={location.pathname} />;
}

export function App() {
  return <AuthProvider><Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route path="/system" element={<><Link className="system-back text-link" to="/notebooks">← Về ứng dụng</Link><SystemDashboard /></>} />
    <Route element={<Protected />}>
      <Route element={<WorkspaceLayout />}>
        <Route path="/notebooks" element={<NotebooksPage />} />
        <Route path="/notebooks/:notebookId" element={<DetailRoute />} />
        <Route path="/sessions" element={<SessionsPage />} />
        <Route element={<Protected admin />}>
          <Route path="/admin/users" element={<AdminUsersPage />} />
        </Route>
      </Route>
    </Route>
    <Route path="*" element={<Navigate to="/notebooks" replace />} />
  </Routes></AuthProvider>;
}
