import { z } from "zod";

export const liveSchema = z.object({
  service: z.literal("backend"),
  status: z.literal("alive"),
  stage: z.literal(1),
  version: z.string()
});
export const infoSchema = z.object({
  service: z.literal("backend"),
  version: z.string(),
  contract_version: z.string(),
  environment: z.enum(["development", "test"]),
  stage: z.literal(1),
  implementation: z.literal("foundation_only"),
  authentication_implemented: z.literal(false),
  features: z.array(z.object({
    id: z.string(),
    status: z.literal("not_implemented"),
    planned_stage: z.number().int().positive()
  }))
});
export const readySchema = z.object({
  service: z.literal("backend"),
  stage: z.literal(1),
  status: z.enum(["ready", "not_ready"]),
  readiness_scope: z.literal("infrastructure_only"),
  business_features_ready: z.literal(false),
  request_id: z.string(),
  checks: z.array(z.object({
    name: z.string(),
    status: z.enum(["ok", "unavailable", "not_configured"]),
    duration_ms: z.number().nonnegative(),
    error_code: z.string().nullable()
  }))
});

function probeSchema<T extends z.ZodType>(schema: T) {
  return z.discriminatedUnion("available", [
    z.object({ available: z.literal(true), data: schema }),
    z.object({
      available: z.literal(false),
      error: z.enum(["unreachable", "invalid_response", "http_error"])
    })
  ]);
}

export const dashboardSchema = z.object({
  request_id: z.string().uuid(),
  checked_at: z.string().datetime(),
  live: probeSchema(liveSchema),
  info: probeSchema(infoSchema),
  ready: probeSchema(readySchema)
});
export type DashboardSnapshot = z.infer<typeof dashboardSchema>;
