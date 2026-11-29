import { randomUUID } from "node:crypto";
import { z } from "zod";
import { infoSchema, liveSchema, readySchema } from "@/lib/contracts";

type Probe<T> =
  | { available: true; data: T }
  | { available: false; error: "unreachable" | "invalid_response" | "http_error" };

export function backendOrigin(): string {
  const origin = new URL(process.env.BACKEND_URL ?? "http://127.0.0.1:8000");
  if (
    !["http:", "https:"].includes(origin.protocol) ||
    origin.username || origin.password || origin.search || origin.hash ||
    origin.pathname !== "/"
  ) throw new Error("Invalid backend origin");
  return origin.origin;
}

async function probe<T>(
  origin: string, path: string, schema: z.ZodType<T>, requestId: string, allow503 = false
): Promise<Probe<T>> {
  try {
    const response = await fetch(origin + path, {
      cache: "no-store",
      redirect: "error",
      headers: { "X-Request-ID": requestId },
      signal: AbortSignal.timeout(3_000)
    });
    if (!response.ok && !(allow503 && response.status === 503)) {
      return { available: false, error: "http_error" };
    }
    let body: unknown;
    try { body = await response.json(); }
    catch { return { available: false, error: "invalid_response" }; }
    const parsed = schema.safeParse(body);
    return parsed.success
      ? { available: true, data: parsed.data }
      : { available: false, error: "invalid_response" };
  } catch {
    // Never relay exception messages: they can expose internal URLs or credentials.
    return { available: false, error: "unreachable" };
  }
}

export async function readSystemStatus() {
  const requestId = randomUUID();
  const origin = backendOrigin();
  const [live, info, ready] = await Promise.all([
    probe(origin, "/health/live", liveSchema, requestId),
    probe(origin, "/api/v1/system/info", infoSchema, requestId),
    probe(origin, "/health/ready", readySchema, requestId, true)
  ]);
  return { request_id: requestId, checked_at: new Date().toISOString(), live, info, ready };
}
