import { z } from "zod";
import { authSchema } from "./workspace-contracts";

const messages: Record<number, string> = {
  401: "Phiên đăng nhập đã hết hạn hoặc thông tin đăng nhập không đúng.",
  403: "Bạn không có quyền thực hiện hoặc kiểm tra bảo mật chưa hợp lệ.",
  404: "Không tìm thấy nội dung hoặc bạn không có quyền truy cập.",
  409: "Tên đăng nhập đã được sử dụng.",
  422: "Dữ liệu chưa hợp lệ. Vui lòng kiểm tra các trường nhập.",
  429: "Đã thử đăng nhập quá nhiều lần. Vui lòng đợi 5 phút.",
  503: "Database chưa sẵn sàng. Kiểm tra cấu hình và migration của Backend."
};

export class ApiError extends Error {
  constructor(public status: number) {
    super(messages[status] ?? "Không thể xử lý yêu cầu. Vui lòng thử lại.");
  }
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Không kết nối được hoặc dữ liệu trả về chưa hợp lệ.";
}

function csrf(): string {
  const cookie = document.cookie.split("; ").find(value => value.startsWith("da_csrf="));
  try { return cookie ? decodeURIComponent(cookie.slice("da_csrf=".length)) : ""; }
  catch { return ""; }
}

export class SessionChangedError extends Error {}
let authEpoch = 0;
export function markSessionChanged() { authEpoch++; }
function checkEpoch(epoch: number) {
  if (epoch !== authEpoch) throw new SessionChangedError("Session changed while request was in progress");
}

let authQueue: Promise<unknown> = Promise.resolve();
export async function withSessionLock<T>(action: () => Promise<T>): Promise<T> {
  if ("locks" in navigator) return await navigator.locks.request("document-assistant-auth", action);
  const result = authQueue.then(action, action);
  authQueue = result.then(() => undefined, () => undefined);
  return await result;
}

async function raw(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes(init.method ?? "GET")) headers.set("X-CSRF-Token", csrf());
  const signals = [AbortSignal.timeout(12_000)];
  if (init.signal) signals.push(init.signal);
  return fetch("/api/v1" + path, {
    ...init, credentials: "same-origin", cache: "no-store", headers,
    signal: AbortSignal.any(signals)
  });
}

let refreshing: { epoch: number; promise: Promise<void> } | null = null;
async function refreshAccess(epoch: number): Promise<void> {
  checkEpoch(epoch);
  if (!csrf()) throw new ApiError(401);
  if (!refreshing || refreshing.epoch !== epoch) {
    const rotate = async () => {
      checkEpoch(epoch);
      // Another tab may already have rotated while this tab waited for the lock.
      const check = await raw("/auth/me");
      checkEpoch(epoch);
      if (check.ok) { authSchema.parse(await check.json()); return; }
      if (check.status !== 401) throw new ApiError(check.status);
      const response = await raw("/auth/refresh", { method: "POST" });
      checkEpoch(epoch);
      if (!response.ok) throw new ApiError(response.status);
      authSchema.parse(await response.json());
    };
    // A per-tab promise plus Web Locks prevents accidental refresh replay across tabs.
    const promise = withSessionLock(rotate).finally(() => {
      if (refreshing?.promise === promise) refreshing = null;
    });
    refreshing = { epoch, promise };
  }
  await refreshing.promise;
}

export async function api<T>(
  path: string, schema: z.ZodType<T>, init: RequestInit = {}, retry = true
): Promise<T> {
  const epoch = authEpoch;
  const send = () => { checkEpoch(epoch); return raw(path, init); };
  let response = await (["/auth/login", "/auth/logout"].includes(path) ? withSessionLock(send) : send());
  checkEpoch(epoch);
  if (init.signal?.aborted) throw new DOMException("Aborted", "AbortError");
  if (response.status === 401 && retry) {
    try {
      await refreshAccess(epoch);
      checkEpoch(epoch);
      if (init.signal?.aborted) throw new DOMException("Aborted", "AbortError");
      response = await raw(path, init);
      checkEpoch(epoch);
    } catch (error) {
      if (epoch === authEpoch && error instanceof ApiError && error.status === 401) {
        window.dispatchEvent(new Event("session-expired"));
      }
      throw error;
    }
  }
  if (!response.ok) {
    if (response.status === 401 && retry) window.dispatchEvent(new Event("session-expired"));
    throw new ApiError(response.status);
  }
  const data: unknown = response.status === 204 ? undefined : await response.json();
  checkEpoch(epoch);
  return schema.parse(data);
}

export const noContent = z.undefined();
