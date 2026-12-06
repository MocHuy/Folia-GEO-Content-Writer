import { api as fixtureApi, setActiveNewsroom } from "../../../src/api";
// Offline component harness. Not imported by the production app.
import React from "react";
import { createRoot } from "react-dom/client";
import BriefAnalysisPanel from "../../../src/features/brand-brief/BriefAnalysisPanel";
import profile from "../../../data/runtime/b04-trial-brand.json";
import type { BriefAnalysisResult } from "../../../src/features/brand-brief/types";

import "../../../src/styles.css";
import "../../../src/styles-workspace.css";
import "../../../src/styles-shell.css";
import "../../../src/styles-editorial.css";
import BrandWorkflow, { type BrandView } from "../../../src/pages/BrandWorkflow";
import promptSet from "../../../data/runtime/b04-trial-prompts.json";
import { Evaluations } from "../../../src/features/admin/AdminReports";
import { BrandCaseReview } from "../../../src/features/admin/BrandCaseReview";
import recordedPromptRun from "../../../evals/brand/uc-01-b03-ben-gom-uit.json";
import "../../../src/features/admin/admin.css";
import VisibilityPanel from "../../../src/features/visibility/VisibilityPanel";

const control = window as typeof window & {
  briefMode?: "fail" | "success" | "pending";
  briefCalls?: { text: string; previous: unknown }[];
  finishBrief?: () => void;
  briefNew?: boolean;
  workflow?: boolean;
  restored?: boolean;
  evaluation?: "UC-01" | "UC-07";
  evaluationLegacy?: boolean;
  brandReader?: boolean;
  visibility?: "setup" | "results";
  visibilityNav?: string[];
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
    const data = path === "/api/admin/evaluations" ? { report: {
      retrieval: { cases: [] }, claims: { cases: [] }, writer: { cases: [] },
      injection: { cases: [], publishToolDenied: true }, brandAcceptance: report,
      promptGenerationRecorded: { cases: [recordedPromptRun] },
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
    else if (path.endsWith("/prompts")) {
      data = {
        prompt_set: promptSet,
        report: { passed: true, issues: [], total: 30 },
        origin: "provider",
        attempts: 1,
        repairs: 0,
      };
    } else if (path === "/api/b04/inputs") {
      if (body) {
        generated = true;
        data = { key: saved.key };
      } else data = generated ? [saved] : [];
    } else if (path === "/api/b04/runs") {
      const run = {
        id: "run-12345678",
        input_key: saved.key,
        input: saved,
        status: "needs_review",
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
    delta_metrics: { brand_mentions: stat(1.33, 0.4), citation: stat(1, 0.5), share_of_voice: stat(37.5, 3), sentiment: stat(null, null), prominence: stat(0.57, 0.1) },
    matched_share_of_voice: { before: 25, after: 62.5 }, questions, stop_reason: null,
    calls: 12, charged_tokens: 15000, limits: { max_calls: 16, max_tokens: 168000 }, attempt_log: [],
  };
  const latest = { run_id: "run-1", name: "Cửa Hàng Mẫu", brand: { version: 2 }, prompt_set: { id: "prompts-a", version: 2 },
    topics: ["Cách pha", "Chọn hạt"], prompts: Object.entries(questions).map(([id, text]) => ({ id, text })) };
  const older = { run_id: "run-0", name: "Cửa Hàng Mẫu", brand: { version: 2 }, prompt_set: { id: "prompts-b", version: 2 },
    topics: ["Quà tặng"], prompts: [{ id: "q1", text: "Nên tặng cà phê gì?" }, { id: "q2", text: "Hộp quà cà phê nào đẹp?" }, { id: "q3", text: "Mua quà cà phê ở đâu?" }] };
  const options = (ready: boolean) => ({
    prompt_input: latest, prompt_inputs: ready ? [latest, older] : [latest],
    model: { name: "Offline test stub" },
    sources: ready ? [{ id: "s1", title: "Nguồn nền", url: null, origin: "local", snapshot_id: "snap-1", version: 1 }] : [],
    source_count: ready ? 1 : 0, repeats: 3,
    articles: ready ? [{ id: "a1", title: "Cách pha cà phê phin ngon tại nhà", status: "draft", revision_id: "rev-1" }] : [],
  });
  const results = control.visibility === "results";
  let created = false;
  window.fetch = async (url, init) => {
    const path = String(url);
    const body = init?.body ? JSON.parse(String(init.body)) : null;
    control.workflowCalls.push({ path, body });
    let data: unknown;
    if (path.startsWith("/api/visibility/options")) data = options(results);
    else if (path === "/api/visibility/jobs" && init?.method === "POST") { created = true; data = { id: "fixture-run" }; }
    else if (path === "/api/visibility/jobs") data = results || created ? [{ id: "fixture-run", status: "completed",
      article_title: job.article_title, brand_name: job.brand_name, created_at: job.result.created_at, topics: latest.topics }] : [];
    else if (path === "/api/visibility/jobs/fixture-run") data = job;
    else throw new Error("Unexpected offline request: " + path);
    return new Response(JSON.stringify(data), { headers: { "Content-Type": "application/json" } });
  };
}
if (control.visibility) { control.workflowCalls = []; control.visibilityNav = []; visibilityFixture(); }

// Stands in for the workspace sidebar: the three brand pages share one BrandWorkflow.
function WorkflowFixture() {
  const [view, setView] = React.useState<BrandView>("profile");
  const pages: [BrandView, string][] = [["profile", "Thương hiệu"], ["questions", "Câu hỏi khách hàng"], ["measure", "Đo độ hiện diện"]];
  return <>
    <nav aria-label="Điều hướng tòa soạn">{pages.map(([id, label]) =>
      <button key={id} type="button" aria-current={view === id ? "page" : undefined} onClick={() => setView(id)}>{label}</button>)}
    </nav>
    <BrandWorkflow resumeKey="fixture-workflow" view={view} onNavigate={setView}
      onApplied={async () => {}} onDirtyChange={() => {}} />
  </>;
}

function ReaderFixture() {
  const [caseId, setCaseId] = React.useState<string>();
  return <BrandCaseReview uc={control.evaluation!} caseId={caseId} onSelect={setCaseId} />;
}
createRoot(document.getElementById("root")!).render(
  control.visibility ? <main style={{ padding: 24 }}><VisibilityPanel inputKey="saved-input" onPrompts={() => control.visibilityNav!.push("prompts")}
    onSources={() => control.visibilityNav!.push("sources")} onArticles={() => control.visibilityNav!.push("articles")} /></main> :
  control.brandReader ? <ReaderFixture /> :
  control.evaluation ? <Evaluations selected={control.evaluation} onSelect={() => {}} /> :
  control.workflow ? (
    <WorkflowFixture />
  ) : (
    <BriefAnalysisPanel
      mode="provider"
      initialResult={control.briefNew ? undefined : initial}
      onUseProfile={() => undefined}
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
