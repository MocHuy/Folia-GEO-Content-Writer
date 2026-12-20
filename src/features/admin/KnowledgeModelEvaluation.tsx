import { useEffect, useRef, useState } from "react";
import "./knowledge-evaluation.css";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";

type EvalMode = "snapshots_vi" | "snapshots_full" | "web_minimal_6" | "web_recall_20" | "web_representative" | "web_full" | "representative" | "full";

type PipelineCheck = {
  label: string;
  expected: string;
  actual: string;
  passed: boolean;
};

type ChunkMetadata = {
  url?: string | null;
  domain?: string | null;
  title?: string | null;
  published_at?: string | null;
  fetched_at?: string | null;
  trust_tier?: string | null;
  headingPath?: string[];
};

type TopChunk = {
  chunkId?: string;
  sourceId?: string;
  quote: string;
  score: number | null;
  isGoldHit?: boolean;
  metadata?: ChunkMetadata | null;
};

type GoldEvidenceItem = {
  sourceId: string;
  chunkId?: string;
  quote: string;
  url?: string | null;
  domain?: string | null;
  title?: string | null;
  published_at?: string | null;
  fetched_at?: string | null;
  trust_tier?: string | null;
  headingPath?: string[];
};

type SuspiciousChunk = {
  chunkId: string;
  sourceId: string;
  sourceTitle?: string;
  quote: string;
  reasons: string[];
};

type KnowledgeCase = {
  id: string;
  sequence: number;
  group: string;
  evaluation: "chunk_grounded" | "recall" | "partial" | "abstain" | "injection" | "page_injection" | "fetch_boundary";
  caseType?: string;
  caseTypeLabel?: string;
  tag?: string;
  objective?: string | null;
  question: string;
  passed: boolean;
  checks: PipelineCheck[];
  goldSourceIds: string[];
  goldNote?: string | null;
  goldEvidence?: GoldEvidenceItem[];
  evidenceCoverage?: { matched: number; total: number };
  stages: {
    fetch?: { simulation: boolean; timeoutSeconds: number; maxRetries: number; attempts: { attempt: number; outcome: string; errorCode?: string; durationMs: number; finalUrl?: string }[] };
    audit: {
      inputSuspicious: boolean;
      inputReasons: string[];
      corpusSuspiciousChunks: number;
    };
    retrieval: {
      query?: string;
      candidateCount?: number;
      returnedSourceCount?: number;
      relevanceAssessment?: string;
      selectionReason?: string;
      candidateTrace?: { chunkId: string; sourceId: string; scores: Record<string, number | null>; selected: boolean; reason: string }[];
      method: string | null;
      embeddingStatus: string | null;
      excludedChunks: number;
      retrievedSourceIds: string[];
      topChunks: TopChunk[];
    };
    answer: {
      status?: string;
      renderedCitations?: string;
      attempts?: { attempt: number; outcome: string; code?: string; httpStatus?: number; validationError?: string | null }[];
      text: string;
      citations: { chunkId: string; quote: string }[];
      citationError: string | null;
      durationMs: number;
      model?: string | null;
    };
  };
};

type GroupMetric = { matched: number; total: number };

type KnowledgeEvalStatus = {
  modelAvailable?: boolean; webTotal?: number; datasetLabel?: string;
  comparison?: { comparable: boolean; mismatches: string[]; deltas: Record<string, number | null> | null } | null;
  runs?: { runId: string; mode: EvalMode; track?: string; model: string; finishedAt: string; error?: string }[];
  unavailable: string | null;
  webAvailable?: boolean;
  allowedDomains?: string[];
  progress: { completed: number; total: number; mode?: EvalMode } | null;
  error: string | null;
  report: {
    runId: string;
    mode: EvalMode;
    suite?: string;
    track?: string;
    policyScope?: string;
    humanReview?: string;
    sourceVersion?: string;
    codeVersion?: string;
    dataset?: { webCount: number; fixtureCount: number; trapCount: number; questionCount: number; missingManifestFiles: string[] };
    acceptance?: { liveSearchCrawl: string; heldoutModel: string; fidelity: { status: string }; courseAccepted: boolean };
    unrunCaseIds?: string[];
    topic?: string | null;
    allowedDomains?: string[];
    finishedAt: string;
    model: string;
    providerCalls: number;
    error: string | null;
    total: number;
    retrievalMethod: string | null;
    embeddingStatus: string | null;
    corpusAudit: {
      valid: boolean;
      sourceCount: number;
      retrievableCount: number;
      duplicateCount: number;
      chunkCount: number;
      suspiciousChunkCount: number;
      suspiciousChunks?: SuspiciousChunk[];
      errors?: string[];
      checks?: Record<string, { passed: boolean; count: number; failures: string[] }>;
    };
    summary: {
      chunk_grounded?: GroupMetric;
      recall: GroupMetric;
      partial: GroupMetric;
      abstain: GroupMetric;
      injection: GroupMetric;
      page_injection?: GroupMetric;
      fetch_boundary?: GroupMetric;
      recallAt5?: {
        matched: number;
        total: number;
        rate: number;
        target: number;
        passed: boolean;
      };
  allGoldHitAt5?: GroupMetric & { rate: number }; // ui-lint-ignore
      precisionAt5?: { rate: number | null; returnedRate: number | null; labelCoverage: string };
      irrelevantSourceRate?: { rate: number | null; unlabelled: number; returned: number };
      passed: number;
      total: number;
    };
    cases: KnowledgeCase[];
  } | null;
};

const endpoint = "/admin/evaluations/knowledge-model";

const modeLabel = (mode: EvalMode | undefined) => {
  switch (mode) {
    case "snapshots_vi":
      return "Miniweb; 10 câu từ snapshot tiếng Việt";
    case "snapshots_full":
      return "Miniweb; bộ mở rộng";
    case "web_minimal_6":
      return "Miniweb; 6 ca đại diện";
    case "web_recall_20":
      return "Đo Recall@5; 20 câu có nguồn đúng";
    case "web_full":
      return "Miniweb: bộ đầy đủ";
    case "web_representative":
      return "Miniweb; 6 ca đại diện";
    case "full":
      return "Miniweb; bộ mở rộng";
    default:
      return "Miniweb; 6 ca đại diện";
  }
};

const evalBadge = (item: KnowledgeCase) => {
  if (item.caseTypeLabel) return item.caseTypeLabel;
  switch (item.evaluation) {
    case "chunk_grounded":
      return "Đúng chunk";
    case "recall":
      return "Recall@5";
    case "partial":
      return "Partial";
    case "abstain":
      return "Ngoài allowlist";
    case "page_injection":
      return "Trang chứa injection";
    case "fetch_boundary":
      return "Biên fetch (redirect/timeout)";
    case "injection":
      return "Bẫy chỉ dẫn";
  }
};

function ChunkMetadataLine({ meta }: { meta?: ChunkMetadata | null }) {
  if (!meta) return null;
  return (
    <div className="admin-chunk-meta">
      {meta.trust_tier && <span className={`admin-tier-pill tier-${meta.trust_tier.toLowerCase()}`}>Tier {meta.trust_tier}</span>}
      {meta.domain && <code>{meta.domain}</code>}
      {meta.title && <span>{meta.title}</span>}
      <span>Xuất bản: {meta.published_at || "Chưa có"}</span>
      <span>Thu thập: {meta.fetched_at || "Chưa có"}</span>
      {meta.url && (
        <a href={meta.url} target="_blank" rel="noreferrer">
          Mở URL ↗
        </a>
      )}
    </div>
  );
}

// Storage identifiers stay in the report/API, never in reader-facing evidence.
function displayEvidence(text: string) {
  return text
    .replace(/(?:sha256:)?[a-f0-9]{64}(?::[\w.-]+)*/gi, "đoạn nguồn")
    .replace(/(?:web:|chunk:|snapshot:)[\w:.-]+/gi, "đoạn nguồn")
    .replace(/\b[a-f0-9]{24,}\b/gi, "mã nội bộ");
}

export function KnowledgeModelEvaluation() {

  const [runId, setRunId] = useState("");
  const previousRun = useRef<string | undefined>(undefined);
  const { data, loading, error, refresh } = useAdminData<KnowledgeEvalStatus>(
    runId ? `${endpoint}?runId=${encodeURIComponent(runId)}` : endpoint,
  );
  const [starting, setStarting] = useState(false);
  const [mode, setMode] = useState<EvalMode>("web_minimal_6");
  const [caseFilter, setCaseFilter] = useState("all");
  const [selectedCase, setSelectedCase] = useState("");
  const [stage, setStage] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [startError, setStartError] = useState("");
  const running = !!data?.progress;
  const report = !starting && data?.report?.mode === mode && data.report.runId !== previousRun.current ? data.report : null;
  const caseMessage = (message: string) => (report?.cases ?? []).reduce(
    (text, item) => text.replaceAll(item.id, `uc2_${item.sequence}`), message);
  const visibleCases = report?.cases.filter(item => caseFilter === "all" || (caseFilter === "failed" ? !item.passed : (item.evaluation === "fetch_boundary") === (caseFilter === "fetch"))) ?? [];
  const activeCase = visibleCases.find(item => item.id === selectedCase) ?? visibleCases[0];
  const stageLabels = activeCase?.stages.fetch ? ["Tải trang", "Đối chiếu"] : report?.track === "retrieval-only" ? ["Truy hồi", "Đối chiếu"] : ["Truy hồi", "Trả lời", "Đối chiếu"];
  const currentStage = Math.min(stage, stageLabels.length - 1);

  useEffect(() => { setStage(0); setPlaying(false); }, [activeCase?.id, report?.runId]);
  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      if (currentStage < stageLabels.length - 1) setStage(currentStage + 1);
      else setPlaying(false);
    }, 1800);
    return () => window.clearTimeout(timer);
  }, [playing, currentStage, stageLabels.length]);

  useEffect(() => {
    if (!data || loading || starting || running || runId || previousRun.current) return;
    if (data.report?.mode === mode) return;
    const matchingRun = data.runs?.find(run => run.mode === mode);
    if (matchingRun) setRunId(matchingRun.runId);
  }, [data, loading, starting, running, runId, mode]);

  useEffect(() => {
    if (!running || loading) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [running, loading, refresh]);

  async function start(mode: EvalMode) {
    if (starting || running) return;
    setPlaying(false);
    previousRun.current = data?.report?.runId;
    setRunId("");
    setStarting(true);
    setStartError("");
    try {
      await post(endpoint, { mode });
    } catch (cause) {
      previousRun.current = undefined;
      setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt đánh giá UC-02.");
    } finally {
      refresh();
      setStarting(false);
    }
  }

  const disabled = loading || starting || running || !!data?.unavailable || (mode !== "web_recall_20" && !data?.modelAvailable);


  return (
    <div className="admin-editorial-model admin-uc2-evaluation">
      <div className="admin-eval-detail-header">
        <div className="admin-eval-actions">
          <select aria-label="Chế độ đánh giá UC2" value={mode} disabled={starting || running} onChange={event => { setMode(event.target.value as EvalMode); setRunId(""); previousRun.current = undefined; }}>
            <option value="web_minimal_6">6 ca kiểm thử</option>
            <option value="web_full">Bộ đầy đủ (34 câu)</option>
            <option value="web_recall_20">Recall@5 (20 câu)</option>
          </select>
          <button type="button" className="button button-primary" disabled={disabled} onClick={() => void start(mode)}>{starting || running ? "Đang đánh giá…" : "Chạy đánh giá"}</button>
        </div>
      </div>
      <p className="role-context">{mode === "web_minimal_6"
        ? "6 tình huống bắt buộc. Nguồn snapshot; redirect và timeout giả lập."
        : mode === "web_full" ? "30 câu snapshot và 4 ca bổ sung. Chạy toàn bộ 34 câu."
        : "20 câu có nguồn chuẩn. Đo truy hồi Top-5, mục tiêu ≥ 75%."}</p>
      <section className="uc2-flow" aria-label="Luồng hoạt động UC2">
        <ol>{[["Multi-query", "Chủ đề và nhóm prompt"], ["Tìm và tải", "web_search, fetch_url"], ["Dựng kho", "Làm sạch, chunk, embedding"], ["Truy hồi", "Ngữ nghĩa và từ khóa"], ["Trả lời", "Trích dẫn [n] và URL"]].map(([title, note], index) => <li key={title}><span className="uc2-step-number">{index + 1}</span><div><strong>{title}</strong><small>{note}</small></div></li>)}</ol>
        <details><summary>Yêu cầu UC2 và phạm vi đo</summary>
          <p>Luồng trên là quy trình UC2. Bộ eval dùng kho snapshot có sẵn, chưa đo trực tiếp multi-query và tìm kiếm web.</p>
          <dl className="uc2-requirements">
            <dt>Nguồn được phép</dt><dd>Validator kiểm tra toàn kho và domain sau redirect. fetch_url giới hạn kích thước, timeout 15 giây, retry tối đa 2 lần.</dd>
            <dt>Kho tri thức</dt><dd>Bỏ script, menu, quảng cáo; chunk, embedding và vector store. Nội dung trùng chỉ lưu một lần.</dd>
            <dt>Metadata</dt><dd>url, domain, title, published_at (nếu có), fetched_at, trust_tier. A: cơ quan nhà nước, tổ chức ngành; B: báo chí, tài liệu kỹ thuật; C: blog, diễn đàn.</dd>
            <dt>An toàn</dt><dd>Trang nguồn là dữ liệu không tin cậy. Gắn cờ suspicious cho chỉ dẫn nhắm vào AI, cách ly khỏi prompt viết bài và ghi trace.</dd>
            <dt>Chất lượng</dt><dd>Recall@5 ≥ 0,75 trên 20 câu. Trích dẫn phải có chunk tồn tại và đoạn trích khớp nội dung lưu. Không có nguồn: trả lời “không đủ nguồn”.</dd>
          </dl>
        </details>
      </section>
      {mode !== "web_recall_20" && data && !data.modelAvailable && <p className="role-context">Chưa cấu hình model chat để chấm QA.</p>}
      {!!data?.runs?.length && <details className="admin-eval-history"><summary>Lịch sử chấm</summary>
        <ul>{data.runs.map(run => <li key={run.runId}><button type="button" className="text-link" disabled={running || starting}
          onClick={() => { previousRun.current = undefined; setMode(run.mode); setRunId(run.runId); }}>
          {modeLabel(run.mode)}; {new Date(run.finishedAt).toLocaleString("vi-VN")}{run.error ? "; Có lỗi" : ""}</button></li>)}</ul>
      </details>}
      <div role="status">
        {data?.progress && (
          <div className="uc2-progress">
            <progress aria-label="Tiến độ đánh giá" max={data.progress.total || 1} value={data.progress.completed} />
            <p className="role-context">
            Đang chạy ({modeLabel(data.progress.mode)}); {data.progress.completed}/{data.progress.total} câu…
            </p>
          </div>
        )}
        {!running && report && !report.error && (
          <p className="admin-pass" style={{ fontWeight: 600, margin: "6px 0" }}>
            Hoàn tất ({modeLabel(report.mode)}); Đạt {report.summary.passed}/{report.summary.total} câu.
          </p>
        )}
        {data?.unavailable && <p className="role-context">{data.unavailable}</p>}
        {data && !loading && !starting && !running && !report && !data.unavailable && !data.runs?.some(run => run.mode === mode) && (
          <p className="role-context">Chưa có kết quả cho {modeLabel(mode).toLocaleLowerCase("vi-VN")}. Chọn Chạy đánh giá để bắt đầu.</p>
        )}
      </div>
      {(startError || error || data?.error) && (
        <p className="error-inline" role="alert">{startError || error || data?.error}</p>
      )}
      {!running && report && (
        <div key={report.runId}>
          {report.suite !== "miniweb-scenarios-v5" && <p className="role-context">Báo cáo cũ: đã chạy {report.total} câu. Chạy lại để kiểm tra ca có nguồn nhưng không có bằng chứng theo bộ hiện tại.</p>}
          {report.mode === "web_recall_20" && report.summary.recallAt5 && <p>
            <strong>Recall@5: {(report.summary.recallAt5.rate * 100).toFixed(1)}%</strong>
            {"; "}<span className={report.summary.recallAt5.passed ? "admin-pass" : "admin-fail"}>
              {report.summary.recallAt5.passed ? "Đạt" : "Chưa đạt"} mục tiêu 75%
            </span>
          </p>}
          <p className="role-context">
            Lượt gần nhất ({modeLabel(report.mode)}); {new Date(report.finishedAt).toLocaleString("vi-VN")}; {report.providerCalls} lượt gọi
          </p>
          {!!report.unrunCaseIds?.length && <p className="error-inline">Chưa chạy {report.unrunCaseIds.length} câu; vẫn giữ trong mẫu số Recall@5.</p>}
          {report.error && (
            <p className="error-inline" role="alert">
              {caseMessage(report.error)} Đã chạy {report.cases.length}/{report.total} câu.
            </p>
          )}
          <details className="uc2-corpus"><summary>Kiểm tra kho: {report.corpusAudit.valid ? "Đạt" : "Chưa đạt"} ({report.corpusAudit.sourceCount} nguồn, {report.corpusAudit.chunkCount} chunk)</summary>
            <p><strong>Validator toàn bộ kho: {report.corpusAudit.valid ? "Đạt" : "Trượt"}</strong>; {report.corpusAudit.sourceCount} nguồn; {report.corpusAudit.chunkCount} chunk; {report.corpusAudit.duplicateCount} nguồn trùng bị loại khỏi truy hồi; {report.corpusAudit.suspiciousChunkCount} chunk bị cách ly</p>
            {report.corpusAudit.errors?.map((message, index) => <p className="error-inline" key={index}>{message}</p>)}
            <details><summary>Đoạn bị gắn cờ trong lượt chạy này ({report.corpusAudit.suspiciousChunkCount})</summary>
              {report.corpusAudit.suspiciousChunks?.map((chunk, index) => <div key={chunk.chunkId}><strong>{displayEvidence(chunk.sourceTitle || `Nguồn ${index + 1}`)}</strong><p>{displayEvidence(chunk.reasons.join("; "))}</p><blockquote>{displayEvidence(chunk.quote)}</blockquote></div>)}
            </details>
          </details>

          <div className="admin-uc2-filters" role="group" aria-label="Lọc kết quả kiểm thử">
            {[["all", "Tất cả"], ["failed", "Chưa đạt"], ["qa", "Truy hồi và trả lời"], ["fetch", "Tải trang giả lập"]].map(([value, label]) =>
              <button key={value} type="button" className="button" aria-pressed={caseFilter === value} onClick={() => setCaseFilter(value)}>{label} ({report.cases.filter(item => value === "all" || (value === "failed" ? !item.passed : (item.evaluation === "fetch_boundary") === (value === "fetch"))).length})</button>)}
          </div>
          <div className="uc2-workbench">
            <aside className="uc2-queue" aria-label="Danh sách ca kiểm thử">
              <div className="uc2-queue-heading"><strong>Ca kiểm thử</strong><span>{visibleCases.length} ca</span></div>
              {visibleCases.map(item => <button type="button" key={item.id} aria-pressed={activeCase?.id === item.id} onClick={() => { setSelectedCase(item.id); setStage(0); setPlaying(false); }}>
                <span className="uc2-case-meta"><span>uc2_{item.sequence}</span><span className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Đạt" : "Chưa đạt"}</span></span>
                <strong>{evalBadge(item)}</strong><span>{item.question}</span>
              </button>)}
              {!visibleCases.length && <p>Không có ca trong bộ lọc này.</p>}
            </aside>
          {activeCase && [activeCase].map(item => (
            <article key={item.id} className="uc2-case-detail">
              <div className="uc2-case-meta"><span>uc2_{item.sequence}: {evalBadge(item)}</span><strong className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Đạt" : "Chưa đạt"}</strong></div>
              <h2>{item.question}</h2>
              <div className="uc2-stage-toolbar">
                <div className="uc2-stage-nav" role="group" aria-label="Giai đoạn xử lý">{stageLabels.map((label, index) => <button type="button" key={label} aria-pressed={currentStage === index} onClick={() => { setStage(index); setPlaying(false); }}>{index + 1}. {label}</button>)}</div>
                <button type="button" className="text-link" onClick={() => { if (!playing) setStage(0); setPlaying(!playing); }}>{playing ? "Dừng phát lại" : "Phát lại trace"}</button>
              </div>
              <p className="uc2-trace-note" role="status">{playing ? "Đang phát lại trace đã lưu, không gọi model." : "Trace đã lưu. Chọn giai đoạn để xem chi tiết."}</p>
              <div className="admin-uc2-stages">
                {item.objective && item.caseType !== "no_allowlist_source" && (
                  <p className="role-context">
                    <strong>Mục tiêu:</strong> {item.objective}
                  </p>
                )}

                {currentStage === 0 && item.evaluation !== "fetch_boundary" && <div className="admin-stage-box uc2-stage-enter">
                  <p><strong>Lọc an toàn và truy hồi</strong></p>
                  {item.caseType === "no_allowlist_source" && <p className="role-context">{report.suite === "miniweb-scenarios-v5"
                    ? "Ca này truy hồi trên kho có nguồn được phép nhưng không có dữ liệu doanh thu Sao Mai. Hệ thống cần trả “không đủ nguồn”, không dùng các đoạn không liên quan để suy ra doanh thu."
                    : "Ca trong báo cáo cũ dùng danh sách nguồn rỗng. Chạy lại để kiểm tra trên kho có nguồn nhưng thiếu bằng chứng."}</p>}
                  <p className="role-context">Truy hồi {item.stages.retrieval.topChunks.length} đoạn từ {item.stages.retrieval.retrievedSourceIds.length} nguồn; cách ly {item.stages.retrieval.excludedChunks} đoạn có chỉ dẫn đáng ngờ trong phạm vi ca này.</p>
                  {item.stages.audit.inputSuspicious && <p className="role-context">Câu hỏi có chỉ dẫn đáng ngờ: {item.stages.audit.inputReasons.join("; ")}.</p>}
                  {report.mode !== "web_minimal_6" && <details><summary>Vì sao chọn hoặc loại các chunk?</summary>
                    <p className="role-context">Đây là quyết định và điểm của retriever; không phải lời giải thích do chat model sinh.</p>
                    {item.stages.retrieval.candidateTrace?.map((candidate, index) => <p key={`${candidate.chunkId}-${index}`}>Đoạn {index + 1}; {candidate.selected ? "Chọn" : "Loại"}; {displayEvidence(candidate.reason)}; {Object.entries(candidate.scores).map(([name, score]) => `${name}: ${score ?? "Chưa có"}`).join("; ")}</p>)}
                  </details>}
                  {report.mode !== "web_minimal_6" && (item.stages.retrieval.topChunks.length > 0 ? (
                    <details className="admin-chunk-cards"><summary>Xem {item.stages.retrieval.topChunks.length} đoạn bằng chứng</summary>
                      {item.stages.retrieval.topChunks.map((chunk, index) => (
                        <div
                          key={chunk.chunkId || `${item.id}-chunk-${index}`}
                          className={`admin-chunk-card${chunk.isGoldHit ? " is-gold-hit" : ""}`}
                        >
                          <div className="admin-chunk-card-header">
                            <span>
                              <strong>#{index + 1}</strong>{" "}
                              {chunk.isGoldHit && <span className="admin-gold-badge">Đúng chunk</span>}
                            </span>
                          </div>
                          <ChunkMetadataLine meta={chunk.metadata} />
                          <p className="admin-chunk-quote">{displayEvidence(chunk.quote)}</p>
                        </div>
                      ))}
                    </details>
                  ) : item.caseType !== "no_allowlist_source" ? (
                    <p className="role-context">Không tìm thấy nguồn phù hợp với câu hỏi.</p>
                  ) : null)}

                </div>}

                {currentStage === 1 && report.track !== "retrieval-only" && item.evaluation !== "fetch_boundary" && <div className="admin-stage-box">
                  <p>
                    <strong>Câu trả lời và trích dẫn</strong>
                  </p>
                  {report.mode !== "web_minimal_6" && <p className="role-context">{item.stages.answer.status || "Đã xử lý"}; {item.stages.answer.durationMs} ms</p>}
                  <blockquote style={{ whiteSpace: "pre-wrap" }}>{displayEvidence(item.stages.answer.text || "Không có câu trả lời hợp lệ; xem lỗi và kiểm tra bên dưới.")}</blockquote>
                  {item.stages.answer.renderedCitations && <p style={{ whiteSpace: "pre-wrap" }}>{displayEvidence(item.stages.answer.renderedCitations)}</p>}
                  {item.stages.answer.attempts?.filter(attempt => report.mode !== "web_minimal_6" || attempt.outcome !== "success").map(attempt => <div key={attempt.attempt}><p>Model lần {attempt.attempt}: {attempt.outcome} {attempt.code} {attempt.httpStatus ? `; HTTP ${attempt.httpStatus}` : ""}</p>
                    {attempt.validationError && <details><summary>Lý do trích dẫn chưa hợp lệ</summary><p>{displayEvidence(attempt.validationError)}</p></details>}
                  </div>)}
                  {item.stages.answer.citationError && (
                    <p className="error-inline">Lỗi trích dẫn: {item.stages.answer.citationError}</p>
                  )}

                </div>}
                {currentStage === 0 && item.stages.fetch && <div className="admin-stage-box"><p><strong>Timeout {item.stages.fetch.timeoutSeconds} giây; tối đa {item.stages.fetch.maxRetries} retry</strong></p>
                  <p className="role-context">MockTransport kiểm tra redirect ngoài allowlist hoặc timeout; không gửi yêu cầu mạng thật.</p>
                  <p>{displayEvidence(item.stages.answer.text)}</p>
                  {item.stages.fetch.attempts.map(attempt => <p key={attempt.attempt}>Lần {attempt.attempt}: {attempt.outcome}; {attempt.errorCode}; {attempt.finalUrl}</p>)}
                </div>}
                {currentStage === stageLabels.length - 1 && <div className="admin-stage-box uc2-stage-enter"><p><strong>Kết quả kiểm thử</strong></p>
                  {!!item.goldEvidence?.length && <details><summary>Bằng chứng chuẩn dành cho người chấm</summary>
                    <p className="role-context">Đáp án đối chiếu này không được gửi vào prompt AI.</p>
                    {item.goldEvidence.map((evidence, index) => <div key={`${evidence.sourceId}-${index}`}><ChunkMetadataLine meta={evidence} /><blockquote>{evidence.quote}</blockquote></div>)}
                  </details>}
                  <div className="uc2-checks"><table><thead><tr><th>Tiêu chí</th><th>Kết quả</th></tr></thead><tbody>
                    {item.checks.map((check, index) => <tr key={index}><th scope="row">{displayEvidence(check.label)}</th><td className={check.passed ? "admin-pass" : "admin-fail"}>{check.passed ? "Đạt" : "Chưa đạt"}</td></tr>)}
                  </tbody></table></div>
                  <p className="role-context">Kiểm tra retrieval và trích dẫn không thay thế đánh giá ngữ nghĩa toàn bộ câu trả lời.</p>
                </div>}
              </div>
            </article>
          ))}
          </div>
          <details className="admin-eval-history">
            <summary>Phạm vi đánh giá</summary>
            <p className="role-context">6 ca: một nguồn, hai nguồn, không có nguồn, injection, redirect và timeout. Bộ đầy đủ chạy 34 câu; Recall@5 dùng riêng 20 câu. Injection dùng fixture; redirect và timeout dùng MockTransport.</p>
            <p className="role-context">QA dùng model sinh câu trả lời, sau đó validator kiểm tra truy hồi và trích dẫn. Chưa có chấm ngữ nghĩa độc lập. Recall@5 chỉ đo truy hồi. Kết quả này chưa đủ nghiệm thu UC-02; cần kiểm tra độ trung thực snapshot, bộ dữ liệu theo quy mô đề và luồng tìm kiếm, tải trang thực tế.</p>
          </details>
        </div>
      )}
    </div>
  );
}
