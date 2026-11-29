"use client";

import { useEffect, useRef, useState } from "react";
import { dashboardSchema, type DashboardSnapshot } from "@/lib/contracts";

const featureNames: Record<string, string> = {
  authentication: "Tài khoản & đăng nhập",
  notebooks: "Notebook cá nhân",
  upload_ingestion: "Upload & xử lý tài liệu",
  hybrid_retrieval: "Tìm kiếm hybrid",
  chat_citations: "Chat & dẫn chứng",
  summaries: "Ghi chú & tóm tắt",
  shared_notebooks: "Notebook dùng chung",
  multimodal: "Hỏi đáp hình ảnh"
};
const dependencyNames: Record<string, string> = {
  database: "PostgreSQL",
  redis: "Redis / Valkey",
  storage: "Object storage",
  rag: "RAG API",
  search: "Elasticsearch"
};
const stateLabels = {
  ok: "Kết nối thành công",
  unavailable: "Không kết nối được",
  not_configured: "Chưa bật kiểm tra"
};

async function fetchSnapshot(signal: AbortSignal): Promise<DashboardSnapshot> {
  const response = await fetch("/api/system", { cache: "no-store", signal });
  if (!response.ok) throw new Error("system_proxy_error");
  const parsed = dashboardSchema.safeParse(await response.json());
  if (!parsed.success) throw new Error("invalid_system_response");
  return parsed.data;
}

export function SystemDashboard() {
  const [snapshot, setSnapshot] = useState<DashboardSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const activeRequest = useRef<AbortController | null>(null);

  async function load(controller: AbortController) {
    try {
      const data = await fetchSnapshot(controller.signal);
      if (!controller.signal.aborted) setSnapshot(data);
    } catch {
      if (!controller.signal.aborted) {
        setError("Không đọc được trạng thái. Kiểm tra cấu hình hoặc thử lại.");
      }
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  function refresh() {
    activeRequest.current?.abort();
    const controller = new AbortController();
    activeRequest.current = controller;
    setLoading(true);
    setError(null);
    setSnapshot(null);
    void load(controller);
  }

  useEffect(() => {
    const controller = new AbortController();
    activeRequest.current = controller;
    void fetchSnapshot(controller.signal)
      .then(data => { if (!controller.signal.aborted) setSnapshot(data); })
      .catch(() => {
        if (!controller.signal.aborted) {
          setError("Không đọc được trạng thái. Kiểm tra cấu hình hoặc thử lại.");
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, []);

  const backendAlive = snapshot?.live.available === true;
  const infrastructureReady = snapshot?.ready.available === true &&
    snapshot.ready.data.status === "ready";
  const checks = snapshot?.ready.available ? snapshot.ready.data.checks : [];

  return (
    <div className="workspace">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="Trợ lý tài liệu AI">
          <span className="brand-mark" aria-hidden="true">A</span>
          <span>Trợ lý tài liệu <small>AI WORKSPACE</small></span>
        </a>
        <div className="sidebar-section">KHÔNG GIAN PHÁT TRIỂN</div>
        <nav aria-label="Điều hướng">
          <a className="nav-item active" href="#overview">◈ <span>Tổng quan hệ thống</span></a>
          <a className="nav-item" href="#dependencies">▤ <span>Kết nối dịch vụ</span></a>
          <a className="nav-item" href="#scope">◇ <span>Phạm vi triển khai</span></a>
        </nav>
        <div className="sidebar-note">
          <span className="eyebrow">STAGE 01</span>
          <h3>Dựng nền, chưa có chatbot.</h3>
          <p>Giao diện này kiểm tra các kết nối thật. Không hiển thị dữ liệu tài liệu hoặc câu trả lời giả.</p>
        </div>
        <div className="sidebar-footer">Local development <span className="dot" /></div>
      </aside>

      <main id="overview">
        <header className="topbar">
          <span>Workspace <span className="separator">/</span> Nền tảng phát triển</span>
          <span className="badge neutral">Giai đoạn 1 · v0.1.0</span>
        </header>
        <section className="hero">
          <div>
            <div className="eyebrow">DOCUMENT INTELLIGENCE FOUNDATION</div>
            <h1>Một nền tảng rõ ràng.<br /><span>Để xây dựng tri thức.</span></h1>
            <p>Kiểm tra ứng dụng, kết nối hạ tầng và phạm vi đã triển khai trước khi bắt đầu các tính năng tài liệu.</p>
          </div>
          <button className="refresh-button" onClick={refresh} disabled={loading}>
            <span aria-hidden="true">↻</span> {loading ? "Đang kiểm tra…" : "Kiểm tra lại"}
          </button>
        </section>

        <div aria-live="polite" role={error ? "alert" : "status"} className="check-message">
          {error ?? (loading ? "Đang đọc trạng thái từ backend…" : snapshot
            ? `Lần kiểm tra: ${new Date(snapshot.checked_at).toLocaleString("vi-VN")}`
            : "Chưa có kết quả kiểm tra.")}
        </div>

        <section className="summary-grid" aria-label="Trạng thái tổng quan">
          <SummaryCard label="01 / FRONTEND" title="Giao diện phát triển" value="Đang chạy"
            description="Next.js · React · TypeScript" tone="good" />
          <SummaryCard label="02 / BACKEND" title="Application API"
            value={loading ? "Đang kiểm tra" : backendAlive ? "Đang chạy" : "Chưa kết nối"}
            description="Kiểm tra liveness thực từ FastAPI" tone={backendAlive ? "good" : "neutral"} />
          <SummaryCard label="03 / READINESS" title="Kết nối hạ tầng"
            value={loading ? "Đang kiểm tra" : infrastructureReady ? "Đã sẵn sàng" : "Chưa sẵn sàng"}
            description="Không đồng nghĩa tính năng RAG đã sẵn sàng" tone={infrastructureReady ? "good" : "warning"} />
        </section>

        <div className="content-grid">
          <section id="dependencies" className="panel">
            <div className="panel-header">
              <div><span className="eyebrow">INFRASTRUCTURE</span><h2>Kết nối dịch vụ</h2></div>
              <span className="badge neutral">Kiểm tra theo yêu cầu</span>
            </div>
            <p className="panel-description">Dịch vụ chưa bật hoặc không truy cập được sẽ không được đánh dấu thành công.</p>
            {checks.length > 0 ? (
              <ul className="dependency-list">
                {checks.map(check => (
                  <li key={check.name}>
                    <div className="dependency-icon" aria-hidden="true">▤</div>
                    <div className="dependency-name"><strong>{dependencyNames[check.name] ?? check.name}</strong>
                      <small>{check.status === "ok" ? `${check.duration_ms} ms` : "Xem cấu hình và terminal của dịch vụ"}</small>
                    </div>
                    <span className={`badge ${check.status === "ok" ? "good" : "neutral"}`}>{stateLabels[check.status]}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="empty-state"><span aria-hidden="true">◇</span><strong>Chưa có báo cáo kết nối</strong>
                <p>Khởi động backend để xem kết quả readiness. Không có kết quả không có nghĩa các dịch vụ đã hoạt động.</p>
              </div>
            )}
            <div className="panel-footnote">Elasticsearch được RAG API kiểm tra; trạng thái RAG được tổng hợp qua backend.</div>
          </section>

          <section className="panel architecture">
            <span className="eyebrow">LOCAL DEVELOPMENT</span><h2>Các lớp của hệ thống</h2>
            <div className="flow-block"><span>01</span><div><strong>Frontend</strong><small>Giao diện & proxy cùng origin</small></div><b>LOCAL</b></div>
            <div className="flow-line" aria-hidden="true">↓</div>
            <div className="flow-block"><span>02</span><div><strong>Backend / RAG API</strong><small>Python trong .venv</small></div><b>LOCAL</b></div>
            <div className="flow-line" aria-hidden="true">↓</div>
            <div className="flow-block"><span>03</span><div><strong>Dịch vụ hạ tầng</strong><small>DB · Redis · Search · Storage</small></div><b>DOCKER</b></div>
            <p>Chỉ bật dịch vụ cần thiết. Chưa tải model, chưa có pipeline xử lý tài liệu.</p>
          </section>
        </div>

        <section id="scope" className="panel scope-panel">
          <div className="panel-header"><div><span className="eyebrow">IMPLEMENTATION SCOPE</span><h2>Đã dựng nền. Chưa triển khai nghiệp vụ.</h2></div></div>
          <div className="scope-columns">
            <div><h3 className="implemented-heading">Đã code ở stage 1</h3><ul className="scope-list">
              <li>Giao diện trạng thái và nút kiểm tra kết nối</li><li>Backend / RAG API skeleton và health checks</li>
              <li>Contracts, typed errors và request ID</li><li>Migration nền, Compose và khung kiểm thử</li>
            </ul></div>
            <div><h3>Các giai đoạn tiếp theo</h3>
              {snapshot?.info.available ? <ul className="future-features">
                {snapshot.info.data.features.map(feature => <li key={feature.id}>
                  <span>{featureNames[feature.id] ?? feature.id}</span><span>Giai đoạn {feature.planned_stage}</span>
                </li>)}
              </ul> : <p className="muted">Đăng nhập, notebook, upload, search, chat và citation chưa được triển khai. Danh sách từ API sẽ xuất hiện khi backend kết nối được.</p>}
            </div>
          </div>
        </section>
        <footer className="page-footer"><span>Stage 1 · Foundation only · Không dùng cho production</span>
          {snapshot && <code title="Request ID">Request: {snapshot.request_id}</code>}
        </footer>
      </main>
    </div>
  );
}

function SummaryCard({ label, title, value, description, tone }: {
  label: string; title: string; value: string; description: string; tone: "good" | "neutral" | "warning";
}) {
  return <article className="summary-card"><span className="eyebrow">{label}</span><h2>{title}</h2>
    <div className={`summary-value ${tone}`}><span className="dot" />{value}</div><p>{description}</p></article>;
}
