import { afterEach, describe, expect, it, vi } from "vitest";
import { backendOrigin, readSystemStatus } from "@/lib/backend";

afterEach(() => { vi.unstubAllEnvs(); });

describe("server-side API proxy", () => {
  it("keeps credentials and paths out of the configured origin", () => {
    for (const value of ["http://user:password@localhost", "file:///private", "http://localhost/path"]) {
      vi.stubEnv("BACKEND_URL", value);
      expect(() => backendOrigin()).toThrow("Invalid backend origin");
    }
  });

  it("reports unavailable services without fabricating status or leaking errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("PRIVATE_SECRET")));
    const result = await readSystemStatus();
    expect(result.live).toEqual({ available: false, error: "unreachable" });
    expect(result.ready.available).toBe(false);
    expect(JSON.stringify(result)).not.toContain("PRIVATE_SECRET");
  });

  it("accepts a valid 503 readiness report as a not-ready result", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/health/ready")) {
        return Response.json({
          service: "backend", stage: 1, status: "not_ready",
          readiness_scope: "infrastructure_only", business_features_ready: false,
          request_id: crypto.randomUUID(),
          checks: [{ name: "database", status: "not_configured", duration_ms: 0, error_code: "dependency_disabled" }]
        }, { status: 503 });
      }
      return Response.json({ invalid: true });
    }));
    const result = await readSystemStatus();
    expect(result.ready.available).toBe(true);
    if (result.ready.available) expect(result.ready.data.status).toBe("not_ready");
    expect(result.live).toEqual({ available: false, error: "invalid_response" });
  });

  it("does not follow an HTTP error as a successful probe", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({}, { status: 500 })));
    const result = await readSystemStatus();
    expect(result.live).toEqual({ available: false, error: "http_error" });
  });
});
