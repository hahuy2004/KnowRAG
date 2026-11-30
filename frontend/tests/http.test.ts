import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { api, ApiError, SessionChangedError, markSessionChanged, noContent } from "@/lib/http";

afterEach(() => { document.cookie = "da_csrf=; Max-Age=0; path=/"; });
const auth = {
  user: { id: "d22a3e1f-37b2-43cf-a4f1-d76695ed72e3", username: "alice", display_name: "Alice",
    role: "user", is_active: true, created_at: 1 },
  csrf_token: "synthetic", access_expires_at: 9, session_expires_at: 99
};

describe("authenticated same-origin API client", () => {
  it("sends cookie credentials and CSRF on writes and accepts 204", async () => {
    document.cookie = "da_csrf=synthetic; path=/";
    const fetcher = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetcher);
    await api("/notebooks/id", noContent, { method: "DELETE" });
    const [, init] = fetcher.mock.calls[0];
    expect(init.credentials).toBe("same-origin");
    expect(init.headers.get("X-CSRF-Token")).toBe("synthetic");
  });

  it("refreshes once for simultaneous expired requests, then retries each", async () => {
    document.cookie = "da_csrf=synthetic; path=/";
    let rotated = false;
    let rotations = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/refresh")) { rotations++; rotated = true; return Response.json(auth); }
      if (url.endsWith("/auth/me")) return Response.json({}, { status: 401 });
      return rotated ? Response.json({ ok: true }) : Response.json({}, { status: 401 });
    }));
    const schema = z.object({ ok: z.boolean() });
    const result = await Promise.all([api("/notebooks", schema), api("/notebooks", schema)]);
    expect(rotations).toBe(1);
    expect(result).toEqual([{ ok: true }, { ok: true }]);
  });

  it("does not retry a failed login or disclose raw backend error details", async () => {
    const fetcher = vi.fn().mockResolvedValue(Response.json({ secret: "PRIVATE" }, { status: 401 }));
    vi.stubGlobal("fetch", fetcher);
    await expect(api("/auth/login", z.unknown(), { method: "POST" }, false)).rejects.toBeInstanceOf(ApiError);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("discards an old response after the account/session boundary changes", async () => {
    let complete!: (response: Response) => void;
    vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(resolve => { complete = resolve; })));
    const result = api("/notebooks", z.object({ private: z.string() }));
    markSessionChanged();
    complete(Response.json({ private: "old-account-data" }));
    await expect(result).rejects.toBeInstanceOf(SessionChangedError);
  });

  it("does not refresh or expire a new session because an old request returned 401 late", async () => {
    let complete!: (response: Response) => void;
    document.cookie = "da_csrf=synthetic; path=/";
    const fetcher = vi.fn(() => new Promise<Response>(resolve => { complete = resolve; }));
    vi.stubGlobal("fetch", fetcher);
    const expired = vi.fn();
    window.addEventListener("session-expired", expired);
    try {
      const result = api("/notebooks", z.unknown());
      markSessionChanged();
      complete(Response.json({}, { status: 401 }));
      await expect(result).rejects.toBeInstanceOf(SessionChangedError);
      expect(fetcher).toHaveBeenCalledTimes(1);
      expect(expired).not.toHaveBeenCalled();
    } finally { window.removeEventListener("session-expired", expired); }
  });

  it("does not rotate a refresh token for an already cancelled request", async () => {
    document.cookie = "da_csrf=synthetic; path=/";
    const controller = new AbortController();
    const fetcher = vi.fn().mockResolvedValue(Response.json({}, { status: 401 }));
    vi.stubGlobal("fetch", fetcher);
    const result = api("/notebooks", z.unknown(), { signal: controller.signal });
    controller.abort();
    await expect(result).rejects.toThrow("Aborted");
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("handles a malformed CSRF cookie without a URI decoding crash", async () => {
    document.cookie = "da_csrf=%E0%A4%A; path=/";
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, { status: 401 })));
    await expect(api("/notebooks", z.unknown())).rejects.toBeInstanceOf(ApiError);
  });

  it("serializes login, logout and refresh under the same browser lock", async () => {
    const request = vi.fn(async (_name: string, action: () => Promise<unknown>) => await action());
    vi.stubGlobal("navigator", { locks: { request } });
    document.cookie = "da_csrf=synthetic; path=/";
    let rotated = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/login")) return Response.json(auth);
      if (url.endsWith("/auth/logout")) return new Response(null, { status: 204 });
      if (url.endsWith("/auth/me")) return Response.json({}, { status: 401 });
      if (url.endsWith("/auth/refresh")) { rotated = true; return Response.json(auth); }
      return rotated ? Response.json({ ok: true }) : Response.json({}, { status: 401 });
    }));
    await api("/auth/login", z.unknown(), { method: "POST" }, false);
    await api("/notebooks", z.object({ ok: z.boolean() }));
    await api("/auth/logout", noContent, { method: "POST" }, false);
    expect(request).toHaveBeenCalledTimes(3);
    expect(request.mock.calls.every(([name]) => name === "document-assistant-auth")).toBe(true);
  });
});
