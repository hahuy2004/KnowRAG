import { z } from "zod";

export const userSchema = z.object({
  id: z.string().uuid(), username: z.string(), display_name: z.string(),
  role: z.enum(["user", "admin"]), is_active: z.boolean(), created_at: z.number()
});
export const authSchema = z.object({
  user: userSchema, csrf_token: z.string(),
  access_expires_at: z.number(), session_expires_at: z.number()
});
export const notebookSchema = z.object({
  id: z.string().uuid(), title: z.string(), description: z.string(),
  created_at: z.number(), updated_at: z.number()
});
export const notebookPageSchema = z.object({
  items: z.array(notebookSchema), total: z.number(), page: z.number(), page_size: z.number()
});
export const userPageSchema = z.object({
  items: z.array(userSchema), total: z.number(), page: z.number(), page_size: z.number()
});
export const sessionsSchema = z.object({
  items: z.array(z.object({
    id: z.string().uuid(), created_at: z.number(), expires_at: z.number(), current: z.boolean()
  }))
});
export type User = z.infer<typeof userSchema>;
export type Notebook = z.infer<typeof notebookSchema>;
