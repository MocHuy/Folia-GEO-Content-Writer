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
import BrandWorkflow from "../../../src/pages/BrandWorkflow";
import promptSet from "../../../data/runtime/b04-trial-prompts.json";
import { Evaluations } from "../../../src/features/admin/AdminReports";
import { BrandCaseReview } from "../../../src/features/admin/BrandCaseReview";
import recordedPromptRun from "../../../evals/brand/uc-01-b03-ben-gom-uit.json";
import "../../../src/features/admin/admin.css";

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

function ReaderFixture() {
  const [caseId, setCaseId] = React.useState<string>();
  return <BrandCaseReview uc={control.evaluation!} caseId={caseId} onSelect={setCaseId} />;
}
createRoot(document.getElementById("root")!).render(
  control.brandReader ? <ReaderFixture /> :
  control.evaluation ? <Evaluations selected={control.evaluation} onSelect={() => {}} /> :
  control.workflow ? (
    <BrandWorkflow resumeKey="fixture-workflow" onApplied={async () => {}} />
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
