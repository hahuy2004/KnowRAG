import { dashboardSchema, type DashboardSnapshot } from "./contracts";

export async function fetchSnapshot(signal: AbortSignal): Promise<DashboardSnapshot> {
  const response = await fetch("/api/v1/system/status", {
    cache: "no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(12_000)])
  });
  if (!response.ok) throw new Error("system_http_error");
  const parsed = dashboardSchema.safeParse(await response.json());
  if (!parsed.success) throw new Error("invalid_system_response");
  return parsed.data;
}
