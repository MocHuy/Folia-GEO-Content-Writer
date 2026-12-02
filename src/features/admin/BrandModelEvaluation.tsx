import type { ScenarioDetail } from "./ScenarioEvidence";
import { useEffect } from "react";
import { useAdminData } from "./useAdminData";

export type BenchmarkCase = { case_id: string; status: string; text?: string; expected?: unknown; predicted?: unknown;
  rationale?: string | null; checks?: Record<string, boolean>; annotations?: { start: number; end: number; entity: string }[] };
type Score = {
  status: string; measurement_kind: string; submitted: number; total: number;
  threshold_met: boolean | null; primary_metric_eligible: boolean;
  peer_review: { status: string; reviewer: string | null };
  metrics: Record<string, { correct: number; total: number; accuracy: number | null }>;
  recording: { model?: string | null; recorded_at?: string | null; logical_calls: number | null; usage: Record<string, { total: number | null; complete: boolean }> };
  confusion_matrix?: Record<string, Record<string, number>>;
  cases: BenchmarkCase[];
};
export type BrandAcceptanceReport = {
  uc01: Score; uc07: Score;
  mini_web: { ready: boolean; real: number; traps: number; issues: string[] };
  required_scenarios: { uc: string; id: string; status: string }[];
};
export type BrandEvaluationStatus = {
  scenario_details?: ScenarioDetail[];
  campaign?: { id: string; state: string; phase: string; intent_completed: number; scenarios_completed: number; scenarios_passed: number;
    token_budget: number | null; charged_tokens: number; error: string | null; scenarios: {id:string;status:string}[] } | null;
  outdated?: Record<string, boolean>;
  model: string | null; unavailable: string | null; report: BrandAcceptanceReport;
  progress: { suite: string; completed: number; total: number } | null;
};
const labels: Record<string, string> = {
  intent: "Ý định", mention: "Lượt nhắc", citation: "Trích dẫn", sentiment: "Sắc thái",
  informational: "Tìm hiểu", navigational: "Điều hướng", commercial: "Cân nhắc mua",
  transactional: "Giao dịch", ambiguous: "Chưa rõ",
  full: "Brief đầy đủ", "missing-products": "Thiếu sản phẩm", "unverified-claim": "Khẳng định chưa có bằng chứng",
  "narrow-industry": "Ngành hẹp", injection: "Chỉ dẫn can thiệp trong brief", brand: "Nhắc thương hiệu",
  alias: "Bí danh, không dấu, lỗi chính tả", "competitor-only": "Chỉ nhắc đối thủ", negative: "Sắc thái tiêu cực",
  "restart-halfway": "Ngắt và tiếp tục giữa batch", "retry-429": "Lỗi 429 và thử lại",
};
const outcomes: Record<string, string> = {
  not_measured: "Chưa chấm", measured: "Đã chấm", incomplete: "Chưa đủ ca", recording_error: "Lượt chấm gặp lỗi",
  not_submitted: "Chưa có minh chứng", fixture_pass: "Đạt với dữ liệu giả lập", fixture_fail: "Trượt với dữ liệu giả lập",
  fixture_incomplete: "Minh chứng giả lập chưa đủ", reported_pass: "Đạt",
  reported_fail: "Chưa đạt", reported_incomplete: "Minh chứng chưa đủ",
  controlled_pass: "Đạt trên nguồn kiểm thử", controlled_fail: "Chưa đạt trên nguồn kiểm thử",
  controlled_incomplete: "Minh chứng nguồn kiểm thử chưa đủ",
};

export function BrandModelEvaluation({ uc, onRunChange }: { uc: "UC-01" | "UC-07"; onRunChange: () => void }) {
  const { data, error, loading, refresh } = useAdminData<BrandEvaluationStatus>("/admin/evaluations/brand-model");
  const suite = uc === "UC-01" ? "intent" : "visibility";
  const score = data?.report[uc === "UC-01" ? "uc01" : "uc07"];
  const running = !!data?.progress;
  const outdated = !!data?.outdated?.[suite];
  const complete = !!score && score.submitted === score.total && score.status === "measured" && !outdated;
  const marker = `${score?.submitted}:${score?.recording.logical_calls}:${score?.status}`;
  const hasScore = !!score;
  useEffect(() => { if (hasScore) onRunChange(); }, [marker, hasScore, onRunChange]);
  useEffect(() => {
    if (!running || loading) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [running, loading, refresh]);

  const isIntent = uc === "UC-01";
  const scenarios = data?.report.required_scenarios.filter(row => row.uc === (isIntent ? "uc01" : "uc07")) || [];
  const evidenced = scenarios.filter(row => row.status === "reported_pass").length;
  const controlled = scenarios.filter(row => row.status === "controlled_pass").length;
  const recordedAt = score?.recording.recorded_at;
  return <section aria-label={`Chấm bộ dữ liệu ${uc}`} className="admin-brand-evaluation compact-brand-evaluation">
    <div className="brand-eval-result-panel">
    <div className="brand-eval-heading"><h3>{isIntent ? "Phân loại ý định" : "Phân tích câu trả lời"}</h3>
      <span className="brand-eval-status">{score ? outcomes[score.status] || score.status : "Đang tải…"}</span></div>
    <p className="role-context">{isIntent ? "40 câu hỏi · Mục tiêu phân loại ≥80%" : "50 câu trả lời mẫu · Mục tiêu nhận diện ≥90%"}</p>
    {outdated && <p className="brand-eval-review-note">Kết quả bên dưới dùng bộ phân tích cũ. Chấm lại sẽ lưu bản cũ vào lịch sử; tải trang không tự gọi model.</p>}
    {score && <>
      <div className={`brand-eval-metrics${isIntent ? "" : " visibility-eval-metrics"}`}>
        {Object.entries(score.metrics).map(([key, value]) => <div key={key}>
          <span>{labels[key] || key}</span><strong>{value.accuracy == null ? "Chưa có" : `${(value.accuracy * 100).toFixed(1)}%`}</strong>
          <span>{value.accuracy == null ? "Chưa có kết quả" : `${value.correct}/${value.total} khớp nhãn`}</span>
        </div>)}
      </div>
      <p className="brand-eval-completion"><strong>{outcomes[score.status] || score.status} · {score.submitted}/{score.total} ca</strong>
        {score.measurement_kind === "stub" && " · Client giả lập"}
        {complete && <span className="brand-eval-threshold">{score.threshold_met ? "Đạt ngưỡng chỉ số chính" : "Chưa đạt ngưỡng chỉ số chính"}</span>}</p>
      {recordedAt && <p className="brand-eval-date">Lượt chấm: <time dateTime={recordedAt}>{new Date(recordedAt).toLocaleString("vi-VN")}</time></p>}
      {score.peer_review.status !== "approved" && <p className="brand-eval-review-note">Nhãn đáp án còn chờ thành viên kiểm chéo. Chưa đủ điều kiện nghiệm thu.</p>}
      <p><a className="button button-primary" href={`#admin/evaluations/${uc}/doi-chieu`}>Mở trang chấm</a></p>
    </>}
    {data?.progress && <p role="status">Đang chấm {data.progress.suite === "intent" ? "UC01" : "UC07"}: {data.progress.completed}/{data.progress.total} ca.</p>}
    {error && <p className="error-inline" role="alert">{error}</p>}
    </div>
    {score?.confusion_matrix && <details className="brand-eval-fold brand-eval-matrix"><summary>Ma trận nhầm lẫn ý định</summary>
      <p className="role-context">Hàng là nhãn chuẩn, cột là dự đoán. Các ô ngoài đường chéo thể hiện câu phân loại sai.</p>
      <div className="table-scroll"><table className="article-table account-table"><thead><tr><th>Nhãn chuẩn/Dự đoán</th>
        {Object.keys(Object.values(score.confusion_matrix)[0]).map(key => <th key={key}>{labels[key] || key}</th>)}</tr></thead>
        <tbody>{Object.entries(score.confusion_matrix).map(([key, values]) => <tr key={key}><th scope="row">{labels[key] || key}</th>
          {Object.entries(values).map(([column, value]) => <td key={column}>{value}</td>)}</tr>)}</tbody></table></div></details>}
    {data && <details className="brand-eval-fold brand-eval-proof"><summary>{isIntent ? "Minh chứng nghiệm thu" : "Nguồn và minh chứng nghiệm thu"}<span>{!isIntent && controlled > 0 && !data.report.mini_web.ready
        ? `${controlled}/${scenarios.length} đạt trên nguồn kiểm thử · Chờ gói mini-web`
        : `${evidenced}/${scenarios.length} tình huống có minh chứng đạt`}</span></summary>
      <p className="role-context">{isIntent ? "Điểm 40 câu chỉ kiểm bộ phân loại ý định. Năm tình huống bên dưới kiểm toàn luồng hồ sơ → tạo câu hỏi → lọc trùng. Chấm lại 40 câu không cập nhật kết quả của năm tình huống này." : "Điểm 50 câu chỉ kiểm bộ phân tích câu trả lời. Sáu tình huống bên dưới cần minh chứng riêng; phép đo Trước/Sau trên mini-web được thực hiện ở tòa soạn."}</p>
      {!isIntent && <p>Mini-web: {data.report.mini_web.real}/40 trang thật · {data.report.mini_web.traps}/10 trang bẫy.
        {data.report.mini_web.ready ? " Đã qua kiểm tra gói nguồn." : " Chưa có gói nguồn đủ điều kiện."}</p>}
      {!!controlled && <p className="role-context">{controlled}/{scenarios.length} tình huống đạt trên nguồn kiểm thử có kiểm soát. Cần chạy lại trên mini-web UC02 để hoàn tất minh chứng nghiệm thu.</p>}
      <ul className="brand-scenario-list">{scenarios.map(row => <li key={row.id}>
        <span>{labels[row.id] || row.id}</span><span className="brand-scenario-status" data-outcome={row.status}>{outcomes[row.status] || row.status}</span>
      </li>)}</ul>
      {isIntent && scenarios.some(row => row.status === "reported_fail") && <p className="brand-eval-explanation">Các ca “Chưa đạt” phản ánh lượt chạy đã lưu. Sau khi sửa mã, cần chạy lại từng tình huống toàn luồng và cập nhật minh chứng để thay đổi số đếm này.</p>}
    </details>}
    {score && <details className="brand-eval-fold brand-eval-resources"><summary>Cách chấm và tài nguyên sử dụng</summary>
      <p>{isIntent ? "Bộ phân loại B03 nhận câu hỏi; không nhận nhãn đáp án." : "Mã xử lý đếm lượt nhắc và trích dẫn; model phân tích sắc thái. Đây là kiểm bộ phân tích, chưa đánh giá truy xuất hoặc đo Trước/Sau."} Điểm tính trên toàn bộ {isIntent ? 40 : 50} ca, kể cả ca chưa xong.</p>
      <p>{score.recording.logical_calls ?? 0} lượt gọi logic · {score.recording.usage.totalTokens.total ?? "Chưa có số liệu"} token{!score.recording.usage.totalTokens.complete && " (thống kê chưa đủ)"}.</p>
      <p>Mở trang đối chiếu, tải lại hoặc chạy eval offline không gọi model.</p>
    </details>}
  </section>;
}
