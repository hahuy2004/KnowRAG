import { z } from "zod";

export const sourceSchema = z.object({
  id: z.string().uuid(), notebook_id: z.string().uuid(),
  title: z.string(), filename: z.string(), kind: z.enum(["pdf", "txt", "md"]),
  version_id: z.string().uuid(), version_number: z.number().int().positive(),
  sha256: z.string(), size_bytes: z.number().int().nonnegative(), created_at: z.number().int(),
  job_id: z.string().uuid(), status: z.enum(["queued", "processing", "ready", "failed", "cancelled"]),
  stage: z.string(), progress: z.number().min(0).max(100), attempts: z.number().int(),
  error_code: z.string().nullable(), updated_at: z.number().int()
});
export type Source = z.infer<typeof sourceSchema>;
export const sourcePageSchema = z.object({
  items: z.array(sourceSchema), total: z.number().int(), page: z.number().int(), page_size: z.number().int()
});
export const uploadSchema = z.object({ items: z.array(sourceSchema), replayed: z.boolean() });
export const chunkPageSchema = z.object({
  source_id: z.string().uuid(), version_id: z.string().uuid(),
  items: z.array(z.object({
    id: z.string().uuid(), version_id: z.string().uuid(), ordinal: z.number().int(),
    element_id: z.string(), section: z.string().nullable(), page: z.number().int().nullable(),
    bbox: z.array(z.number()).nullable(), text: z.string(), lexical_tokens: z.number().int()
  })), total: z.number().int(), page: z.number().int(), page_size: z.number().int()
});
export const documentPageSchema = z.object({
  source_id: z.string().uuid(), version_id: z.string().uuid(), parser_version: z.string(), tokenizer: z.string(),
  items: z.array(z.object({
    id: z.string(), type: z.string(), text: z.string(), page: z.number().int().nullable(),
    bbox: z.array(z.number()).nullable(), line_start: z.number().int().nullable(), section: z.string().nullable()
  })), total: z.number().int(), page: z.number().int(), page_size: z.number().int()
});
