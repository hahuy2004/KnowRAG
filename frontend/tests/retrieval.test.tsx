import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { EvidenceSearch } from "@/components/evidence-search";

const notebook = "d22a3e1f-37b2-43cf-a4f1-d76695ed72e3";
const source = "7db12619-655e-46b2-8c9a-15303393ef62";
const version = "5a10f3b8-e7ab-4bec-ae79-9fe46bf13122";
const chunk = "adc7d8e2-4493-48dc-bc75-b17e87255825";
const states = { space_id: "space", model: "qwen3-embedding:0.6b", items: [{
  source_id: source, version_id: version, title: "Synthetic source", ingestion_status: "ready",
  status: "ready", cursor: 1, total_units: 1, error_code: null, build_id: chunk
}] };
const result = {
  requested_mode: "hybrid", used_mode: "hybrid", space_id: "space",
  selected_sources: 1, indexed_sources: 1, degraded: false, warnings: [] as string[], elapsed_ms: 50,
  results: [{
    unit_id: "unit", source_id: source, version_id: version, chunk_id: chunk,
    title: "Synthetic source", filename: "synthetic.txt", text: "<script>alert('unsafe')</script>",
    char_start: 0, char_end: 40, page: 2, bbox: null, section: "Section", score: 0.032,
    lexical_rank: 1, dense_rank: 1, context: []
  }]
};

function mockSearch(response = result) {
  const fetcher = vi.fn(async (_url: string, init: RequestInit) =>
    Response.json(init.method === "POST" ? response : states));
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}
async function submit() {
  await screen.findByLabelText("Câu hỏi tìm kiếm");
  fireEvent.change(screen.getByLabelText("Câu hỏi tìm kiếm"), { target: { value: "Solar energy" } });
  fireEvent.click(screen.getByRole("button", { name: "Tìm dẫn chứng" }));
}

describe("stage 4 evidence inspection", () => {
  it("submits bounded options with CSRF and renders evidence as text", async () => {
    const fetcher = mockSearch();
    const view = render(<EvidenceSearch notebookId={notebook} />);
    await submit();
    expect(await screen.findByText(result.results[0].text)).toBeInTheDocument();
    expect(view.container.querySelector("script")).toBeNull();
    const call = fetcher.mock.calls.find(([, init]) => init.method === "POST")!;
    expect(JSON.parse(call[1].body as string)).toEqual({
      query: "Solar energy", source_ids: null, mode: "hybrid", top_k: 5, expand: true
    });
    expect(new Headers(call[1].headers).has("X-CSRF-Token")).toBe(true);
    expect(screen.getByText(/Trang 2/)).toBeInTheDocument();
  });

  it("sends an empty source list without broadening it to all", async () => {
    const fetcher = mockSearch({ ...result, selected_sources: 0, indexed_sources: 0, results: [] });
    render(<EvidenceSearch notebookId={notebook} />);
    await screen.findByLabelText("Câu hỏi tìm kiếm");
    fireEvent.click(screen.getByText(/Nguồn tìm kiếm/));
    fireEvent.click(screen.getByRole("button", { name: "Bỏ chọn tất cả" }));
    await submit();
    await screen.findByText("Không có đoạn phù hợp trong phạm vi đã chọn.");
    const call = fetcher.mock.calls.find(([, init]) => init.method === "POST")!;
    expect(JSON.parse(call[1].body as string).source_ids).toEqual([]);
  });

  it("shows explicit degraded status and model warning", async () => {
    mockSearch({ ...result, used_mode: "bm25", degraded: true, warnings: ["query_embedding_unavailable"] });
    render(<EvidenceSearch notebookId={notebook} />);
    await submit();
    expect(await screen.findByText(/Chế độ suy giảm/)).toBeInTheDocument();
    expect(screen.getByText(/Model tạm thời không sẵn sàng/)).toBeInTheDocument();
  });

  it("clears stale results when selection or query changes", async () => {
    mockSearch();
    render(<EvidenceSearch notebookId={notebook} />);
    await submit();
    await screen.findByText(result.results[0].text);
    fireEvent.change(screen.getByLabelText("Câu hỏi tìm kiếm"), { target: { value: "Changed query" } });
    expect(screen.queryByText(result.results[0].text)).not.toBeInTheDocument();
  });

  it("aborts an in-flight search on stop and ignores late completion", async () => {
    let signal: AbortSignal | null | undefined;
    let finish: (response: Response) => void = () => {};
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      if (init.method === "POST") {
        signal = init.signal;
        return new Promise<Response>(resolve => { finish = resolve; });
      }
      return Response.json(states);
    }));
    render(<EvidenceSearch notebookId={notebook} />);
    await submit();
    fireEvent.click(await screen.findByRole("button", { name: "Dừng chờ" }));
    expect(signal?.aborted).toBe(true);
    finish(Response.json(result));
    await waitFor(() => expect(screen.queryByText(result.results[0].text)).not.toBeInTheDocument());
  });

  it("explains disabled retrieval without claiming search is available", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({
      error: { code: "retrieval_not_configured" }
    }, { status: 503 })));
    render(<EvidenceSearch notebookId={notebook} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Chưa bật tìm kiếm tài liệu");
    expect(screen.queryByLabelText("Câu hỏi tìm kiếm")).not.toBeInTheDocument();
  });
});
