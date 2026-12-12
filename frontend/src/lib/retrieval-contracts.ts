import { z } from "zod";

export const indexReadSchema = z.object({
  source_id: z.string().uuid(), version_id: z.string().uuid(), title: z.string(),
  ingestion_status: z.string(),
  status: z.enum(["not_indexed", "queued", "indexing", "ready", "degraded", "failed", "deleted"]),
  cursor: z.number().int().nonnegative(), total_units: z.number().int().nonnegative(),
  error_code: z.string().nullable(), build_id: z.string().uuid().nullable()
});
export const indexPageSchema = z.object({
  space_id: z.string(), model: z.string(), items: z.array(indexReadSchema)
});
const contextSchema = z.object({
  chunk_id: z.string().uuid(), text: z.string(), page: z.number().int().nullable(),
  bbox: z.array(z.number()).nullable()
});
export const searchReadSchema = z.object({
  requested_mode: z.enum(["bm25", "dense", "hybrid"]), used_mode: z.enum(["bm25", "dense", "hybrid"]),
  space_id: z.string(), selected_sources: z.number().int(), indexed_sources: z.number().int(),
  degraded: z.boolean(), warnings: z.array(z.string()), elapsed_ms: z.number(),
  results: z.array(z.object({
    unit_id: z.string(), source_id: z.string().uuid(), version_id: z.string().uuid(),
    chunk_id: z.string().uuid(), title: z.string(), filename: z.string(), text: z.string(),
    char_start: z.number().int(), char_end: z.number().int(), page: z.number().int().nullable(),
    bbox: z.array(z.number()).nullable(), section: z.string().nullable(), score: z.number(),
    lexical_rank: z.number().int().nullable(), dense_rank: z.number().int().nullable(),
    context: z.array(contextSchema)
  }))
});
