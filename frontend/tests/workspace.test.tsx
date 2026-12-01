import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "@/App";

const user = {
  id: "d22a3e1f-37b2-43cf-a4f1-d76695ed72e3", username: "alice", display_name: "Alice",
  role: "user", is_active: true, created_at: 1800000000
};
const item = {
  id: "7db12619-655e-46b2-8c9a-15303393ef62", title: "Research",
  description: "Synthetic", created_at: 1800000000, updated_at: 1800000000
};
const auth = (role = "user") => ({
  user: { ...user, role }, csrf_token: "synthetic-csrf",
  access_expires_at: 1800000900, session_expires_at: 1800604800
});
const page = (items: typeof item[] = []) => ({ items, total: items.length, page: 1, page_size: 12 });

afterEach(() => {
  document.cookie = "da_csrf=; Max-Age=0; path=/";
});

function open(path = "/notebooks") {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
}

describe("stage 2 workspace", () => {
  it("redirects anonymous protected routes to login without showing a signup form", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, { status: 401 })));
    open("/admin/users");
    expect(await screen.findByRole("heading", { name: "Đăng nhập" })).toBeInTheDocument();
    expect(screen.getByText(/Chưa mở đăng ký công khai/)).toBeInTheDocument();
    expect(screen.queryByText("Quản lý tài khoản")).not.toBeInTheDocument();
  });

  it("logs in and displays notebooks without storing credentials in local storage", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/me")) return Response.json({}, { status: 401 });
      if (url.endsWith("/auth/login")) return Response.json(auth());
      return Response.json(page([item]));
    }));
    open("/login");
    await screen.findByRole("heading", { name: "Đăng nhập" });
    fireEvent.change(screen.getByLabelText("Tên đăng nhập"), { target: { value: "alice" } });
    fireEvent.change(screen.getByLabelText("Mật khẩu"), { target: { value: "synthetic-only-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));
    expect(await screen.findByRole("link", { name: /Research/ })).toBeInTheDocument();
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it("creates, opens, renames and deletes a notebook through the real UI actions", async () => {
    let notebook: typeof item | null = null;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("/auth/me")) return Response.json(auth());
      if (url.includes(`/notebooks/${item.id}`)) {
        if (init.method === "DELETE") { notebook = null; return new Response(null, { status: 204 }); }
        if (init.method === "PUT") notebook = { ...item, ...JSON.parse(String(init.body)) };
        return Response.json(notebook);
      }
      if (url.endsWith("/notebooks") && init.method === "POST") {
        const input = JSON.parse(String(init.body));
        expect(input.owner_id).toBeUndefined();
        notebook = { ...item, ...input };
        return Response.json(notebook, { status: 201 });
      }
      return Response.json(page(notebook ? [notebook] : []));
    }));
    open();
    await screen.findByText("Chưa có notebook phù hợp");
    fireEvent.click(screen.getByRole("button", { name: "Tạo notebook" }));
    fireEvent.change(screen.getByLabelText("Tên notebook"), { target: { value: "Research" } });
    fireEvent.change(screen.getByLabelText("Mô tả"), { target: { value: "Synthetic" } });
    fireEvent.click(screen.getByRole("button", { name: "Tạo" }));
    fireEvent.click(await screen.findByRole("link", { name: /Research/ }));
    expect(await screen.findByRole("heading", { name: "Nguồn tài liệu" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /chat/i })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Chỉnh sửa" }));
    fireEvent.change(screen.getByLabelText("Tên notebook"), { target: { value: "Renamed" } });
    fireEvent.click(screen.getByRole("button", { name: "Lưu thay đổi" }));
    await screen.findByRole("heading", { name: "Renamed" });
    fireEvent.click(screen.getByRole("button", { name: "Xóa notebook" }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận xóa" }));
    expect(await screen.findByText("Chưa có notebook phù hợp")).toBeInTheDocument();
  });

  it("does not render the admin screen for an ordinary user", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      Response.json(url.endsWith("/auth/me") ? auth() : page())));
    open("/admin/users");
    expect(await screen.findByRole("heading", { name: "Notebook của tôi" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Quản lý tài khoản" })).not.toBeInTheDocument();
  });

  it("refetches when submitting the same empty search twice", async () => {
    const fetcher = vi.fn(async (url: string) => Response.json(url.endsWith("/auth/me") ? auth() : page()));
    vi.stubGlobal("fetch", fetcher);
    open();
    await screen.findByText("Chưa có notebook phù hợp");
    fireEvent.click(screen.getByRole("button", { name: "Tìm kiếm" }));
    await screen.findByText("Chưa có notebook phù hợp");
    await waitFor(() => expect(fetcher.mock.calls.filter(([url]) => url.includes("/notebooks?"))).toHaveLength(2));
  });

  it("does not pretend to log out when backend revocation fails", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/me")) return Response.json(auth());
      if (url.endsWith("/auth/logout")) return Response.json({}, { status: 503 });
      return Response.json(page());
    }));
    open();
    await screen.findByText("Chưa có notebook phù hợp");
    fireEvent.click(screen.getByRole("button", { name: "Đăng xuất" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Dịch vụ dữ liệu chưa sẵn sàng");
    expect(screen.getByRole("heading", { name: "Notebook của tôi" })).toBeInTheDocument();
  });

  it("returns to login when logout confirms that the session is already invalid", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/me")) return Response.json(auth());
      if (url.endsWith("/auth/logout")) return Response.json({}, { status: 401 });
      return Response.json(page());
    }));
    open();
    await screen.findByText("Chưa có notebook phù hợp");
    fireEvent.click(screen.getByRole("button", { name: "Đăng xuất" }));
    expect(await screen.findByRole("heading", { name: "Đăng nhập" })).toBeInTheDocument();
  });

  it("renders a safe not-found error for an inaccessible notebook", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url.endsWith("/auth/me") ? Response.json(auth()) : Response.json({ secret: "PRIVATE" }, { status: 404 })));
    open(`/notebooks/${item.id}`);
    expect(await screen.findByRole("alert")).toHaveTextContent("Không tìm thấy nội dung");
    expect(screen.queryByText("PRIVATE")).not.toBeInTheDocument();
  });

  it("clears private notebook data when another tab logs out", async () => {
    let receive!: (event: { data: string }) => void;
    vi.stubGlobal("BroadcastChannel", class {
      set onmessage(callback: typeof receive) { receive = callback; }
      postMessage() {}
      close() {}
    });
    let loggedOut = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/me")) return loggedOut
        ? Response.json({}, { status: 401 }) : Response.json(auth());
      return Response.json(page([item]));
    }));
    open();
    await screen.findByRole("link", { name: /Research/ });
    loggedOut = true;
    act(() => receive({ data: "session-changed" }));
    expect(await screen.findByRole("heading", { name: "Đăng nhập" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Research/ })).not.toBeInTheDocument();
  });

  it("does not broadcast anonymous boot-time 401s to other tabs", async () => {
    const broadcast = vi.fn();
    vi.stubGlobal("BroadcastChannel", class {
      onmessage = null;
      postMessage = broadcast;
      close() {}
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, { status: 401 })));
    open("/login");
    await screen.findByRole("heading", { name: "Đăng nhập" });
    expect(broadcast).not.toHaveBeenCalled();
  });

  it("remounts notebook state when another tab switches to another user", async () => {
    let receive!: (event: { data: string }) => void;
    vi.stubGlobal("BroadcastChannel", class {
      set onmessage(callback: typeof receive) { receive = callback; }
      postMessage() {}
      close() {}
    });
    let switched = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/me")) return Response.json(switched
        ? { ...auth(), user: { ...user, id: "caf4cf8f-a82a-4469-b46a-d3b96cec96e2", display_name: "Bob" } }
        : auth());
      return Response.json(page(switched ? [] : [item]));
    }));
    open();
    await screen.findByRole("link", { name: /Research/ });
    switched = true;
    act(() => receive({ data: "session-changed" }));
    expect(await screen.findByText("Chưa có notebook phù hợp")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Research/ })).not.toBeInTheDocument();
    expect(screen.getByText(/Bob ·/)).toBeInTheDocument();
  });
});
