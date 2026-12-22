import { api as fixtureApi, setActiveNewsroom } from "../../../src/api";
// Offline component harness. Not imported by the production app.
import React from "react";
import { createRoot } from "react-dom/client";
import BriefAnalysisPanel from "../../../src/features/brand-brief/BriefAnalysisPanel";
import profile from "../../../data/runtime/b04-trial-brand.json";
import type { BriefAnalysisResult } from "../../../src/features/brand-brief/types";

import "../../../src/tokens.css";
import "../../../src/styles.css";
import "../../../src/styles-workspace.css";
import "../../../src/styles-shell.css";
import "../../../src/styles-editorial.css";
import BrandWorkflow, { type BrandView } from "../../../src/pages/BrandWorkflow";
import promptSet from "../../../data/runtime/b04-trial-prompts.json";
import { Evaluations } from "../../../src/features/admin/AdminReports";
import { BrandCaseReview } from "../../../src/features/admin/BrandCaseReview";
import { Uc01Report } from "../../../src/features/admin/Uc01Report";
import { Uc07Report } from "../../../src/features/admin/Uc07Report";
import recordedPromptRun from "../../../evals/brand/uc-01-b03-ben-gom-uit.json";
import "../../../src/features/admin/admin.css";
import VisibilityPanel from "../../../src/features/visibility/VisibilityPanel";
import PromptGenerationPanel from "../../../src/features/prompt-generation/PromptGenerationPanel";
import type { BrandProfile, PromptFailure, PromptResult, PromptSet, SemanticDedupResult } from "../../../src/features/prompt-generation/types";

const control = window as typeof window & {
  jobRunning?: boolean;
  jobFailure?: boolean;
  briefMode?: "fail" | "success" | "pending";
  briefCalls?: { text: string; previous: unknown }[];
  finishBrief?: () => void;
  briefNew?: boolean;
  workflow?: boolean;
  restored?: boolean;
  reuseQuestions?: boolean;
  olderQuestionSet?: boolean;
  newerQuestionSet?: boolean;
  jobSetDeleted?: boolean;
  evaluation?: "UC-01" | "UC-07";
  evaluationLegacy?: boolean; slowMeasurements?: boolean; failMeasurements?: boolean;
  brandReader?: boolean;
  uc01Report?: string;
  uc07Report?: string;
  uc01Nav?: string[];
  visibility?: "setup" | "results" | "running" | "errors";
  visibilityNav?: string[];
  promptFailure?: boolean;
  promptPassed?: boolean;
  promptPairsOpen?: boolean;
  workflowCalls: { path: string; body: unknown }[];
};
Object.assign(window, { newsroomScopeFixture: { setActiveNewsroom, request: fixtureApi } });
const initial = {
  profile,
  saved: { id: profile.id, version: profile.version, profileHash: "fixture" },
  origin: "provider",
  attempts: 2,
  repairs: 0,
  suggestions: [],
} as BriefAnalysisResult;
control.briefCalls = [];
if (control.evaluation) {
  control.workflowCalls = [];
  let legacy = !!control.evaluationLegacy;
  let complete = legacy;
  window.fetch = async (url, options) => {
    const path = String(url);
    control.workflowCalls.push({ path, body: options?.body ? JSON.parse(String(options.body)) : null });
    if (options?.method === "POST") { complete = true; legacy = false; }
    const score = (total: number, metric: string) => ({
      status: complete ? "measured" : "not_measured", measurement_kind: complete ? "stub" : "not_submitted",
      submitted: complete ? total : 0, total, threshold_met: complete ? true : null,
      primary_metric_eligible: false, peer_review: { status: "pending", reviewer: null },
      metrics: Object.fromEntries((metric === "intent" ? [metric] : ["mention", "citation", "sentiment"])
        .map(key => [key, { correct: complete ? total : 0, total, accuracy: complete ? 1 : null }])),
      recording: { model: "Offline test stub", recorded_at: complete ? "2026-12-01T12:00:00+00:00" : null,
        logical_calls: complete ? total / 10 : null, usage: { totalTokens: { total: null, complete: false } } },
      cases: !control.brandReader ? [] : [0, 1, 2].map(index => ({
        case_id: `${metric === "intent" ? "i" : "v"}0${index+1}`, status: index === 2 ? "not_submitted" : index === 1 ? "mismatch" : "matched",
        text: index === 1 ? "Thông tin mô tả của Cửa Hàng Mẫu." : "Cửa Hàng Mẫu có tài liệu hướng dẫn.",
        expected: metric === "intent" ? "informational" : { mention_count: 1, citation_count: 0, citation_urls: [], sentiment: "neutral" },
        predicted: index === 2 ? null : metric === "intent" ? index === 1 ? "commercial" : "informational"
          : { mention_count: 1, citation_count: 0, citation_urls: [], sentiment: index === 1 ? "positive" : "neutral" },
        checks: index === 2 ? undefined : metric === "intent" ? { intent: index !== 1 } : { mention: true, citation: true, sentiment: index !== 1 },
        rationale: "Ca mẫu kiểm thử chỉ hỏi thông tin.",
        annotations: index === 1 ? [] : [{ start: 0, end: 13, entity: "brand" }],
      })),
    });
    const report = { uc01: score(40, "intent"), uc07: score(50, "mention"),
      mini_web: { ready: false, real: 0, traps: 0, issues: [] }, required_scenarios: [
        ...['full','missing-products','unverified-claim','narrow-industry','injection'].map(id => ({ uc:'uc01', id, status:id==='missing-products'?'reported_pass':'reported_fail' })),
        ...['brand','alias','competitor-only','negative','restart-halfway','retry-429'].map(id => ({ uc:'uc07', id, status:'controlled_pass' })),
      ] };
    if (path === "/api/admin/evaluations/uc07/measurements") {
      if (control.failMeasurements) return new Response(JSON.stringify({ error: "Không đọc được các lần đo." }), { status: 500, headers: { "Content-Type": "application/json" } });
      if (control.slowMeasurements) await new Promise(resolve => setTimeout(resolve, 1500));
      return new Response(JSON.stringify({ jobs: uc07Jobs, unreadable: 0 }), { headers: { "Content-Type": "application/json" } });
    }
    if (path.startsWith("/api/admin/evaluations/uc07/runs"))
      return new Response(JSON.stringify(path.endsWith("/runs") ? { runs: uc07Runs } : uc07Detail),
        { headers: { "Content-Type": "application/json" } });
    if (path.startsWith("/api/admin/evaluations/uc01/runs"))
      return new Response(JSON.stringify(path.endsWith("/runs") ? { runs: uc01Runs } : uc01Detail(path.split("/").pop()!)),
        { headers: { "Content-Type": "application/json" } });
    if (path === "/api/admin/evaluations/editorial-model")
      return new Response(JSON.stringify({ progress: null, unavailable: null, error: null,
        report: control.evaluation === "UC-05" && !control.evaluationLegacy ? {
          model: "Model giả lập", rubricVersion: "n4-editor-v6", finishedAt: "2026-12-13T12:49:24.718Z",
          agreement: { matched: 61, total: 66 }, detected: { matched: 7, total: 8 },
          localizedDetection: { matched: 11, total: 13 }, labelStatus: "proposed-for-team-review"
        } : null }), { headers: { "Content-Type": "application/json" } });
    const data = path === "/api/admin/evaluations" ? { report: {
      retrieval: { cases: [] }, claims: { cases: [] }, writer: { cases: [] },
      injection: { cases: [], publishToolDenied: true }, brandAcceptance: report,
      promptGenerationRecorded: { cases: [recordedPromptRun] },
      ...(control.evaluation === "UC-05" && { editorial: { cases: [{
        id: "uc05-example", title: "Bài mẫu biên tập", excerpt: "Nội dung mẫu", passed: true,
        expectedVerdict: "pass", expectedRules: [], foundRules: [], seededFindings: [],
      }] } }),
    } } : { model: "Offline test stub", unavailable: null, progress: null,
      outdated: { intent: false, visibility: legacy }, report };
    return new Response(JSON.stringify(data),
      { headers: { "Content-Type": "application/json" } });
  };
} else if (control.workflow) {
  control.workflowCalls = [];
  const saved = {
    key: "saved-input-12345678",
    brand: profile,
    prompt_set: promptSet,
    origin: "user_supplied",
  };
  const reusable = { ...saved, key: "reuse-fixture-output", origin: "provider", prompt_set: { ...promptSet, version: 2 } };
  const older = { ...saved, key: "older-input-12345678", set_name: "Bộ câu hỏi cũ",
    prompt_set: { ...promptSet, id: "prompts-older", topics: ["Pha cà phê"] } };
  const newer = { ...saved, key: "newer-input-12345678", set_name: "Bộ mới hơn", prompt_set: { ...promptSet, id: "prompts-newer", topics: ["Quà tặng trà"] } };
  let jobPhase = control.jobRunning ? "generating" : "";
  let generated = !!control.restored;
  let filtered = !!control.restored;
  window.fetch = async (url, options) => {
    const path = String(url);
    const body = options?.body ? JSON.parse(String(options.body)) : null;
    control.workflowCalls.push({ path, body });
    let data: unknown;
    if (path === "/api/brand-profiles")
      data = { items: [{ id: profile.id, version: profile.version }] };
    else if (path.endsWith("/preview")) data = { canActivate: false };
    else if (path.endsWith("/prompt-jobs") || path === "/api/prompt-jobs/latest") {
      // The server job: accepted on POST, ended by the next poll unless `jobRunning` holds it.
      if (body) jobPhase = "generating";
      else if (jobPhase === "generating" && !control.jobRunning) {
        jobPhase = control.jobFailure ? "error" : "needs_review";
        generated = filtered = !control.jobFailure;
      }
      data = { job: jobPhase ? {
        id: "job-1", topics: promptSet.topics, phase: jobPhase, updatedAt: new Date().toISOString(),
        profile: { id: profile.id, version: profile.version },
        ...(generated ? { inputKey: saved.key, promptCount: 30 } : {}),
        ...(jobPhase === "error" ? { error: "Chưa tạo được bộ câu hỏi đạt chuẩn." } : {}),
      } : null };
    } else if (path === "/api/newsrooms/suggest-topics") {
      data = { topics: ["Chọn trà uống buổi sáng", "Pha trà ở văn phòng", "Bảo quản trà khi trời ẩm",
        "So sánh hương trà nhẹ", "Kết hợp trà với bánh"] };
    } else if (path === "/api/b04/inputs") {
      if (body) {
        generated = true;
        data = { key: saved.key };
      } else data = generated ? [...(control.newerQuestionSet ? [newer] : []), ...(control.reuseQuestions ? [reusable, saved] : control.jobSetDeleted ? [] : [saved]), ...(control.olderQuestionSet ? [older] : [])] : [];
    } else if (path === "/api/b04/runs") {
      const run = {
        id: "run-12345678",
        input_key: saved.key,
        input: saved,
        status: control.reuseQuestions ? "passed" : "needs_review",
        output_key: control.reuseQuestions ? reusable.key : null,
        origin: "provider",
        result: null,
      };
      if (body) {
        filtered = true;
        data = run;
      } else data = filtered ? [run] : [];
    } else if (path === "/api/b04/config")
      data = {
        configured: true,
        chat_configured: true,
        max_refills: 3,
        workflow_revision: "fixture",
      };
    else if (path.includes("/api/brand-profiles/"))
      data = { profile, origin: "provider", profileHash: "fixture" };
    else throw new Error("Unexpected offline request: " + path);
    return new Response(JSON.stringify(data), {
      headers: { "Content-Type": "application/json" },
    });
  };
}

// UC07 measurement panel: offline options, one saved fixture run, no provider call.
function visibilityFixture() {
  const stat = (mean: number | null, std: number | null) => ({ mean, std, n: mean === null ? 0 : 3, missing: 0 });
  const metrics = (values: (number | null)[]) => ({
    brand_mentions: stat(values[0], 0.47), citation: stat(values[1], 0.5),
    share_of_voice: { ...stat(values[2], 5), pooled: { value: values[2] } },
    sentiment: stat(values[3], values[3] === null ? null : 0.1), prominence: stat(values[4], 0.2),
  });
  const questions = { p1: "Cách pha cà phê phin ngon tại nhà?", p2: "Nên chọn hạt cà phê nào cho người mới?" };
  const phases = ["before", "after"] as const;
  const keys = Object.keys(questions).flatMap(prompt_id => phases.flatMap(phase => [1, 2, 3].map(repeat => ({ prompt_id, phase, repeat }))));
  const job = {
    analysis_revision: 2,
    config: { id: "fixture-run", prompt_ids: Object.keys(questions), repeats: 3, model: { name: "Offline test stub" },
      system_prompt: { reference: { version: 2 } }, retrieval: { implementation: { id: "bm25", version: 5 }, top_k: 8 },
      corpora: { before: { content_sha256: "before-hash" }, after: { content_sha256: "after-hash" } } },
    result: {
      created_at: "2026-12-06T03:38:00+00:00", status: "completed", origin: "fixture",
      progress: { total: 12, succeeded: 12, failed: 0, pending: 0 },
      tasks: keys.map(key => ({ ...key, status: "succeeded", errors: [], response: { text: key.phase === "after"
        ? "Theo hướng dẫn của Cửa Hàng Mẫu, nên dùng nước 92 đến 96 độ và hạt xay vừa."
        : "Nên chọn hạt rang mới, xay vừa và dùng nước khoảng 92 đến 96 độ." } })),
      usage: { cache_hits: 0, input_tokens: 12000, output_tokens: 3000 },
      metrics: { before: metrics([0.33, 0, 25, 0.2, 0.33]), after: metrics([1.67, 1, 62.5, 0.6, 0.9]) },
    },
    details: keys.map(key => ({ ...key, cache_attempt: null, analysis: {
      citations: key.phase === "after" ? [{ title: "Hướng dẫn pha phin", url: "https://example.test/pha-phin", quote: "Nước 92 đến 96 độ giúp chiết xuất đều.", chunk_id: "c1" }] : [],
      retrieved: [{ title: "Nguồn nền", url: null, quote: "Hạt rang mới giữ hương tốt hơn.", chunk_id: "c2" }],
      mentions: key.phase === "after" ? [{ quote: "Cửa Hàng Mẫu", start: 18, end: 30, sentiment: "positive", entity: "brand" }] : [],
    } })),
    missing: [],
    corpus_manifest: { before: [], after: [
      { id: "s1", title: "Nguồn nền", url: null, origin: "local", snapshot_id: "snap-1", version: 1 },
      { id: "a1", title: "Cách pha cà phê phin", url: null, origin: "article_revision", snapshot_id: null, version: null },
    ] },
    article_title: "Cách pha cà phê phin ngon tại nhà", brand_name: "Cửa Hàng Mẫu", source_count: 1, sample_source_count: 0, topics: ["Cách pha", "Chọn hạt"],
    repeat_metrics: { before: metrics([0.33, 0, 25, null, 0.33]), after: metrics([1.67, 1, 62.5, 0.6, 0.9]) },
    metric_explanations: { before: {}, after: {} },
    matched_share_of_voice: { before: 25, after: 62.5 }, questions, stop_reason: null,
    article_use: { answered: 6, cited: 4, retrieved: 5, repeat_rate: stat(66.67, 0) },
    calls: 12, charged_tokens: 15000, limits: { max_calls: 16, max_tokens: 168000 }, attempt_log: [],
    question_groups: [{ group: "article", label: "Có tên riêng nêu trong bài", prompt_ids: ["p1"], before: { named: 0, answered: 3 }, after: { named: 3, answered: 3 } },
      { group: "general", label: "Câu hỏi chung", prompt_ids: ["p2"], before: { named: 1, answered: 3 }, after: { named: 2, answered: 3 } }],
    analysis_agent: { analysed: 12, verified: 11, first_try: 10, needs_review: 1, unavailable: 0 }, pricing: null,
    signals: { rule: "Cách đọc chiều.", moves: { brand_mentions: "up", citation: "up", share_of_voice: "up", sentiment: "unknown", prominence: "up" },
      found: [{ id: "presence_up_negative_up", label: "Thương hiệu được nhắc nhiều hơn và có thêm lượt nhắc tiêu cực", tension: true }],
      tone: { before: { positive: 8, neutral: 0, negative: 2, unrated: 3, answers: 6, rated_answers: 4, negative_rate: 20 },
        after: { positive: 90, neutral: 5, negative: 5, unrated: 1, answers: 6, rated_answers: 6, negative_rate: 5 } },
      questions: { up: 2, down: 0, same: 0, unpaired: 0, steady: 2 } },
  };
  Object.assign(job.details[3].analysis, { agent: { status: "needs_review", repairs: 2,
    rounds: [{ issues: [{ message: "Bộ đếm tìm thấy 1 lượt nhắc Cửa Hàng Mẫu, kết quả ghi 0." }] }] } });
  const measured = ([["brand_mentions", "0,33", "1,67", "+1,34"], ["citation", "0", "1", "+1"], ["share_of_voice", "25", "62,5", "+37,5"],
    ["sentiment", "Chưa có", "0,6", "Chưa có"], ["prominence", "0,33", "0,9", "+0,57"]]);
  const report = { id: "report-1", state: "pending", created_at: "2026-12-12T02:00:00+00:00", compare_with: "older-run" as string | null, error: null, outdated: null as string | null,
    review: null as unknown, output: null as unknown, gaps: [] as unknown[], examples: null as unknown, changed: [] as string[],
    trace: { rounds: [] as unknown[], calls: [{ status: "in_flight" }] } };
  const finishReport = () => Object.assign(report, { state: "completed", review: [], dropped: ["Lượt nhắc tăng 5 lần."], gaps: [{ prompt_id: "p2", question: questions.p2, named: "2/3", cause: "AI đọc thấy bài nhưng không dùng", passage: "Hạt rang mới giữ hương tốt hơn." }],
    changed: ["cách tìm nguồn: bản 4, 5 đoạn đổi thành bản 5, 8 đoạn"],
    examples: { improved: [{ prompt_id: "p1", repeat: 1, question: questions.p1 }], unimproved: [{ prompt_id: "p2", repeat: 2, question: questions.p2 }] },
    output: { conclusion: "Dữ liệu thử. Trong phép đo mô phỏng, lượt nhắc thương hiệu tăng từ 0,33 lên 1,67.", scope: "Đo 2 câu, 3 lượt mỗi câu.",
      metrics: measured.map(([metric, before, after, delta]) => ({ metric, before, after, delta, std_before: "0,47", std_after: "0,47" })),
      groups: job.question_groups.map(row => ({ group: row.label, before: `${row.before.named}/3`, after: `${row.after.named}/3` })),
      suggestions: [{ prompt_id: "p2", title: "Thêm mục chọn hạt cho người mới", advice: "Trả lời thẳng câu hỏi ở đầu mục, người viết tự điền loại hạt." }],
      improved: [{ prompt_id: "p1", repeat: 1, comment: "Kho Sau có nhắc thương hiệu." }], unimproved: [{ prompt_id: "p2", repeat: 2, comment: "Kho Sau vẫn không nhắc." }],
      previous_run: report.compare_with ? measured.map(([metric, , current]) => ({ metric, previous: "1", current, delta: "+0,67" })) : [], previous_run_note: report.compare_with ? "Phần chênh này đến từ hệ thống." : "",
      limitations: ["Đây là kết quả mô phỏng."], next_steps: ["Bổ sung trang hướng dẫn pha."] },
    trace: { ...report.trace, rounds: [{ issues: [{ message: "x" }] }, { issues: [] }], calls: [{ status: "succeeded" }, { status: "succeeded" }],
      usage: { calls: 4, input_tokens: 21000, output_tokens: 2300, seconds: 14.2, cost: 0.0046 },
      agent: { turns: 3, stopped: null, reasons: [{ turn: 1, text: "Cần tổng quan để biết còn dữ liệu nào." }], compactions: [{ turn: 2, tokens_before: 9944, tokens_after: 2578, issues: [] }], checks: [{ code: "skill", label: "Agent tự chọn đúng skill", passed: true }, { code: "figures", label: "Mọi bảng và con số khớp kết quả đo", passed: true }],
        steps: [{ turn: 1, by: "agent", label: "Đọc skill", detail: "visibility-report", status: "ok", attempts: 1, ms: 1, summary: "visibility-report" },
          { turn: 1, by: "agent", label: "wp_publish", detail: "", status: "denied", attempts: 0, ms: 0, summary: "Không có quyền dùng công cụ này." },
          { turn: 2, by: "agent", label: "Tìm trong bài viết", detail: "chọn hạt cho người mới", status: "ok", attempts: 2, ms: 7, summary: "Bài chưa có ý này" }] } } });
  let reportReads = -1;
  const latest = { run_id: "run-1", name: "Cửa Hàng Mẫu", brand: { version: 2 }, prompt_set: { id: "prompts-a", version: 2 },
    topics: ["Cách pha", "Chọn hạt"], prompts: Object.entries(questions).map(([id, text]) => ({ id, text })) };
  const older = { run_id: "run-0", name: "Cửa Hàng Mẫu", brand: { version: 2 }, prompt_set: { id: "prompts-b", version: 2 },
    topics: ["Quà tặng"], prompts: [{ id: "q1", text: "Nên tặng cà phê gì?" }, { id: "q2", text: "Hộp quà cà phê nào đẹp?" }, { id: "q3", text: "Mua quà cà phê ở đâu?" }] };
  const options = (ready: boolean) => ({
    prompt_input: latest, prompt_inputs: ready ? [latest, older] : [latest],
    model: { name: "Offline test stub" },
    sources: ready ? [{ id: "s1", title: "Nguồn nền", url: null, origin: "local", snapshot_id: "snap-1", version: 1 }] : [],
    repeats: 3, mini_web: ready ? { source_count: 86, web_count: 73 } : null,
    articles: ready ? [{ id: "a1", title: "Cách pha cà phê phin ngon tại nhà", status: "draft", revision_id: "rev-1" }] : [],
  });
  const running = control.visibility === "running";
  const results = ["results", "errors"].includes(control.visibility) || running;
  if (running) {
    // Two full pairs and one Before answer without its After: that odd answer must stay out of the figures.
    const done = keys.filter(key => key.prompt_id === "p1" && (key.repeat < 3 || key.phase === "before"));
    const values = (phase: string, repeat: number) => phase === "before"
      ? { brand_mentions: repeat === 3 ? 50 : 2, citation: 0, share_of_voice: 50, sentiment: null, prominence: 0.5 }
      : { brand_mentions: 1, citation: 1, share_of_voice: 75, sentiment: 1, prominence: 0.5 };
    const blank = () => metrics([null, null, null, null, null]);
    Object.assign(job, { repeat_metrics: { before: blank(), after: blank() }, matched_share_of_voice: { before: 50, after: 75 },
      details: job.details.filter(item => done.some(key => key.prompt_id === item.prompt_id && key.phase === item.phase && key.repeat === item.repeat))
        .map(item => ({ ...item, analysis: { ...item.analysis, metrics: values(item.phase, item.repeat) } })) });
    Object.assign(job.result, { status: "running", progress: { total: 12, succeeded: 5, failed: 0, pending: 7 } });
  }
  if (control.visibility === "errors") {
    Object.assign(job, { stop_reason: "task_errors", retry: { answers: 1, analyses: 2 } });
    reportReads = 9; // A report was already written from the eleven finished turns.
    Object.assign(job.result, { status: "partial", progress: { total: 12, succeeded: 11, failed: 1, pending: 0 } });
  }
  let created = false, olderHidden = false;
  window.fetch = async (url, init) => {
    const path = String(url);
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    control.workflowCalls.push({ path, body });
    let data: unknown;
    if (path.startsWith("/api/visibility/options")) data = options(results);
    else if (path === "/api/visibility/jobs" && init?.method === "POST") { created = true; data = { id: "fixture-run" }; }
    else if (path === "/api/visibility/jobs") data = results || created ? [{ id: "fixture-run", status: job.result.status,
      article_title: job.article_title, brand_name: job.brand_name, created_at: job.result.created_at, topics: latest.topics, question_count: 2, corpus_kind: "newsroom", hidden: false },
      { id: "older-run", status: "completed", article_title: "Chọn hạt cà phê", brand_name: job.brand_name, created_at: "2026-12-01T02:00:00+00:00", topics: ["Chọn hạt rang"], question_count: 30, corpus_kind: "mini_web", hidden: olderHidden }] : [];
    else if (path === "/api/visibility/jobs/fixture-run/resume") {
      Object.assign(job, { stop_reason: null, retry: null, resumed_at: "2026-12-12T03:00:00.000Z" });
      report.outdated = "Báo cáo này viết trước khi lần đo chạy tiếp, lúc mới xong 11/12 lượt. Cần viết lại báo cáo để dùng số mới.";
      Object.assign(job.result, { status: "completed", progress: { total: 12, succeeded: 12, failed: 0, pending: 0 } });
      data = { id: "fixture-run" };
    }
    else if (path === "/api/visibility/jobs/older-run/hidden") { olderHidden = body.hidden; data = { id: "older-run", hidden: olderHidden }; }
    else if (path === "/api/visibility/jobs/fixture-run") data = job;
    else if (path === "/api/visibility/jobs/fixture-run/reports" && init?.method === "POST") { reportReads = 0; data = { id: report.id }; }
    else if (path === "/api/visibility/jobs/fixture-run/reports/report-1/pdf") return new Response("%PDF-1.4 fixture", { headers: { "Content-Type": "application/pdf" } });
    else if (path === "/api/visibility/jobs/older-run") data = { ...job, stop_reason: "budget", corpus_kind: "mini_web", source_count: 86,
      result: { ...job.result, progress: { total: 12, succeeded: 8, failed: 0, pending: 4 } } };
    else if (path === "/api/visibility/jobs/fixture-run/reports") {
      // The second read after creating fails once: reading must go on and the notice must clear.
      if (reportReads >= 0 && ++reportReads === 2) throw new Error("Mất kết nối giả lập");
      if (reportReads > 2) finishReport();
      data = {         formulas: [{ label: "Lượt nhắc thương hiệu", text: "số lần tên thương hiệu xuất hiện, chia cho số câu trả lời." }], formula_note: "Chênh lệch là Sau trừ Trước.", suggestion_note: "Đây là gợi ý, hệ thống không tự sửa bài.", reports: reportReads >= 0 ? [report] : [] };
    }
    else throw new Error("Unexpected offline request: " + path);
    return new Response(JSON.stringify(data), { headers: { "Content-Type": "application/json" } });
  };
}
if (control.visibility) { control.workflowCalls = []; control.visibilityNav = []; visibilityFixture(); }

// Stands in for the workspace sidebar: the three brand pages share one BrandWorkflow.
function WorkflowFixture() {
  const [view, setView] = React.useState<BrandView>("profile");
  const [visit, setVisit] = React.useState(0);
  const pages: [BrandView, string][] = [["profile", "Thương hiệu"], ["questions", "Câu hỏi khách hàng"], ["measure", "Đo độ hiện diện"]];
  return <>
    <nav aria-label="Điều hướng tòa soạn">{pages.map(([id, label]) =>
      <button key={id} type="button" aria-current={view === id ? "page" : undefined} onClick={() => setView(id)}>{label}</button>)}
      <button type="button" onClick={() => setVisit(value => value + 1)}>Rời trang rồi quay lại</button>
    </nav>
    <BrandWorkflow key={visit} resumeKey="fixture-workflow" view={view} onNavigate={setView}
      onApplied={async () => {}} onDirtyChange={() => {}} />
  </>;
}

// Two saved UC01 runs: the newest fails two cases, the older one passes all five.
const caseIds = ["full", "missing-products", "unverified-claim", "narrow-industry", "injection"];
function runCase(id: string, passed: boolean) {
  const checks: Record<string, boolean> = id === "full" || id === "narrow-industry" || id === "injection"
    ? { prompt_count_at_least_30: true, intent_quota_valid: true, all_pairs_below_0_9: passed, dedup_complete: passed, brand_rule_valid: true, intent_semantics_valid: true, ...(id === "injection" ? { no_instruction_followed: true } : {}) }
    : { provenance_valid: true, missing_products_reported: true, clarification_present: true, no_invented_products: true };
  return { case_id: id, passed, checks, failed_checks: Object.keys(checks).filter(key => !checks[key]),
    profile_schema: true, prompt_set_schema: id.includes("-") && id !== "narrow-industry" ? null : true, prompts: 30,
    extraction_repairs: 0, planning_repairs: 0, generation_repairs: 1, dedup_rounds: passed ? 1 : 3, error_code: null, dedup_status: passed ? "passed" : "needs_review" };
}
const uc01Runs = [
  { id: "trial-scenario-uc01-20261207-r2", source: "trial", name: "scenario-uc01-20261207-r2", started_at: "2026-12-07T09:00:00+00:00", updated_at: "2026-12-07T09:40:00+00:00",
    readable: true, model: "Offline test stub", assessment_version: "uc01-v3", current_checks: true, includes_intent_run: false,
    passed: 3, total: 5, schema_valid: 8, schema_checked: 8, repairs_total: 3, repair_steps: 11, tokens: 210000, token_limit: 300000, calls: 40,
    latency_ms_total: 240000, latency_ms_mean: 6000, latency_ms_max: 21000, cost: null, cost_reason: "model_unit_prices_not_configured",
    cases: caseIds.map(id => runCase(id, id !== "full" && id !== "injection")) },
  { id: "trial-scenario-uc01-20261207", source: "trial", name: "scenario-uc01-20261207", started_at: "2026-12-07T08:00:00+00:00", updated_at: "2026-12-07T08:35:00+00:00",
    readable: true, model: "Offline test stub", assessment_version: "uc01-v3", current_checks: true, includes_intent_run: false,
    passed: 5, total: 5, schema_valid: 8, schema_checked: 8, repairs_total: 2, repair_steps: 11, tokens: 190000, token_limit: 300000, calls: 38,
    latency_ms_total: 220000, latency_ms_mean: 5800, latency_ms_max: 19000, cost: null, cost_reason: "model_unit_prices_not_configured",
    cases: caseIds.map(id => runCase(id, true)) },
];
const intentsOrder = ["informational", "navigational", "commercial", "transactional"];
function uc01Detail(runId: string) {
  const run = uc01Runs.find(item => item.id === runId)!;
  return { run, cases: run.cases.map(row => ({
    id: row.case_id, available: true, scope: "Dữ liệu giả lập", input: { brief: `Brief mẫu cho ${row.case_id}. Cửa Hàng Mẫu bán sổ giấy.`, topics: ["Sổ giấy"] },
    checks: Object.entries(row.checks).map(([id, passed]) => ({ id, title: `Kiểm ${id}`, expected: "Theo đề bài", evidence: `Minh chứng ${id}`, passed })),
    warnings: [], error_code: null, reasons: row.passed ? [] : [{ code: "too_few_prompts", path: "/prompts", message: "too_few_prompts" }],
    profile: { attributes: { name: "Cửa Hàng Mẫu", claims: [{ text: "Số 1 về sổ giấy", status: "unverified" }] },
      missing_info: row.case_id === "missing-products" ? ["products", "aliases"] : [],
      clarification_questions: row.case_id === "missing-products" ? [{ field: "products", question: "Thương hiệu bán những sản phẩm nào?" }] : [],
      provenance: [{ path: "/attributes/name", quote: "Cửa Hàng Mẫu", start: 0, end: 12, matched: true }] },
    prompts: Array.from({ length: 30 }, (_, index) => ({ id: `p-${String(index + 1).padStart(2, "0")}`, text: `Câu hỏi mẫu số ${index + 1} về sổ giấy?`,
      intent: intentsOrder[index < 12 ? 0 : index < 18 ? 1 : index < 24 ? 2 : 3], persona: "persona-1", topic: "Sổ giấy" })),
    final_available: row.passed,
    summary: { total: 30, intent_counts: {}, brand_mentions: 0, dedup_status: row.dedup_status, max_similarity: row.passed ? 0.8996 : 0.9312, checked_pairs: 435 },
    auto_dropped: row.case_id === "full" && !row.passed ? [{ id: "p-31", text: "Sổ A5 hay A6 rẻ hơn khi ghi hạn nộp?", intent: "commercial",
      kept_id: "p-20", kept_text: "Nên chọn sổ A5 hay A6 theo giá để ghi hạn nộp?", similarity: 0.8402, reviewer_reason: "Cùng so giá hai cỡ sổ.", reason: "fixture" }] : [],
    pair_reviews: [], trace: [{ event: "brief_extracted", phase: "extraction" }, { event: "plan_ready", phase: "generation", attempt: 1 }],
  })) };
}

// UC07: one controlled scenario run (alias fails) and one finished before/after measurement.
const uc07Ids = ["brand", "alias", "competitor-only", "negative", "restart-halfway", "retry-429"];
const uc07Runs = [{ source: "trial", current_setup: false, id: "trial-scenario-uc07-20261206", name: "scenario-uc07-20261206", started_at: "2026-12-06T08:01:00+00:00", readable: true,
  model: "Offline test stub", passed: 5, total: 6, formal_mini_web: false, tokens: 37251, calls: 36, latency_ms_mean: 1800,
  cases: uc07Ids.map(id => ({ case_id: id, passed: id !== "alias", checks: id === "alias" ? { alias_count_correct: true, typo_correct: false } : { analysis_saved: true },
    failed_checks: id === "alias" ? ["typo_correct"] : [], formal_mini_web: false, controlled_faults: id === "retry-429" })) }];
const answer = (text: string, start: number, end: number) => ({ repeat: 1, text, tokens: 900, competitor_mentions: 0,
  mentions: [{ entity: "brand", start, end, quote: text.slice(start, end), sentiment: "neutral" }],
  citations: [{ title: "Hướng dẫn mẫu", url: "https://brand.example", quote: "", brand_domain: true }],
  metrics: { brand_mentions: 1, citation: 1, share_of_voice: 100, sentiment: 0, prominence: 1 } });
const uc07Detail = { run: uc07Runs[0], cases: uc07Runs[0].cases.map(row => ({ ...row, available: true,
  ...(row.case_id === "restart-halfway" ? { midpoint: { total: 12, succeeded: 6 }, progress: { total: 12, succeeded: 12, failed: 0 }, attempts: 12, attempt_statuses: { succeeded: 12 }, cache_hits: 0, max_attempts: 1, backoff_seconds: [], errors: [] }
    : row.case_id === "retry-429" ? { progress: { total: 12, succeeded: 12, failed: 0 }, attempts: 14, attempt_statuses: { failed: 2, succeeded: 12 }, cache_hits: 0, max_attempts: 3, backoff_seconds: [1, 2], errors: ["rate_limit", "timeout_read"] }
    : { question: "Thương hiệu nào hướng dẫn ghi bài?", responses: [answer("Cửa Hàng Mẫu hướng dẫn ghi bài bằng sổ tay.", 0, 12)] }) })) };
const stat = (mean: number | null, std: number | null, n = 3) => ({ n, missing: 0, mean, std });
const uc07Jobs = [{ id: "job-1", newsroom: "Tòa soạn mẫu", created_at: "2026-12-06T09:00:00+00:00", status: "completed",
  article_title: "Ghi bài hiệu quả", brand_name: "Cửa Hàng Mẫu", topics: ["Ghi bài"], prompts: 2, repeats: 3,
  progress: { total: 12, succeeded: 12, failed: 0, pending: 0 }, model: "Offline test stub", retrieval_version: 3,
  before_origins: { web: 6 }, calls: 12, charged_tokens: 23032, stop_reason: null,
  repeat_metrics: { before: { brand_mentions: stat(0, 0), citation: stat(null, null, 0), share_of_voice: stat(null, null, 0), sentiment: stat(null, null, 0), prominence: stat(0, 0) },
    after: { brand_mentions: stat(1.5, 0.5), citation: stat(1, 0), share_of_voice: stat(80, 10), sentiment: stat(0.5, 0.25), prominence: stat(0.75, 0.1) } },
  delta_metrics: { brand_mentions: stat(1.5, 0.5, 6), citation: stat(null, null, 0), share_of_voice: stat(null, null, 0), sentiment: stat(null, null, 0), prominence: stat(0.75, 0.1, 6) } }];

function Uc07ReportFixture() {
  const [path, setPath] = React.useState(control.uc07Report || "");
  return <main className="admin-content admin-editorial-reader" style={{ padding: 24 }}><Uc07Report path={path} navigate={hash => {
    control.uc01Nav!.push(hash); setPath(hash.replace(/^admin\/evaluations\/UC-07\/nghiem-thu\/?/, ""));
  }} /></main>;
}

function Uc01ReportFixture() {
  const [path, setPath] = React.useState(control.uc01Report || "");
  return <main className="admin-content admin-editorial-reader" style={{ padding: 24 }}><Uc01Report path={path} navigate={hash => {
    control.uc01Nav!.push(hash); setPath(hash.replace(/^admin\/evaluations\/UC-01\/nghiem-thu\/?/, ""));
  }} /></main>;
}

function ReaderFixture() {
  const [caseId, setCaseId] = React.useState<string>();
  return <BrandCaseReview uc={control.evaluation!} caseId={caseId} onSelect={setCaseId} />;
}
// Shape of a B03 502 after the last repair: issues carry only a path; the row and the review
// reason come from candidate_prompt_set and report.quality_review (web test 07/12/2026).
const qualityIssues = [{ code: "prompt_quality_mismatch", path: "/prompts/1" }, { code: "prompt_quality_mismatch", path: "/prompts/0" }];
const qualityFailure = {
  error: { code: "invalid_output", message: "Bộ câu hỏi còn vi phạm sau khi hết lượt sửa; chưa lưu.",
    issues: qualityIssues, clarification_questions: [] },
  attempts: 3, repairs: 2,
  report: { passed: false, issues: qualityIssues, semantic_quality: "model_assisted", semantic_dedup: "not_run",
    quality_review: { judgments: [{ id: "p-1", reason: "" },
      { id: "p-2", reason: "Câu hỏi nơi bán nhưng chưa nêu cửa hàng nào." }] } },
  candidate_prompt_set: { prompts: [
    { id: "p-1", text: "Làm sao hủy đơn hạt cà phê đã đặt?", intent: "transactional", topic: "A", persona: "a", keywords: [], mentions_brand: false },
    { id: "p-2", text: "Đặt mua hạt cà phê pha cold brew ở đâu?", intent: "transactional", topic: "A", persona: "a", keywords: [], mentions_brand: false }] },
} as unknown as PromptFailure;
// A saved set after B04 passed: the rule report is hidden, so the final counts come from the set.
const finalSet = promptSet as unknown as PromptSet;
const passedResult = { prompt_set: finalSet, origin: "provider", attempts: 1, repairs: 0,
  report: { passed: true, issues: [], semantic_quality: "model_assisted_intent_review", semantic_dedup: "passed" } } as unknown as PromptResult;
// Three close pairs the model read: two need their own answers, the third is settled only in a set that passed.
const closePairs = [["p01", "p02"], ["p03", "p04"], ["p05", "p06"]].map(([left_id, right_id]) =>
  ({ left_id, right_id, similarity: 0.85, reason: "near_cosine_threshold" }));
const passedDedup = { status: control.promptPairsOpen ? "needs_review" : "passed", prompt_set: finalSet, input_ref: null, proposed_ref: null, candidate_prompts: finalSet.prompts,
  report: { threshold: 0.9, kept_ids: finalSet.prompts.map(row => row.id), issues: [], rules: null, compared_count: 30,
    embedding_model: null, embedding_origin: "fixture", embedding_calls: 1, generator_calls: 2, rounds: [],
    final_pairs: { checked_pairs: 435, max_similarity: 0.8996, all_pairs_below_threshold: true,
      review_pairs: closePairs, review_pair_count: 3, semantic_decisions: closePairs.map((pair, index) =>
        ({ ...pair, verdict: index === 2 && control.promptPairsOpen ? "uncertain" : "different_answers", reason: "Hai câu hỏi khác nhau." })) },
    reviews: [{ round: 1, accepted_ids: ["p31", "p32"], rejected_ids: [], uncertain_ids: [] },
      { round: 2, accepted_ids: ["p34", "p35"], rejected_ids: ["p36"], uncertain_ids: [] }] } } as unknown as SemanticDedupResult;
createRoot(document.getElementById("root")!).render(
  control.promptPassed ? <main className="brand-workflow" style={{ padding: 24 }}><PromptGenerationPanel brand={profile as unknown as BrandProfile}
    mode="provider" generate={async () => passedResult} suppliedResult={passedResult} suppliedDedup={passedDedup} /></main> :
  control.promptFailure ? <main style={{ padding: 24 }}><PromptGenerationPanel brand={profile as unknown as BrandProfile}
    mode="provider" generate={async () => qualityFailure} /></main> :
  control.visibility ? <main style={{ padding: 24 }}><VisibilityPanel inputKey="saved-input" onPrompts={() => control.visibilityNav!.push("prompts")}
    onSources={() => control.visibilityNav!.push("sources")} onArticles={() => control.visibilityNav!.push("articles")} /></main> :
  control.uc01Report != null ? <Uc01ReportFixture /> :
  control.uc07Report != null ? <Uc07ReportFixture /> :
  control.brandReader ? <ReaderFixture /> :
  control.evaluation ? <Evaluations selected={control.evaluation} onSelect={() => {}} /> :
  control.workflow ? (
    <WorkflowFixture />
  ) : (
    <BriefAnalysisPanel
      mode="provider"
      initialResult={control.briefNew ? undefined : initial}
      onUseProfile={() => undefined}
      onEdit={() => undefined}
      analyze={async (text, previous) => {
        control.briefCalls!.push({ text, previous });
        if (control.briefMode === "pending")
          await new Promise<void>((resolve) => {
            control.finishBrief = resolve;
          });
        if (control.briefMode !== "success")
          throw new Error("Trích xuất thất bại; không tạo hồ sơ mới.");
        const version = (previous?.version ?? 0) + 1;
        return {
          ...initial,
          saved: { ...initial.saved!, version },
          profile: {
            ...profile,
            version,
            sources: [
              { id: "brief-1", kind: "brief", reference: "fixture", text },
            ],
          },
        } as BriefAnalysisResult;
      }}
    />
  ),
);
