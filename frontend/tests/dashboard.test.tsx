import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SystemDashboard } from "@/components/system-dashboard";

function syntheticSnapshot() {
  return {
    request_id: "a6a2cef1-b86a-45cd-82f3-bc04a366e6d0",
    checked_at: "2026-11-29T00:00:00Z",
    live: { available: true, data: { service: "backend", status: "alive", stage: 1, version: "0.1.0" } },
    info: { available: true, data: {
      service: "backend", stage: 1, version: "0.1.0", contract_version: "0.1.0",
      environment: "test", implementation: "foundation_only", authentication_implemented: false,
      features: [{ id: "authentication", status: "not_implemented", planned_stage: 2 }]
    } },
    ready: { available: true, data: {
      service: "backend", stage: 1, status: "not_ready", readiness_scope: "infrastructure_only",
      business_features_ready: false, request_id: "synthetic",
      checks: [{ name: "database", status: "not_configured", duration_ms: 0, error_code: "dependency_disabled" }]
    } }
  };
}

describe("foundation dashboard", () => {
  it("renders actual probe states and explicitly labels unimplemented business features", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(syntheticSnapshot())));
    render(<SystemDashboard />);
    expect(await screen.findByText("Chưa bật kiểm tra")).toBeInTheDocument();
    expect(screen.getByText("Chưa sẵn sàng")).toBeInTheDocument();
    expect(screen.getByText("Tài khoản & đăng nhập")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /upload|đăng nhập/i })).not.toBeInTheDocument();
  });

  it("can refresh status after the first request", async () => {
    const fetcher = vi.fn().mockImplementation(async () => Response.json(syntheticSnapshot()));
    vi.stubGlobal("fetch", fetcher);
    render(<SystemDashboard />);
    await screen.findByText("Chưa bật kiểm tra");
    fireEvent.click(screen.getByRole("button", { name: /Kiểm tra lại/i }));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
  });

  it("aborts the initial request when the dashboard unmounts", () => {
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url, init: RequestInit) => {
      const signal = init.signal as AbortSignal;
      signals.push(signal);
      return new Promise<Response>((_resolve, reject) => {
        signal.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
      });
    }));
    const { unmount } = render(<SystemDashboard />);
    expect(signals[0].aborted).toBe(false);
    unmount();
    expect(signals[0].aborted).toBe(true);
  });

  it("aborts the latest refresh request when the dashboard unmounts", async () => {
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url, init: RequestInit) => {
      const signal = init.signal as AbortSignal;
      signals.push(signal);
      if (signals.length === 1) return Promise.resolve(Response.json(syntheticSnapshot()));
      return new Promise<Response>((_resolve, reject) => {
        signal.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
      });
    }));
    const { unmount } = render(<SystemDashboard />);
    await screen.findByText("Chưa bật kiểm tra");
    fireEvent.click(screen.getByRole("button", { name: /Kiểm tra lại/i }));
    expect(signals).toHaveLength(2);
    expect(signals[1].aborted).toBe(false);
    unmount();
    expect(signals[1].aborted).toBe(true);
  });

  it("does not show healthy infrastructure when the backend is unreachable", async () => {
    const body = syntheticSnapshot();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({
      request_id: body.request_id, checked_at: body.checked_at,
      live: { available: false, error: "unreachable" },
      info: { available: false, error: "unreachable" },
      ready: { available: false, error: "unreachable" }
    })));
    render(<SystemDashboard />);
    expect(await screen.findByText("Chưa kết nối")).toBeInTheDocument();
    expect(screen.getByText("Chưa có báo cáo kết nối")).toBeInTheDocument();
    expect(screen.queryByText("Đã sẵn sàng")).not.toBeInTheDocument();
  });

  it("shows a safe error when the backend status request fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("PRIVATE_SECRET")));
    render(<SystemDashboard />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Không đọc được trạng thái");
    expect(screen.queryByText("PRIVATE_SECRET")).not.toBeInTheDocument();
  });
});
