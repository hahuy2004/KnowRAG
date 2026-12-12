import { z } from "zod";
import { authSchema } from "./workspace-contracts";

const messages: Record<number, string> = {
  401: "Phiên đăng nhập đã hết hạn hoặc thông tin đăng nhập không đúng.",
  403: "Bạn không có quyền thực hiện hoặc kiểm tra bảo mật chưa hợp lệ.",
  404: "Không tìm thấy nội dung hoặc bạn không có quyền truy cập.",
  409: "Tên đăng nhập đã được sử dụng.",
  410: "Lần upload này đã bị xóa. Hãy chọn file lại để tạo lần upload mới.",
  413: "File hoặc tổng dung lượng upload vượt giới hạn cho phép.",
  415: "Chỉ hỗ trợ PDF có chữ, TXT và Markdown.",
  422: "Dữ liệu chưa hợp lệ. Vui lòng kiểm tra các trường nhập.",
  429: "Đã thử đăng nhập quá nhiều lần. Vui lòng đợi 5 phút.",
  503: "Dịch vụ dữ liệu chưa sẵn sàng. Kiểm tra database, kho file và cấu hình Backend."
};
const codes: Record<string, string> = {
  retrieval_not_configured: "Chưa bật tìm kiếm tài liệu. Xem hướng dẫn thiết lập stage 4.",
  embedding_revision_required: "Cần cấu hình digest model local trước khi bật tìm kiếm.",
  embedding_revision_mismatch: "Model local không khớp embedding space. Kiểm tra cấu hình và index lại.",
  embedding_space_mismatch: "Index không khớp model/cấu hình hiện tại.",
  embedding_unavailable: "Model embedding tạm thời không sẵn sàng.",
  search_unavailable: "Elasticsearch tạm thời không sẵn sàng.",
  search_index_missing: "Chưa khởi tạo index tìm kiếm của model hiện tại.",
  search_busy: "Đang có nhiều yêu cầu tìm kiếm. Vui lòng thử lại sau.",
  search_deadline_exceeded: "Tìm kiếm quá thời gian chờ. Thử lại hoặc chọn ít nguồn hơn.",
  index_job_busy: "Nguồn đang chờ index hoặc đang index.",
  dense_search_unavailable: "Chưa có embedding phù hợp để tìm theo ngữ nghĩa.",
  ingestion_not_configured: "Chưa bật xử lý tài liệu. Xem hướng dẫn thiết lập stage 3.",
  notebook_quota_exceeded: "Notebook đã vượt hạn mức số tài liệu hoặc dung lượng.",
  too_many_pending_jobs: "Notebook có quá nhiều tài liệu đang chờ xử lý.",
  idempotency_conflict: "Mã upload đã dùng cho nội dung khác. Hãy chọn file lại.",
  invalid_text_encoding: "TXT/Markdown cần được lưu bằng UTF-8.",
  invalid_text_file: "File văn bản có dữ liệu nhị phân hoặc ký tự không hợp lệ.",
  invalid_pdf_signature: "Nội dung file không có định dạng PDF hợp lệ.",
  empty_file: "Không thể upload file rỗng.",
  upload_expired: "Lần gửi file đã quá hạn lưu tạm. Hãy gửi lại; hệ thống chưa tiếp nhận tài liệu này.",
  job_not_cancellable: "Tài liệu không còn ở trạng thái có thể hủy. Hãy làm mới danh sách.",
  job_not_retryable: "Chỉ có thể thử lại tài liệu lỗi hoặc đã hủy.",
  file_type_mismatch: "Phần mở rộng không khớp với nội dung file.",
  original_integrity_error: "File gốc không khớp dữ liệu đã lưu. Không thể tải xuống.",
  artifact_integrity_error: "Kết quả trích xuất không hợp lệ. Không thể mở nội dung.",
  document_not_ready: "Tài liệu chưa xử lý xong."
};

export class ApiError extends Error {
  constructor(public status: number, code?: string) {
    super((code && codes[code]) || messages[status] || "Không thể xử lý yêu cầu. Vui lòng thử lại.");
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
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes(init.method ?? "GET")) headers.set("X-CSRF-Token", csrf());
  const signals = [AbortSignal.timeout(init.body instanceof FormData ? 120_000 : path.endsWith("/search") ? 25_000 : 12_000)];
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

async function request(path: string, init: RequestInit, retry: boolean): Promise<{ response: Response; epoch: number }> {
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
    let code: string | undefined;
    try {
      const parsed: unknown = await response.json();
      const error = z.object({ error: z.object({ code: z.string() }) }).safeParse(parsed);
      if (error.success) code = error.data.error.code;
    } catch { /* Never echo server text or HTML. */ }
    checkEpoch(epoch);
    throw new ApiError(response.status, code);
  }
  return { response, epoch };
}

export async function api<T>(
  path: string, schema: z.ZodType<T>, init: RequestInit = {}, retry = true
): Promise<T> {
  const { response, epoch } = await request(path, init, retry);
  const data: unknown = response.status === 204 ? undefined : await response.json();
  checkEpoch(epoch);
  return schema.parse(data);
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const { response, epoch } = await request(path, {}, true);
  const blob = await response.blob();
  checkEpoch(epoch);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = filename;
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const noContent = z.undefined();
