import { z } from "zod";

export const liveSchema = z.object({
  service: z.literal("backend"),
  status: z.literal("alive"),
  stage: z.union([z.literal(1), z.literal(2), z.literal(3), z.literal(4)]),
  version: z.string()
});
export const infoSchema = z.object({
  service: z.literal("backend"),
  version: z.string(),
  contract_version: z.string(),
  environment: z.enum(["development", "test"]),
  stage: z.union([z.literal(1), z.literal(2), z.literal(3), z.literal(4)]),
  implementation: z.enum(["foundation_only", "accounts_notebooks", "document_ingestion", "hybrid_retrieval"]),
  authentication_implemented: z.boolean(),
  features: z.array(z.object({
    id: z.string(),
    status: z.enum(["not_implemented", "implemented"]),
    planned_stage: z.number().int().positive()
  }))
});
export const readySchema = z.object({
  service: z.literal("backend"),
  stage: z.union([z.literal(1), z.literal(2), z.literal(3), z.literal(4)]),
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
