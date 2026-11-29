import { describe, expect, it, vi } from "vitest";
import { fetchSnapshot } from "@/lib/api";

describe("backend dashboard client", () => {
  it("calls the same-origin backend endpoint with a bounded abort signal", async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ invalid: true }));
    vi.stubGlobal("fetch", fetcher);
    await expect(fetchSnapshot(new AbortController().signal)).rejects.toThrow("invalid_system_response");
    expect(fetcher).toHaveBeenCalledWith("/api/v1/system/status", {
      cache: "no-store", signal: expect.any(AbortSignal)
    });
  });

  it("rejects HTTP errors instead of accepting them as healthy", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, { status: 503 })));
    await expect(fetchSnapshot(new AbortController().signal)).rejects.toThrow("system_http_error");
  });

  it("propagates cancellation to the fetch signal", async () => {
    const controller = new AbortController();
    vi.stubGlobal("fetch", vi.fn().mockImplementation(async (_url, init) => {
      expect(init.signal.aborted).toBe(true);
      throw new DOMException("Aborted", "AbortError");
    }));
    controller.abort();
    await expect(fetchSnapshot(controller.signal)).rejects.toThrow("Aborted");
  });
});
