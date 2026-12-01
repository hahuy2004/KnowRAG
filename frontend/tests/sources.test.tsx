import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SourceManager } from "@/components/source-manager";
import type { Source } from "@/lib/source-contracts";

const notebookId = "d22a3e1f-37b2-43cf-a4f1-d76695ed72e3";
const source: Source = {
  id: "7db12619-655e-46b2-8c9a-15303393ef62", notebook_id: notebookId,
  title: "sample.txt", filename: "sample.txt", kind: "txt",
  version_id: "5a10f3b8-e7ab-4bec-ae79-9fe46bf13122", version_number: 1,
  sha256: "a".repeat(64), size_bytes: 24, created_at: 1800000000,
  job_id: "adc7d8e2-4493-48dc-bc75-b17e87255825", status: "ready", stage: "ready",
  progress: 100, attempts: 1, error_code: null, updated_at: 1800000000
};
const page = (items = [source]) => ({ items, total: items.length, page: 1, page_size: 10 });

describe("stage 3 source management", () => {
  it("uploads multipart with an idempotency key and never sets a JSON content type", async () => {
    let uploaded = false;
    const fetcher = vi.fn(async (_url: string, init: RequestInit) => {
      if (init.method === "POST") {
        expect(init.body).toBeInstanceOf(FormData);
        expect(new Headers(init.headers).get("Content-Type")).toBeNull();
        expect(new Headers(init.headers).get("Idempotency-Key")).toMatch(/^[0-9a-f-]{36}$/);
        uploaded = true;
        return Response.json({ items: [source], replayed: false }, { status: 202 });
      }
      return Response.json(page(uploaded ? [source] : []));
    });
    vi.stubGlobal("fetch", fetcher);
    render(<SourceManager notebookId={notebookId} />);
    await screen.findByText("Notebook chưa có tài liệu.");
    fireEvent.change(screen.getByLabelText("Chọn tài liệu"), {
      target: { files: [new File(["Synthetic content"], "sample.txt", { type: "text/plain" })] }
    });
    fireEvent.click(screen.getByRole("button", { name: "Upload tài liệu" }));
    expect(await screen.findByRole("heading", { name: "sample.txt" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /chat/i })).not.toBeInTheDocument();
  });

  it("reuses the idempotency key on an ambiguous network failure", async () => {
    const keys: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      if (init.method === "POST") {
        keys.push(new Headers(init.headers).get("Idempotency-Key")!);
        throw new TypeError("network interrupted");
      }
      return Response.json(page([]));
    }));
    render(<SourceManager notebookId={notebookId} />);
    await screen.findByText("Notebook chưa có tài liệu.");
    fireEvent.change(screen.getByLabelText("Chọn tài liệu"), { target: { files: [new File(["Content"], "x.txt")] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload tài liệu" }));
    await screen.findByRole("alert");
    fireEvent.click(screen.getByRole("button", { name: "Upload tài liệu" }));
    await waitFor(() => expect(keys).toHaveLength(2));
    expect(keys[0]).toBe(keys[1]);
  });

  it("previews extracted chunks as text, not executable HTML", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/chunks?")) return Response.json({
        source_id: source.id, version_id: source.version_id,
        items: [{ id: source.job_id, version_id: source.version_id, ordinal: 0,
          element_id: "e000001", section: null, page: 1, bbox: [0, 0, 1, 1],
          text: "<img src=x onerror=alert('unsafe')>", lexical_tokens: 10 }],
        total: 1, page: 1, page_size: 10
      });
      return Response.json(page());
    }));
    const view = render(<SourceManager notebookId={notebookId} />);
    await screen.findByRole("heading", { name: "sample.txt" });
    fireEvent.click(screen.getByRole("button", { name: "Xem nội dung" }));
    expect(await screen.findByText("<img src=x onerror=alert('unsafe')>")).toBeInTheDocument();
    expect(view.container.querySelector("img")).toBeNull();
  });

  it("shows OCR limitations and offers retry without claiming scan PDF is ready", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json(page([
      { ...source, status: "failed", stage: "failed", progress: 30, error_code: "needs_ocr" }
    ]))));
    render(<SourceManager notebookId={notebookId} />);
    expect(await screen.findByText(/OCR chưa có ở stage 3/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Thử lại" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Xem nội dung" })).not.toBeInTheDocument();
  });

  it("requires confirmation before deleting a source", async () => {
    let deleted = false;
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      if (init.method === "DELETE") { deleted = true; return new Response(null, { status: 204 }); }
      return Response.json(page(deleted ? [] : [source]));
    }));
    render(<SourceManager notebookId={notebookId} />);
    await screen.findByRole("heading", { name: "sample.txt" });
    fireEvent.click(screen.getByRole("button", { name: "Xóa tài liệu" }));
    expect(deleted).toBe(false);
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận xóa tài liệu" }));
    expect(await screen.findByText("Notebook chưa có tài liệu.")).toBeInTheDocument();
    expect(deleted).toBe(true);
  });

  it("rejects oversized selections before sending the upload", async () => {
    const fetcher = vi.fn(async () => Response.json(page([])));
    vi.stubGlobal("fetch", fetcher);
    render(<SourceManager notebookId={notebookId} />);
    await screen.findByText("Notebook chưa có tài liệu.");
    const file = new File(["x"], "large.txt");
    Object.defineProperty(file, "size", { value: 31 * 1024 * 1024 });
    fireEvent.change(screen.getByLabelText("Chọn tài liệu"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload tài liệu" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("30 MB/file");
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("returns to the last valid page after deleting the only source on page two", async () => {
    let deleted = false;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (init.method === "DELETE") { deleted = true; return new Response(null, { status: 204 }); }
      const currentPage = Number(new URL(url, "http://localhost").searchParams.get("page"));
      const items = currentPage === 2 ? (deleted ? [] : [{ ...source, title: "Last page source" }])
        : [{ ...source, title: "First page source" }];
      return Response.json({ items, total: deleted ? 10 : 11, page: currentPage, page_size: 10 });
    }));
    render(<SourceManager notebookId={notebookId} />);
    await screen.findByRole("heading", { name: "First page source" });
    fireEvent.click(screen.getByRole("button", { name: "Tài liệu sau" }));
    await screen.findByRole("heading", { name: "Last page source" });
    fireEvent.click(screen.getByRole("button", { name: "Xóa tài liệu" }));
    fireEvent.click(screen.getByRole("button", { name: "Xác nhận xóa tài liệu" }));
    expect(await screen.findByRole("heading", { name: "First page source" })).toBeInTheDocument();
  });

  it("refreshes a failed preview when the user refreshes documents", async () => {
    let failed = true;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/chunks?")) {
        if (failed) return Response.json({}, { status: 503 });
        return Response.json({
          source_id: source.id, version_id: source.version_id,
          items: [{ id: source.job_id, version_id: source.version_id, ordinal: 0,
            element_id: "e000001", section: null, page: null, bbox: null,
            text: "Recovered preview", lexical_tokens: 2 }], total: 1, page: 1, page_size: 10
        });
      }
      return Response.json(page());
    }));
    render(<SourceManager notebookId={notebookId} />);
    await screen.findByRole("heading", { name: "sample.txt" });
    fireEvent.click(screen.getByRole("button", { name: "Xem nội dung" }));
    await screen.findByRole("alert");
    failed = false;
    fireEvent.click(screen.getByRole("button", { name: "Làm mới tài liệu" }));
    expect(await screen.findByText("Recovered preview")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("explains a late cancellation conflict without calling it a username conflict", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/cancel")) return Response.json({ error: { code: "job_not_cancellable" } }, { status: 409 });
      return Response.json(page([{ ...source, status: "queued", stage: "queued", progress: 0 }]));
    }));
    render(<SourceManager notebookId={notebookId} />);
    await screen.findByRole("heading", { name: "sample.txt" });
    fireEvent.click(screen.getByRole("button", { name: "Hủy xử lý" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("không còn ở trạng thái có thể hủy");
    expect(screen.getByRole("alert")).not.toHaveTextContent("Tên đăng nhập");
  });
});
