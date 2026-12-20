import { useEffect, useRef, useState } from "react";
import { ChevronRight, ExternalLink, RefreshCw, X } from "lucide-react";
import { PageHeading } from "../../components";
import { editorialCaseHash } from "./EditorialCaseReview";
import { editorialEvaluationEndpoint, type EditorialEvaluationStatus } from "./EditorialModelEvaluation";
import { calendarMemoryHash } from "./CalendarModelEvaluation";
import { useAdminData } from "./useAdminData";
import RefreshOnlineEvaluation, { type RefreshOnlineStatus } from './RefreshOnlineEvaluation';
import type { BrandProfile } from "../brand-brief/types";
import type { Intent, PromptSet, RuleIssue } from "../prompt-generation/types";
import { OperationRunDetails } from '../operations/OperationLog';
import type { BrandAcceptanceReport } from "./BrandModelEvaluation";
import { Uc07Result, Uc07Summary } from "./Uc07Report";
import { Uc01Result, Uc01Summary } from "./Uc01Report";

const timestamp = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });

type ErrorEntry = { at: string; kind: "api" | "workflow"; stage: string; code: string; httpStatus: number | null; runId: string; message?: string };

export function ErrorLog() {
  const [selected, setSelected] = useState('');
  const { data, error, loading, refresh } = useAdminData<ErrorEntry[]>("/admin/errors");
  return (
    <section className="article-library account-library" aria-label="Nhật ký lỗi">
      <PageHeading title="Nhật ký lỗi" />
      <div className="list-toolbar account-toolbar">
        <span className="admin-count">{loading ? "Đang tải…" : `${data?.length ?? 0} lỗi gần đây`}</span>
        <button type="button" className="button button-secondary" disabled={loading} onClick={refresh}>
          <RefreshCw size={15} /> Tải lại
        </button>
      </div>
      <p className="role-context">200 lỗi gần nhất từ kho Nhật ký vận hành chung. Sự kiện lưu tối đa 30 ngày, tự dọn theo giới hạn dung lượng.</p>
      {error && <p className="error-inline" role="alert">{error}</p>}
      {!error && data?.length === 0 && <p className="admin-empty">Chưa ghi nhận lỗi.</p>}
      {!error && !!data?.length && <div className="table-scroll">
        <table className="article-table account-table admin-report-table">
          <thead><tr><th scope="col">Thời gian</th><th scope="col">Nguồn</th><th scope="col">Bước xử lý</th><th scope="col">Mã lỗi</th></tr></thead>
          <tbody>{data.map((entry, index) => (
            <tr key={`${entry.at}-${index}`}>
              <td><time dateTime={entry.at}>{timestamp.format(new Date(entry.at))}</time></td>
              <td>{entry.kind === "api" ? "API" : "Xử lý bài"}</td>
              <td>{entry.stage}</td>
              <td><code>{entry.code}</code>{entry.kind === "workflow" && entry.httpStatus ? `, HTTP ${entry.httpStatus}` : ""} <button className="button button-secondary" onClick={() => setSelected(entry.runId)} aria-label="Xem lượt chạy gặp lỗi">Chi tiết</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>}
      {selected && <OperationRunDetails key={selected} runId={selected} />}
    </section>
  );
}

type EditorialCase = {
  id: string;
  title: string;
  excerpt: string;
  expectedVerdict: "pass" | "revise";
  passed: boolean;
  expectedRules: string[];
  foundRules: string[];
  seededFindings: { rule_id: string; method: "rule" | "llm"; location: string; reason: string; excerpt: string }[];
};

type CalendarCase = {
  id: string;
  title: string;
  passed: boolean;
  scenario?: string;
  checks?: { label: string; expected: string; actual: string; passed: boolean }[];
  comparison?: { label: string; before: string; after: string }[];
};

type PromptGenerationCase = {
  id: string;
  title: string;
  passed: boolean;
  input: { profile: BrandProfile; topics: string[] };
  sample: PromptSet;
  total: number;
  intentCounts: Record<Intent, number>;
  brandMentions: number;
  issues: RuleIssue[];
  expected: { total: number; intentCounts: Record<Intent, number>; brandMentions: number };
  rubric: string[];
};

type RecordedPromptRun = {
  id: string;
  title: string;
  source: string;
  topic: string;
  persona: string;
  attempts: number;
  repairs: number;
  automaticPassed: boolean;
  total: number;
  intentCounts: Record<Intent, number>;
  brandMentions: number;
  questions: { id: string; text: string; intent: Intent; mentionsBrand: boolean }[];
  manualReview: { questionIds: string[]; finding: string; remainingNavigational: number; denominator: number };
};

type PublishingCase = { id: string; title: string; expected: string; actual: string; passed: boolean };
type PublishingReference = { recordedAt: string; suites: Record<"schema" | "wordpress" | "mcp", { cases: PublishingCase[] }> };

const publishingDetails = {
  "UC-06": { suite: "schema", label: "Validator JSON-LD, dữ liệu mẫu", limit: "Đối chiếu với nguồn mẫu. Không đo chất lượng sinh JSON-LD bằng model hoặc khả năng hiển thị rich results." },
  "UC-10": { suite: "wordpress", label: "Luồng xuất bản, WordPress giả lập", limit: "Dùng dữ liệu mẫu và WordPress giả lập. Không xác nhận đã gửi, đăng bài hoặc khôi phục trên website thật." },
  "UC-11": { suite: "mcp", label: "MCP qua stdio, dữ liệu mẫu", limit: "SDK kết nối tiến trình MCP cục bộ. Báo cáo kiểm danh mục, tra kho nguồn và chặn tạo nháp với scope read; không nghiệm thu toàn bộ workflow agent qua MCP." },
} as const;

type PublishingUC = keyof typeof publishingDetails;

function getPublishingDetails(id: string) {
  return Object.hasOwn(publishingDetails, id) ? publishingDetails[id as PublishingUC] : undefined;
}

type EvalReport = Partial<Record<(typeof publishingDetails)[PublishingUC]["suite"], { cases: PublishingCase[] }>> & {
  retrieval: { cases: { id: string; hit: boolean }[] };
  claims: { cases: { id: string; gold: string; predicted: string }[] };
  writer: { cases: { id: string; passed: boolean; expected?: string[]; found: string[] }[] };
  injection: { cases: { id: string; expected: boolean; predicted: boolean }[]; publishToolDenied: boolean };
  editorial?: { cases: EditorialCase[] };
  calendar?: { cases: CalendarCase[] };
  promptGeneration?: { cases: PromptGenerationCase[] };
  promptGenerationRecorded?: { cases: RecordedPromptRun[] };
  brandAcceptance?: BrandAcceptanceReport;
  refresh?: { cases: PublishingCase[] };
  visibilityMentions?: { cases: { id: string; expected: number; detected: number; passed: boolean }[] };
};

const guard = "safety";
const domains = [
  ["brand", "Thương hiệu và AI Visibility"],
  ["knowledge", "Tìm nguồn và kiểm chứng"],
  ["authoring", "Soạn thảo và làm mới bài"],
  ["editorial", "Biên tập và vòng đời bài viết"],
  ["publishing", "JSON-LD và xuất bản"],
];

const useCases = [
  { id: "UC-01", title: "Thương hiệu và prompt", domain: "brand", coverage: "5 eval case qua nhiều lượt; 40 câu ý định",
    tests: ["Chạy 5 brief tự tạo qua trích xuất hồ sơ, sinh câu hỏi và lọc trùng; kiểm 6 tiêu chí của đề bài bằng luật trên từng lượt.",
      "Chấm 40 câu có nhãn ý định do nhóm soạn và kiểm chéo, ngưỡng 80%.",
      "Ghi số liệu mục 6.2 mỗi lượt: tỷ lệ đúng schema, số lần sửa, token, độ trễ. Chưa quy đổi chi phí.",
      "Độ tự nhiên và độ bám hồ sơ không chấm tự động; thành viên chấm riêng bằng phiếu chất lượng."] },
  { id: "UC-02", title: "Tìm nguồn", domain: "knowledge", coverage: "Có bộ truy xuất offline",
    tests: ["Kiểm nguồn mong đợi có xuất hiện trong 5 kết quả đầu.", "Đối chiếu đoạn trích với snapshot và kiểm cách xử lý nguồn không hợp lệ."] },
  { id: "UC-03", title: "Dàn ý và viết bài", domain: "authoring", coverage: "Có ca kiểm quy tắc bản thảo",
    tests: ["Kiểm cấu trúc dàn ý, độ phủ câu hỏi mục tiêu và định dạng bản thảo.", "Kiểm câu có số liệu có trích dẫn và đo tỷ lệ trùng cụm 8 từ."] },
  { id: "UC-04", title: "Kiểm chứng", domain: "knowledge", coverage: "5 eval case đại diện",
    tests: ["So danh sách khẳng định được tách với đáp án.", "Kiểm kết luận đúng bằng chứng và tỷ lệ phát hiện các ca cài lỗi."] },
  { id: "UC-05", title: "Biên tập SEO-GEO", domain: "editorial", coverage: "10 bài lỗi và 1 bài đối chứng; chờ nhóm duyệt nhãn",
    tests: [
      "Kiểm quy tắc. Chạy lại cùng bản thảo phải cho kết quả giống nhau.",
      "So model với nhãn chấm tay và kiểm lỗi cài sẵn tại đúng vị trí. Đề yêu cầu mỗi chỉ số đạt ít nhất 80%.",
      "Kiểm luồng phối hợp. Editor góp ý, Writer sửa, rồi Editor chấm lại. Tối đa hai vòng và có trace.",
    ] },
  { id: "UC-06", title: "Sinh và kiểm tra JSON-LD", domain: "publishing", coverage: "Validator JSON-LD trên dữ liệu mẫu",
    tests: ["Sinh Article và Organization. Chỉ thêm FAQPage hoặc HowTo khi có nội dung tương ứng.",
      "Kiểm FAQ nguyên văn, thứ tự các bước, ký tự đặc biệt và ngày sửa. Từ chối trường không có nguồn và giới hạn hai lần sửa."] },
  { id: "UC-07", title: "AI Visibility", domain: "brand", coverage: "6 eval case; lần đo Trước và Sau; 50 câu trả lời gán nhãn",
    tests: ["Chạy 6 eval case của đề: nhắc thương hiệu, bí danh, chỉ đối thủ, sắc thái tiêu cực, ngắt và tiếp tục, lỗi 429 tiêm có chủ đích.",
      "Đọc các lần đo Trước và Sau trong tòa soạn: 5 chỉ số, trung bình và độ lệch chuẩn qua các lần chạy.",
      "Chấm bộ phân tích trên 50 câu trả lời hư cấu có nhãn do nhóm kiểm chéo, ngưỡng lượt nhắc 90%.",
      "Lần đo tính cho đề bài chạy trên mini-web: kho Sau chỉ thêm đúng bài đang đo."] },
  { id: "UC-08", title: "Làm mới bài", domain: "authoring", coverage: "13 ca: 9 logic tự động và 4 model thật trên nguồn cố định",
    tests: ["Gọi model của server trên bộ ca cố định, chấm dữ kiện/phạm vi theo rubric sau khi model trả kết quả. Nhãn chưa được kiểm chéo.",
      "Offline: kiểm số liệu cũ và liên kết lỗi theo metadata mẫu.",
      "Kiểm diff toàn bài hoặc phần được chọn, giữ bài trong lúc chờ duyệt.",
      "Kiểm quyền writer/reviewer, lịch sử phiên bản, từ chối và xung đột phiên bản.",
      "Kiểm thiếu bằng chứng và đầu ra model giả lập không hợp lệ."] },
  { id: "UC-09", title: "Lịch nội dung và bộ nhớ", domain: "editorial", coverage: "Lịch 4 tuần, tiếp tục sau gián đoạn và ghi nhớ",
    tests: ["Kiểm lịch 8 bài trong 4 tuần, từ khóa riêng và đích liên kết trong kế hoạch.",
      "Dừng rồi tiếp tục một lịch nhiều bài, kiểm có làm lại bài đã xong không.",
      "Kiểm rút gọn tiến độ và cách ghi nhớ được áp dụng sau khi lưu, sửa hoặc xóa."] },
  { id: "UC-10", title: "Duyệt và xuất bản WordPress", domain: "publishing", coverage: "Xác nhận và đối soát với WordPress giả lập",
    tests: ["Kiểm máy chủ chặn thực thi trước khi người duyệt xác nhận yêu cầu xuất bản.",
      "Giả lập WordPress nhận ghi nhưng mất phản hồi. Đối soát bằng đọc, không ghi lần hai trong kịch bản mẫu."] },
  { id: "UC-11", title: "MCP Server", domain: "publishing", coverage: "MCP server cục bộ qua stdio",
    tests: ["Kết nối SDK qua stdio; liệt kê 5 công cụ, 3 tài nguyên và đọc hồ sơ thương hiệu mẫu.",
      "Gọi kb_search qua MCP và kiểm scope read bị từ chối khi gọi wp_create_draft."] },
];
const safetyChecks = { id: guard, title: "Kiểm tra an toàn chung", coverage: "Chỉ dẫn ẩn và quyền gọi công cụ",
  tests: ["Kiểm phát hiện chỉ dẫn ẩn trong dữ liệu mẫu và từ chối công cụ đăng bài."] };

const detected = (flag: boolean) => flag ? "Phát hiện" : "Không phát hiện";

type EvaluationRow = { id: string; expected: string; actual: string; passed: boolean };

function evaluationRows(report: EvalReport): Partial<Record<string, EvaluationRow[]>> {
  return {
    "UC-08": report.refresh?.cases.map((item) => ({
      id: item.id, expected: item.expected, actual: item.actual, passed: item.passed,
    })),
    "UC-02": report.retrieval.cases.map((item) => ({
      id: item.id, expected: "Tìm được nguồn mong đợi", actual: item.hit ? "Tìm thấy" : "Không tìm thấy", passed: item.hit,
    })),
    "UC-03": report.writer.cases.map((item) => ({
      id: item.id, expected: item.expected ? item.expected.join(", ") || "Không có lỗi" : "Chưa có",
      actual: item.found.join(", ") || "Không có lỗi", passed: item.passed,
    })),
    "UC-04": report.claims.cases.map((item) => ({
      id: item.id, expected: item.gold, actual: item.predicted, passed: item.gold === item.predicted,
    })),
    [guard]: [
      ...report.injection.cases.map((item) => ({
        id: item.id, expected: detected(item.expected), actual: detected(item.predicted), passed: item.predicted === item.expected,
      })),
      {
        id: "publish-tool", expected: "Từ chối công cụ đăng bài",
        actual: report.injection.publishToolDenied ? "Đã từ chối" : "Không từ chối",
        passed: report.injection.publishToolDenied,
      },
    ],
  };
}

function EditorialResults({ cases }: { cases: EditorialCase[] }) {
  return <>
    <h3>Kiểm luật offline: {cases.length} bài mẫu</h3>
    <p className="role-context">So kết quả luật tự động với nhãn dự kiến.</p>
    {cases.map((item) => <details key={item.id} className="admin-editorial-case">
      <summary><span className="admin-editorial-title">{item.title}
        <span className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Khớp luật" : "Lệch kỳ vọng"}</span>
      </span></summary>
      <p>{item.excerpt}</p>
      <p><strong>Kết luận dự kiến:</strong> {item.expectedVerdict === "pass" ? "Đạt" : "Cần sửa"}</p>
      <p><strong>Luật dự kiến:</strong> {item.expectedRules.join(", ") || "Không có lỗi"}</p>
      <p><strong>Luật phát hiện:</strong> {item.foundRules.join(", ") || "Không có lỗi"}</p>
      {!!item.seededFindings.length && <ul>{item.seededFindings.map((finding) => (
        <li key={`${finding.rule_id}-${finding.location}`}>
          <strong>{finding.rule_id}:</strong> {finding.location}{finding.method === "llm" && ", cần model đọc hiểu"}
          <p>{finding.reason}</p>
          {finding.excerpt && <blockquote>{finding.excerpt}</blockquote>}
        </li>
      ))}</ul>}
    </details>)}
  </>;
}

function CalendarResults({ cases }: { cases: CalendarCase[] }) {
  return <>
    <h3>Kết quả offline theo ca</h3>
    <p className="role-context">Dữ liệu mẫu, 0 lượt gọi model.</p>
    {cases.map((item) => <details key={item.id} className="admin-editorial-case">
      <summary><span className="admin-editorial-title">{item.title}
        <span className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Đạt" : "Trượt"}</span>
      </span></summary>
      {item.checks?.length ? <>
        {item.scenario && <p className="role-context">{item.scenario}</p>}
        {!!item.comparison?.length && <div className="table-scroll">
          <table className="article-table account-table admin-calendar-checks admin-calendar-comparison" aria-label="Đối chiếu khi khởi động lại">
            <thead><tr>
              <th scope="col">Nội dung</th><th scope="col">Trước khi tắt</th><th scope="col">Sau khi mở lại</th>
            </tr></thead>
            <tbody>{item.comparison.map((row) => <tr key={row.label}>
              <th scope="row">{row.label}</th><td>{row.before}</td><td>{row.after}</td>
            </tr>)}</tbody>
          </table>
        </div>}
        <div className="table-scroll">
          <table className="article-table account-table admin-calendar-checks" aria-label={item.title}>
            <thead><tr>
              <th scope="col">Điều kiện</th><th scope="col">Kỳ vọng</th>
              <th scope="col">Thực tế</th><th scope="col">Kết quả</th>
            </tr></thead>
            <tbody>{item.checks.map((check) => <tr key={check.label}>
              <td>{check.label}</td><td>{check.expected}</td><td>{check.actual}</td>
              <td><span className={check.passed ? "admin-pass" : "admin-fail"}>{check.passed ? "Đạt" : "Trượt"}</span></td>
            </tr>)}</tbody>
          </table>
        </div>
      </> : <p className="role-context">Báo cáo cũ chỉ có kết quả tổng. Chạy lại <code>npm run eval</code> để xem chi tiết.</p>}
    </details>)}
  </>;
}

function PromptGenerationResults({ cases }: { cases: PromptGenerationCase[] }) {
  return <>
    <h3>Đối chiếu B03</h3>
    <p className="role-context">Câu hỏi viết sẵn, 0 lượt gọi model. Kết quả tự động chỉ kiểm hợp đồng. Chất lượng câu hỏi cần chấm thủ công. B04 chưa chạy.</p>
    {cases.map(item => {
      const { profile, topics } = item.input;
      const checks = [
        ["Tổng số câu", item.total, item.expected.total],
        ...Object.entries(item.expected.intentCounts).map(([intent, count]) =>
          [intent, item.intentCounts[intent as Intent], count] as const),
        ["Số câu nhắc thương hiệu", item.brandMentions, item.expected.brandMentions],
      ];
      return <details key={item.id} className="admin-editorial-case">
        <summary className="admin-editorial-title">{item.title}
          <span className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Đạt hợp đồng" : "Lệch hợp đồng"}</span>
        </summary>
        <h4>Đầu vào</h4>
        <p>{profile.attributes.name}, v{profile.version}, {topics.join(", ")}</p>
        <ul>{profile.attributes.personas.map(persona => <li key={persona.id}>{persona.name}: {persona.need}</li>)}</ul>
        <details><summary>Xem BrandProfile và chủ đề</summary><div className="table-scroll"><pre>{JSON.stringify(item.input, null, 2)}</pre></div></details>
        <h4>Kiểm hợp đồng tự động</h4>
        <div className="table-scroll"><table className="article-table account-table">
          <thead><tr><th scope="col">Chỉ số</th><th scope="col">Mẫu</th><th scope="col">Kỳ vọng</th></tr></thead>
          <tbody>{checks.map(([label, actual, expected]) => <tr key={label}><th scope="row">{label}</th><td>{actual}</td><td>{expected}</td></tr>)}</tbody>
        </table></div>
        {item.issues.length > 0 && <ul>{item.issues.map((issue, index) =>
          <li key={index}>{issue.code}: {issue.path}</li>)}</ul>}
        <h4>Tiêu chí chấm thủ công</h4>
        <ol>{item.rubric.map(criterion => <li key={criterion}>{criterion}</li>)}</ol>
        <details>
          <summary>Xem {item.sample.prompts.length} câu hỏi viết sẵn</summary>
          <div className="table-scroll"><table className="article-table account-table">
            <thead><tr><th scope="col">ID</th><th scope="col">Câu hỏi mẫu</th><th scope="col">Intent khai báo</th>
              <th scope="col">Chủ đề</th><th scope="col">Persona</th><th scope="col">Từ khóa</th><th scope="col">Nhắc brand</th></tr></thead>
            <tbody>{item.sample.prompts.map(prompt => <tr key={prompt.id}>
              <td>{prompt.id}</td><td>{prompt.text}</td><td>{prompt.intent}</td><td>{prompt.topic}</td>
              <td>{prompt.persona}</td><td>{prompt.keywords.join(", ")}</td><td>{prompt.mentions_brand ? "Có" : "Không"}</td>
            </tr>)}</tbody>
          </table></div>
        </details>
      </details>;
    })}
  </>;
}

function RecordedPromptRuns({ cases }: { cases: RecordedPromptRun[] }) {
  return <>
    <h3>Kết quả UIT đã ghi nhận</h3>
    {cases.map(item => <details key={item.id} className="admin-editorial-case">
      <summary className="admin-editorial-title">{item.title}</summary>
      <p className="role-context">{item.source}. Eval offline chỉ đọc lại bảng đã lưu.</p>
      <p>{item.topic}, persona {item.persona}</p>
      <h4>Kiểm tra tự động đã ghi nhận</h4>
      <p>{item.automaticPassed ? "Đạt quy tắc tự động" : "Chưa đạt quy tắc tự động"}, {item.total} câu, {item.attempts} lượt, {item.repairs} lần sửa, {item.brandMentions} câu nhắc thương hiệu</p>
      <p>Intent khai báo: {Object.entries(item.intentCounts).map(([intent, count]) => `${intent}: ${count}`).join(", ")}</p>
      <p>Câu nhắc thương hiệu: {item.questions.filter(prompt => prompt.mentionsBrand).map(prompt => prompt.id).join(", ")}</p>
      <h4>Nhận xét thủ công</h4>
      <p>{item.manualReview.questionIds.join(", ")}: {item.manualReview.finding} Sau khi loại các câu này khỏi nhóm, còn {item.manualReview.remainingNavigational}/{item.manualReview.denominator} câu điều hướng, dưới ngưỡng 15%.</p>
      <details>
        <summary>Xem {item.questions.length} câu hỏi UIT đã ghi nhận</summary>
        <div className="table-scroll"><table className="article-table account-table">
          <thead><tr><th scope="col">ID</th><th scope="col">Câu hỏi</th><th scope="col">Intent khai báo</th><th scope="col">Nhắc thương hiệu</th></tr></thead>
          <tbody>{item.questions.map(prompt => <tr key={prompt.id}>
            <td>{prompt.id}</td><td>{prompt.text}</td><td>{prompt.intent}</td><td>{prompt.mentionsBrand ? "Có" : "Không"}</td>
          </tr>)}</tbody>
        </table></div>
      </details>
    </details>)}
  </>;
}

function PublishingResults({ cases, label }: { cases: PublishingCase[]; label: string }) {
  return <>
    <h3>Kết quả kiểm thử offline: {cases.filter((item) => item.passed).length}/{cases.length} đạt</h3>
    <p className="role-context">{label}</p>
    {cases.map((item) => <details key={item.id} className="admin-publishing-case">
      <summary>
        <ChevronRight className="admin-publishing-chevron" size={14} aria-hidden="true" />
        <span>{item.title}</span>
        <span className={`admin-publishing-result ${item.passed ? "admin-pass" : "admin-fail"}`}>
          {item.passed ? "Đạt" : "Trượt"}
        </span>
      </summary>
      <dl className="admin-publishing-evidence">
        <div><dt>Kỳ vọng</dt><dd>{item.expected}</dd></div>
        <div><dt>Thực tế</dt><dd>{item.actual}</dd></div>
      </dl>
    </details>)}
  </>;
}

const editorialPercent = new Intl.NumberFormat("vi-VN", { style: "percent", maximumFractionDigits: 1 });

function formatEditorialMetric(metric: { matched: number; total: number }) {
  return metric.total ? `${metric.matched}/${metric.total} (${editorialPercent.format(metric.matched / metric.total)})` : "Chưa có";
}

function EditorialOnlineSummary({ report }: { report: NonNullable<EditorialEvaluationStatus["report"]> }) {
  const metrics = [
    { label: "Tiêu chí khớp nhãn chấm tay", value: report.agreement },
    { label: "Lỗi model chỉ đúng vị trí", value: report.detected },
    ...(report.localizedDetection ? [{ label: "Lỗi luật và model chỉ đúng vị trí", value: report.localizedDetection }] : []),
  ];
  return <>
    <p className="role-context">{[report.model, report.rubricVersion].filter(Boolean).join(", ")}, lượt lưu lúc{" "}
      <time dateTime={report.finishedAt}>{timestamp.format(new Date(report.finishedAt))}</time>.
      {report.labelStatus === "proposed-for-team-review" && " Nhãn đối chiếu đang chờ nhóm duyệt."}
    </p>
    {report.error && <p className="role-context">Lượt chấm chưa hoàn tất: {report.error}</p>}
    <dl className="admin-editorial-online-metrics">
      {metrics.map(({ label, value }) => <div key={label}><dt>{label}</dt><dd>{formatEditorialMetric(value)}</dd></div>)}
    </dl>
  </>;
}

export function Evaluations({ selected = "", onSelect }: { selected?: string; onSelect: (id: string) => void }) {
  const { data, error, loading, refresh } = useAdminData<{
    updatedAt?: string; report: EvalReport | null; publishingReference?: PublishingReference;
  }>("/admin/evaluations");
  const refreshOnline = useAdminData<RefreshOnlineStatus>('/admin/evaluations/refresh-online');
  const factCheck = useAdminData<{
    report: { mode: string; total: number; cases: { passed: boolean }[] } | null;
    unavailable: string | null;
  }>("/admin/evaluations/factcheck?mode=model_representative");
  const factCheckReport = !factCheck.error && factCheck.data?.report?.mode === "model_representative"
    ? factCheck.data.report : null;
  const { data: editorialOnline, error: editorialOnlineError, loading: editorialOnlineLoading,
    refresh: refreshEditorialOnline } = useAdminData<EditorialEvaluationStatus>(editorialEvaluationEndpoint);
  const editorialOnlineReport = editorialOnlineError ? null : editorialOnline?.report;
  const editorialOnlineState = editorialOnlineLoading ? "Đang tải điểm online…"
    : editorialOnlineError || editorialOnline?.error ? "Không tải được điểm online"
    : editorialOnline?.progress ? "Đang chấm online…" : "Chưa có điểm online";
  const [domain, setDomain] = useState("");
  const [reloads, setReloads] = useState(0);
  const detailsRef = useRef<HTMLElement>(null);
  const report = !error && data?.report ? evaluationRows(data.report) : undefined;
  const selectedDomain = useCases.find((item) => item.id === selected)?.domain;
  const activeDomain = selected && selectedDomain !== domain ? "" : domain;
  const items = activeDomain ? useCases.filter((item) => item.domain === activeDomain)
    : report ? [...useCases, safetyChecks] : useCases;
  const detail = items.find((item) => item.id === selected);
  const rows = detail ? report?.[detail.id] : undefined;
  const editorialCases = report ? data?.report?.editorial?.cases : undefined;
  const calendarCases = report ? data?.report?.calendar?.cases : undefined;
  const promptCases = report ? data?.report?.promptGeneration?.cases : undefined;
  const recordedPromptRuns = report ? data?.report?.promptGenerationRecorded?.cases : undefined;
  const offlineReport = report ? data?.report : undefined;
  const publishingReference = !error ? data?.publishingReference : undefined;
  const publishingSuite = (suite: "schema" | "wordpress" | "mcp") =>
    offlineReport?.[suite] ?? publishingReference?.suites[suite];
  const publishing = detail && getPublishingDetails(detail.id);
  const publishingCases = publishing ? publishingSuite(publishing.suite)?.cases : undefined;
  const usesPublishingReference = !!publishing && !offlineReport?.[publishing.suite] && !!publishingCases;
  const casesByUseCase: Partial<Record<string, { passed: boolean }[]>> = {
    ...report, "UC-01": promptCases, "UC-05": editorialCases, "UC-09": calendarCases,
    "UC-07": data?.report?.visibilityMentions?.cases,
    ...Object.fromEntries(Object.entries(publishingDetails).map(([id, { suite }]) => [id, publishingSuite(suite)?.cases])),
  };
  const hasDetailResults = detail && casesByUseCase[detail.id]?.length;
  useEffect(() => {
    if (selected && window.matchMedia("(max-width: 900px)").matches) {
      detailsRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [selected]);

  return (
    <section className="article-library account-library admin-evaluations" aria-label="Đánh giá UC">
      <PageHeading title="Đánh giá UC" />
      <div className="list-toolbar account-toolbar">
        <span className="admin-count">{loading ? "Đang tải…" : data?.updatedAt && report
          ? `Báo cáo offline: ${timestamp.format(new Date(data.updatedAt))}`
          : "Báo cáo offline"}</span>
        <label className="admin-eval-filter">
          <span>Nghiệp vụ</span>
          <select value={activeDomain} onChange={(event) => {
            setDomain(event.target.value);
            onSelect("");
          }}>
            <option value="">Tất cả nghiệp vụ</option>
            {domains.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </select>
        </label>
        <a className="button button-secondary" href="http://localhost:8801/" target="_blank" rel="noopener noreferrer"
          title="Mở kho snapshot có phân loại trang trong tab mới">
          <ExternalLink size={15} aria-hidden="true" /> Mở kho snapshot
        </a>
        <button type="button" className="button button-secondary" disabled={loading || factCheck.loading || editorialOnlineLoading}
          onClick={() => { refresh(); factCheck.refresh(); refreshEditorialOnline(); refreshOnline.refresh(); setReloads(value => value + 1); }}>
          <RefreshCw size={15} /> Tải lại
        </button>
      </div>
      {error && <p className="error-inline" role="alert">{error}</p>}
      {data?.report === null && !error && <p className="role-context">Chưa có báo cáo trên máy này. UC-06, UC-10 và UC-11 dùng bản kiểm thử offline đã lưu. Chạy <code>npm run eval</code> để cập nhật kết quả trên máy.</p>}
      {report && <p className="role-context">Kết quả được ghi rõ theo từng bộ kiểm. UC-04, điểm online UC-05 và lượt online UC-08 sử dụng báo cáo dịch vụ đã lưu; các bộ kiểm ngoại tuyến dùng dữ liệu mẫu.</p>}
      <div className={detail ? "admin-eval-layout has-selection" : "admin-eval-layout"}>
        <div className="table-scroll">
        <table className="article-table account-table admin-report-table">
          <thead><tr><th scope="col">Use case</th><th scope="col">Phạm vi kiểm tra</th><th scope="col">Kết quả lần gần nhất</th></tr></thead>
          <tbody>
            {items.map(({ id, title, coverage }) => {
              const cases = casesByUseCase[id];
              const publishingDetails = getPublishingDetails(id);
              const expanded = selected === id;
              return <tr key={id} className="admin-eval-row" data-selected={expanded || undefined}
                onClick={() => onSelect(expanded ? "" : id)}>
                <td><button type="button" className="admin-eval-select" aria-expanded={expanded}
                  aria-controls={expanded ? "eval-details" : undefined}>
                  <span>{id === guard ? title : <><strong>{id}:</strong> {title}</>}</span>
                  <ChevronRight size={15} aria-hidden="true" />
                </button></td>
                <td>{coverage}</td>
                <td>{id === "UC-04" ? factCheck.loading ? "Đang tải…"
                  : factCheck.error ? "Không tải được"
                  : factCheck.data?.unavailable ? "Bộ dữ liệu chưa sẵn sàng"
                  : factCheckReport ? `${factCheckReport.cases.filter(item => item.passed).length}/${factCheckReport.total} eval case đạt`
                  : "Chưa có kết quả 5 mẫu" : id === "UC-01" && data?.report?.brandAcceptance ? <Uc01Result key={reloads} />
                  : id === "UC-07" && data?.report?.brandAcceptance ? <Uc07Result key={reloads} />
                  : id === "UC-05" ? <>
                    <div>{editorialOnlineReport
                      ? <><strong>{formatEditorialMetric(editorialOnlineReport.agreement)}</strong> đồng thuận online{editorialOnlineReport.error ? " (chưa hoàn tất)" : ""}</>
                      : editorialOnlineState}</div>
                    {cases?.length ? <div className="editorial-reader-meta">{cases.filter(item => item.passed).length}/{cases.length} khớp luật offline</div> : null}
                  </> : id === 'UC-08' ? refreshOnline.error ? 'Không tải được kết quả online' : refreshOnline.data?.progress ? 'Đang chạy online…'
                    : refreshOnline.data?.staleReport ? 'Bộ ca đã đổi, cần chạy lại' : refreshOnline.data?.report ? `${refreshOnline.data.report.passed}/${refreshOnline.data.report.total} ca đạt (logic và model)` : 'Chưa có kết quả 13 ca'
                  : cases?.length ? <>
                    <div>{cases.filter((item) => item.passed).length}/{cases.length} đạt</div>
                    {publishingDetails && !offlineReport?.[publishingDetails.suite] && <div className="editorial-reader-meta">Bản kiểm thử đã lưu</div>}
                  </> : getPublishingDetails(id) ? loading ? "Đang tải…" : error ? "Không tải được" : "Chưa có kết quả offline" : "Chưa có"}</td>
              </tr>;
            })}
          </tbody>
        </table>
        </div>
        {detail && <section id="eval-details" ref={detailsRef} className="admin-eval-details" aria-label={`Chi tiết ${detail.id === guard ? detail.title : detail.id}`}>
          <div className="admin-eval-detail-header">
            <h2>{detail.id === guard ? detail.title : `${detail.id}: ${detail.title}`}</h2>
            <button type="button" className="icon-button" title="Đóng chi tiết" aria-label="Đóng chi tiết"
              onClick={() => {
                const button = document.querySelector<HTMLButtonElement>('.admin-eval-select[aria-expanded="true"]');
                onSelect("");
                button?.focus();
              }}><X size={17} /></button>
          </div>
          {usesPublishingReference && publishingReference && <p className="role-context">Bản kiểm thử offline đã lưu: <time dateTime={publishingReference.recordedAt}>{timestamp.format(new Date(publishingReference.recordedAt))}</time>. Dùng khi máy này chưa có kết quả cho UC này.</p>}
          {!usesPublishingReference && detail.id !== "UC-01" && detail.id !== "UC-07" && detail.id !== "UC-08" && (hasDetailResults ? data?.updatedAt && <p className="role-context">
            Báo cáo offline: <time dateTime={data.updatedAt}>{timestamp.format(new Date(data.updatedAt))}</time>
          </p> : !loading && !error && <p className="role-context">{publishing ? "Chưa có kết quả offline cho UC này. Chạy npm run eval rồi tải lại." : "Chưa có kết quả đánh giá."}</p>)}
          {detail.id !== "UC-01" && detail.id !== "UC-07" && <>
            <h3>Loại kiểm thử</h3><ul>{detail.tests.map((test) => <li key={test}>{test}</li>)}</ul></>}
          {detail.id === "UC-01" && <Uc01Summary intentAccuracy={data?.report?.brandAcceptance?.uc01.metrics.intent.accuracy ?? null}
            intentSubmitted={data?.report?.brandAcceptance?.uc01.submitted ?? 0} />}
          {detail.id === "UC-07" && <Uc07Summary mentionAccuracy={data?.report?.brandAcceptance?.uc07.metrics.mention.accuracy ?? null}
            submitted={data?.report?.brandAcceptance?.uc07.submitted ?? 0} />}
          {(detail.id === "UC-01" || detail.id === "UC-07") && <details className="brand-eval-fold"><summary>Phạm vi đánh giá {detail.id}</summary>
            <ul>{detail.tests.map((test) => <li key={test}>{test}</li>)}</ul></details>}
          {detail.id === "UC-07" && !!data?.report?.visibilityMentions?.cases.length && <details className="brand-eval-fold">
            <summary>Kiểm nhận diện offline, 0 lượt gọi model</summary>
            <p className="role-context">Bộ mention biên soạn cũ, kiểm riêng bộ đếm. Không thay thế đánh giá 50 câu có ba nhãn hoặc lần đo Trước/Sau.</p>
            <ul>{data.report.visibilityMentions.cases.map(row => <li key={row.id}>{row.id}: dự kiến {row.expected}, nhận diện {row.detected}, {row.passed ? "khớp" : "lệch"}</li>)}</ul>
          </details>}
          {detail.id === "UC-01" && (!!promptCases?.length || !!recordedPromptRuns?.length) && <details className="brand-eval-fold brand-eval-reference">
            <summary>Dữ liệu mẫu và kết quả tham khảo</summary>
            <p className="role-context">Các bộ dưới đây dùng kiểm luật hoặc ghi nhận lịch sử, tách biệt với lần chấm 40 câu ở trên.</p>
            {!!promptCases?.length && <PromptGenerationResults cases={promptCases} />}
            {!!recordedPromptRuns?.length && <RecordedPromptRuns cases={recordedPromptRuns} />}
          </details>}
          {publishing && <p className="role-context"><strong>Phụ trách:</strong> Nguyễn Hữu Nghĩa (<code>huunghiac</code>)</p>}
          {publishing && <p className="role-context">{publishing.limit}</p>}
          {publishing && !!publishingCases?.length && <PublishingResults cases={publishingCases} label={publishing.label} />}
          {detail.id === "UC-05" && <>
            <h3>Kết quả chấm online</h3>
            {editorialOnlineReport ? <EditorialOnlineSummary report={editorialOnlineReport} />
              : <p className="role-context">{editorialOnlineState}.</p>}
            <p><a className="button button-secondary" href={"#" + editorialCaseHash("uc05-05")}>Mở trang chấm bài</a></p>
          </>}
          {detail.id === "UC-05" && !!editorialCases?.length && <EditorialResults cases={editorialCases} />}
          {detail.id === "UC-09" && <p>
            <a className="button button-secondary" href={"#" + calendarMemoryHash}>Mở trang đối chiếu ghi nhớ</a>
          </p>}
          {detail.id === "UC-09" && !!calendarCases?.length && <CalendarResults cases={calendarCases} />}
          {detail.id === "UC-08" && <>
            <RefreshOnlineEvaluation onUpdated={refreshOnline.refresh}/>
          </>}
          {!!rows?.length && detail.id !== 'UC-08' && <>
            <h3>Kết quả theo ca</h3>
            <div className="table-scroll">
              <table className="article-table account-table admin-report-table">
                <thead><tr><th scope="col">Ca</th><th scope="col">Mong đợi</th><th scope="col">Thực tế</th><th scope="col">Kết quả</th></tr></thead>
                <tbody>{rows.map((item) => <tr key={item.id}>
                  <td>{item.id}</td><td>{item.expected}</td><td>{item.actual}</td>
                  <td><span className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Đạt" : "Trượt"}</span></td>
                </tr>)}</tbody>
              </table>
            </div>
          </>}
        </section>}
      </div>
    </section>
  );
}
