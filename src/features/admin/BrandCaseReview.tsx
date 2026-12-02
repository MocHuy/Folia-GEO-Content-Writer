import { ScenarioEvidence } from "./ScenarioEvidence";
import { ArrowLeft, ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";
import type { BenchmarkCase, BrandEvaluationStatus } from "./BrandModelEvaluation";

const names: Record<string, string> = {
  informational: "Tìm hiểu", navigational: "Điều hướng", commercial: "Cân nhắc mua", transactional: "Giao dịch",
  ambiguous: "Chưa rõ", positive: "Tích cực", neutral: "Trung tính", negative: "Tiêu cực",
};
type Values = { mention_count: number; citation_count: number; citation_urls: string[]; sentiment: string | null };
function label(value: unknown) {
  return value == null ? "Không áp dụng" : names[String(value)] || String(value);
}
function state(row: BenchmarkCase) {
  return !row.checks ? "Chưa chấm" : Object.values(row.checks).every(Boolean) ? "Khớp nhãn" : "Lệch nhãn";
}
function marked(row: BenchmarkCase) {
  const text = row.text || "";
  let offset = 0;
  const pieces = [];
  for (const span of row.annotations || []) {
    if (span.start < offset || span.end > text.length) continue;
    pieces.push(text.slice(offset, span.start));
    pieces.push(<mark key={span.start} data-entity={span.entity === "brand" ? "brand" : "competitor"}
      title={span.entity === "brand" ? "Thương hiệu" : "Đối thủ"}>{text.slice(span.start, span.end)}</mark>);
    offset = span.end;
  }
  pieces.push(text.slice(offset));
  return pieces;
}

export function BrandCaseReview({ uc, caseId, onSelect }: {
  uc: "UC-01" | "UC-07"; caseId?: string; onSelect: (id: string) => void;
}) {
  const { data, error, loading, refresh } = useAdminData<BrandEvaluationStatus>("/admin/evaluations/brand-model");
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [batchStarting, setBatchStarting] = useState(false);
  const [batchError, setBatchError] = useState("");
  const suite = uc === "UC-01" ? "intent" : "visibility";
  useEffect(() => {
    if (!data?.progress) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [data?.progress, refresh]);
  const score = data?.report[uc === "UC-01" ? "uc01" : "uc07"];
  const cases = score?.cases || [];
  const visible = cases.filter(row => (filter === "all" || (filter === "mismatch" ? state(row) === "Lệch nhãn" : !row.checks))
    && `${row.case_id} ${row.text}`.toLocaleLowerCase("vi").includes(query.toLocaleLowerCase("vi")));
  const row = visible.find(item => item.case_id === caseId) || visible[0];
  const index = row ? visible.indexOf(row) : -1;
  async function startBatch(resume = false) {
    setBatchStarting(true); setBatchError("");
    try {
      await post(`/admin/evaluations/brand-model/${suite}`, { confirm_provider: true, new_run: !resume, ...(uc === "UC-01" ? {include_scenarios:true} : {}) });
    } catch (cause) { setBatchError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt chấm."); }
    finally { setBatchStarting(false); refresh(); }
  }
  const campaign = uc === "UC-01" ? data?.campaign : null;
  const matched = cases.filter(item => state(item) === "Khớp nhãn").length;
  const mismatch = cases.filter(item => state(item) === "Lệch nhãn").length;
  const expected = row?.expected as Values | undefined;
  const predicted = row?.predicted as Values | undefined;
  return <section aria-label={`Đối chiếu ${uc}`} className="brand-grading-page">
    <div className="brand-grading-topline">
      <a className="editorial-reader-back" href={`#admin/evaluations/${uc}`}><ArrowLeft size={16} />Kết quả {uc}</a>
      <span>{matched}/{cases.length} khớp nhãn · {mismatch} lệch · {cases.length - matched - mismatch} chưa chấm</span>
      <button className="icon-button" title="Tải lại" aria-label="Tải lại" disabled={loading} onClick={refresh}><RefreshCw size={16} /></button>
    </div>
    {error && <p className="error-inline" role="alert">{error}</p>}
    {loading && !data && <p role="status">Đang tải kết quả đã lưu…</p>}
    {score && <section className="brand-batch-bar" aria-label="Chấm cả bộ">
      <div className="brand-batch-intro"><h1>{uc} · {uc==="UC-01" ? "40 câu hỏi + 5 tình huống" : "50 câu trả lời"}</h1>
        <p>{uc==="UC-01" ? "Một lượt gồm 40 câu ý định và 5 tình huống nghiệm thu. Mở từng tình huống để xem phạm vi, đầu ra và minh chứng." : "Chạy AI trên toàn bộ bộ dữ liệu và đối chiếu với nhãn chuẩn. Kết quả từng câu được xem bên dưới."}</p>
        <p className="brand-batch-meta">{score.submitted}/{score.total} đã chấm · {score.recording.recorded_at ? new Date(score.recording.recorded_at).toLocaleString("vi-VN") : "Chưa có lượt chấm"}{score.measurement_kind==='stub' && ' · Client giả lập'}</p>
      </div>
      <div className="brand-batch-action">
        <button className="button button-primary" disabled={batchStarting || !!data.progress || loading || !!data.unavailable || !!error}
          onClick={() => void startBatch()}>{batchStarting || data.progress?.suite===suite ? "Đang chấm…" : "Bắt đầu chấm"}</button>
        {uc!=="UC-01" && score.submitted > 0 && score.submitted < score.total && <button className="button button-secondary" disabled={batchStarting || !!data.progress || loading || !!data.unavailable}
          onClick={() => void startBatch(true)}>Tiếp tục</button>}
        <small>Mỗi lần chấm tạo một báo cáo mới; báo cáo cũ được giữ lại.</small>
      </div>
      {uc!=="UC-01" && !data.progress && score.submitted < score.total && (score.submitted > 0 || score.status === "recording_error") &&
        <p className="brand-batch-notice" role="status">Lượt chấm chưa hoàn tất. {score.submitted > 0 ? "Bấm Tiếp tục để chấm phần còn thiếu, hoặc Bắt đầu chấm để tạo lượt mới." : "Bấm Bắt đầu chấm để thử lại."}</p>}
      {batchError && <p className="error-inline" role="alert">{batchError}</p>}
      {data.unavailable && <p className="error-inline" role="alert">{data.unavailable}</p>}
      {data.progress && <div className="brand-batch-progress" role="status"><progress max={data.progress.total} value={data.progress.completed} />
        {data.progress.suite==="intent" && data.progress.total===5 ? `Đang kiểm tra tình huống ${data.progress.completed}/5` : `Đang chấm ${data.progress.suite === "intent" ? "UC01" : "UC07"} · ${data.progress.completed}/${data.progress.total} câu`}</div>}
    </section>}
    {campaign && <section className="brand-campaign-summary" aria-label="Kết quả lượt chấm UC01">
      <div><strong>40 câu ý định</strong><span>{campaign.state==='running' && campaign.phase==='intent' && data?.progress?.suite==='intent' ? data.progress.completed : campaign.intent_completed}/40 đã chấm</span></div>
      <div><strong>5 tình huống nghiệm thu</strong><span>{campaign.scenarios_completed}/5 đã kiểm tra · {campaign.scenarios_passed} đạt theo lượt đã lưu</span></div>
      <p>{campaign.state==='running' ? "Đang chạy" : campaign.state==='completed' ? "Đã hoàn tất kiểm tra" : "Lượt kiểm tra bị gián đoạn"} · {campaign.charged_tokens.toLocaleString('vi-VN')} token{campaign.token_budget != null && ` / ${campaign.token_budget.toLocaleString('vi-VN')}`}</p>
      <ScenarioEvidence items={data?.scenario_details || []} states={campaign.scenarios} />
      {campaign.state==='interrupted' && <p role="alert">{campaign.error==='token_budget_exhausted' ? 'Đã dừng theo trần token. Tình huống chưa chạy xong chưa được kết luận đạt/trượt.' : 'Lượt này chưa chạy xong. Kết quả đã xử lý được giữ lại; Bắt đầu chấm sẽ tạo lượt mới.'}</p>}
    </section>}
    {score && <div className="brand-review-workspace">
      <aside className="brand-case-browser" aria-label="Danh sách ca kiểm tra">
        <div className="brand-case-browser-heading"><h2>Ca kiểm tra</h2><span>{visible.length}/{cases.length}</span></div>
        <p className="brand-browser-caption">Trạng thái theo báo cáo cả bộ</p>
            <label>Lọc kết quả<select value={filter} onChange={event => setFilter(event.target.value)}>
              <option value="all">Tất cả ca</option><option value="mismatch">Chỉ xem ca lệch</option><option value="pending">Chưa chấm</option>
            </select></label>
            <label>Tìm câu hoặc ID<input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Nhập nội dung hoặc mã ca…" /></label>

        <nav className="brand-case-browser-list" aria-label="Chọn ca từ danh sách">{visible.map(item => <button type="button" key={item.case_id}
          aria-current={item.case_id===row?.case_id ? "true" : undefined} onClick={() => onSelect(item.case_id)}>
          <span className="brand-case-list-meta"><strong>{item.case_id}</strong><span data-matched={state(item)==="Khớp nhãn"}>{state(item)}</span></span>
          <span className="brand-case-list-text">{item.text}</span>
        </button>)}</nav>
        {!visible.length && <p className="role-context">Không có ca trong bộ lọc.</p>}
      </aside>
      <div className="brand-review-stage">
        <div className="brand-stage-toolbar"><h2>Kết quả từng câu</h2><div className="brand-case-paging">
          <span>Câu {index < 0 ? 0 : index+1}/{visible.length}</span>
          <button className="icon-button" aria-label="Ca trước" disabled={index <= 0} onClick={() => onSelect(visible[index-1].case_id)}><ChevronLeft size={18} /></button>
          <button className="icon-button" aria-label="Ca tiếp theo" disabled={index < 0 || index >= visible.length-1} onClick={() => onSelect(visible[index+1].case_id)}><ChevronRight size={18} /></button>
        </div></div>
        {row ? <>
          <article className="brand-review-question">
            <p className="brand-review-eyebrow">{uc} · {row.case_id} · {uc==="UC-01" ? "Câu hỏi cần phân loại" : "Câu trả lời cần phân tích"}</p>
            <h2 className="sr-only">Đối chiếu {row.case_id}</h2>
            <p className="brand-case-content">{marked(row)}</p>
            {uc==="UC-07" && <p className="brand-case-legend"><span><i data-entity="brand" />Thương hiệu</span><span><i data-entity="competitor" />Đối thủ</span></p>}
          </article>
          <section className="brand-review-comparison brand-case-controls" aria-label="Đối chiếu kết quả">
          {row && <>
            <div className="brand-grader-result-heading"><h2>Kết quả đánh giá</h2><span className="brand-grader-result-tag" data-matched={state(row)==="Khớp nhãn"}><span className="sr-only">Trạng thái: </span>{state(row)}</span></div>
            <p className="brand-result-caption">Kết quả từ lượt chấm cả bộ{score.measurement_kind === "stub" && " · Client giả lập"}</p>
            {uc === "UC-01" ? <dl className="brand-case-values"><div><dt>Nhãn đối chiếu</dt><dd>{label(row.expected)}</dd></div>
              <div><dt>AI phân loại</dt><dd>{row.predicted == null ? "Chưa chấm" : label(row.predicted)}</dd></div></dl>
              : <div className="table-scroll"><table className="article-table account-table brand-case-values"><thead><tr><th>Chỉ số</th><th>Đối chiếu</th><th>AI phân tích</th></tr></thead><tbody>
                {[["mention", "Lượt nhắc", expected?.mention_count, predicted?.mention_count], ["citation", "Trích dẫn", expected?.citation_count, predicted?.citation_count],
                  ["sentiment", "Sắc thái", label(expected?.sentiment), label(predicted?.sentiment)]].map(([key, title, wanted, actual]) =>
                  <tr key={String(key)} data-mismatch={row.checks?.[String(key)] === false || undefined}><th scope="row">{title}</th><td>{wanted}</td><td>{row.predicted == null ? "Chưa chấm" : actual}</td></tr>)}
              </tbody></table></div>}
            {uc === "UC-07" && <div className="brand-case-citations"><h3>URL AI nhận diện</h3><p>{row.predicted == null ? "Chưa chấm" : predicted?.citation_urls?.join(", ") || "Không có"}</p></div>}
            {score.peer_review.status !== "approved" && <p className="brand-grading-note">Nhãn đối chiếu chờ kiểm chéo. Kết quả chưa dùng để chứng nhận nghiệm thu.</p>}
            {data.outdated?.[suite] && <p className="brand-grading-note">Báo cáo cả bộ dùng bộ phân tích cũ. Chấm lại cả bộ để kiểm tra với bộ phân tích hiện tại.</p>}
          </>}

            <details className="brand-review-help"><summary>Về ca kiểm tra này</summary>
              <p>{uc==="UC-01" ? row.rationale || "Kiểm tra mục đích của câu hỏi." : "URL được biên soạn cho bộ kiểm thử, không xác nhận nội dung trang thật."}</p>
              {uc==="UC-07" && <p className="brand-case-citations">URL đối chiếu: {expected?.citation_urls?.join(", ") || "Không có"}</p>}
              <p>Chọn câu chỉ để xem kết quả. Nút chấm ở đầu trang luôn chạy cả bộ; nhãn đối chiếu không được gửi tới AI.</p>
            </details>
          </section>
        </> : <p className="brand-review-empty" role="status">Không có ca phù hợp với bộ lọc. Chọn “Tất cả ca” hoặc đổi từ tìm kiếm.</p>}
      </div>
    </div>}
  </section>;
}
