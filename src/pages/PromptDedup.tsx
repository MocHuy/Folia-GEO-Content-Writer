import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  FileCode,
  History,
  Layers,
  Loader2,
  Play,
  Sparkles,
  Upload,
} from "lucide-react";
import { api, currentNewsroomId, post } from "../api";
import { Empty, PageHeading } from "../components";
import type {
  PromptResult,
  SavedPromptInput as Input,
  SemanticDedupResult,
} from "../features/prompt-generation/types";
import PromptManualAddition from "../features/prompt-generation/PromptManualAddition";
import PromptDedupReview from "../features/prompt-generation/PromptDedupReview";
import PromptGenerationPanel from "../features/prompt-generation/PromptGenerationPanel";
import { dismissBackgroundPromptJob, useBackgroundPromptJob } from "../features/prompt-generation/backgroundPromptJob";
import { issueSummary } from "../features/prompt-generation/issues";
import trialBrand from "../../data/runtime/b04-trial-brand.json";
import trialPrompts from "../../data/runtime/b04-trial-prompts.json";

type Run = {
  id: string;
  input_key: string;
  output_key?: string | null;
  input: Input;
  status: string;
  origin: string;
  max_refills?: number;
  config?: { retained_pair_report_version?: number };
  result: SemanticDedupResult | null;
  embedding_requests?: { request: number; error: string | null; http_status: number | null }[];
};
type Config = {
  automatic_pair_review?: boolean;
  retained_pair_report_version?: number;
  max_refills?: number;
  workflow_revision?: string;
  configured: boolean;
  chat_configured: boolean;
  embedding_model: { name: string } | string;
  chat_model: string | null;
};

const unused = async (): Promise<never> => {
  throw new Error("Chỉ xem tập đã nhập.");
};

const states: Record<string, { label: string; class: string }> = {
  pending: { label: "Đang xử lý", class: "status-pending" },
  passed: { label: "Đạt lọc trùng", class: "status-passed" },
  needs_review: { label: "Cần người review", class: "status-needs_review" },
  not_passed: { label: "Không đạt", class: "status-not_passed" },
  failed: { label: "Lỗi xử lý", class: "status-failed" },
};

export default function PromptDedup({ readOnly, inputKey, showTechnical, onMeasure, onState, topicFilter, onTopicFilter }: { readOnly: boolean; inputKey?: string; showTechnical?: boolean; onMeasure?: (key: string) => void; onState?: (state: string, measureKey?: string, topicCounts?: Record<string, number>) => void; topicFilter?: string; onTopicFilter?: (topic: string) => void }) {
  const technicalView = showTechnical ?? !inputKey;
  const [inputs, setInputs] = useState<Input[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [config, setConfig] = useState<Config | null>(null);
  const [reviewedKey, setReviewedKey] = useState("");
  const [selected, setSelected] = useState(inputKey ?? "");
  const [brand, setBrand] = useState("");
  const [prompts, setPrompts] = useState("");
  const [origin, setOrigin] = useState("authored_fixture");
  const [busy, setBusy] = useState(false);
  const [autoReviewing, setAutoReviewing] = useState(false);
  const [error, setError] = useState("");
  const guard = useRef(false);
  const automaticAttempts = useRef(new Set<string>());
  const roomId = currentNewsroomId();
  const promptJob = useBackgroundPromptJob(inputKey ? roomId : undefined);

  async function refresh() {
    const [i, r, c] = await Promise.all([
      api<Input[]>("/b04/inputs"),
      api<Run[]>("/b04/runs"),
      api<Config>("/b04/config"),
    ]);
    setInputs(i);
    setRuns(r);
    setConfig(c);
    if (inputKey) {
      const byId = new Map(r.map(run => [run.id, run]));
      const latest = r.find(run => {
        if (run.input_key === inputKey) return true;
        if (!run.input.review_of) return false;
        const seen = new Set<string>();
        let previous: string | undefined = run.input.review_of;
        while (previous && !seen.has(previous)) {
          seen.add(previous);
          const parent = byId.get(previous);
          if (!parent) break;
          if (parent.input_key === inputKey) return true;
          previous = parent.input.review_of;
        }
        return false;
      });
      if (latest && latest.input_key !== inputKey) setReviewedKey(current => current || latest.input_key);
    }
    setSelected((current) =>
      inputKey ?? (current && i.some((item) => item.key === current)
        ? current
        : (i[0]?.key ?? "")),
    );
  }

  useEffect(() => {
    setReviewedKey("");
    void refresh().catch((e) =>
      setError(e instanceof Error ? e.message : "Lỗi tải dữ liệu"),
    );
  }, [inputKey]);

  useEffect(() => {
    if (!runs.some((r) => r.status === "pending")) return;
    const timer = setInterval(() => {
      void refresh().catch((e) =>
        setError(e instanceof Error ? e.message : "Lỗi kiểm tra tiến trình"),
      );
    }, 3000);
    return () => clearInterval(timer);
  }, [runs]);

  const currentKey = reviewedKey || selected;
  const input = inputs.find((i) => i.key === currentKey);
  const budget = input?.manual_ids?.length ? 0 : Math.max(0, (config?.max_refills ?? 3) - (input?.refills_used ?? 0));
  const run = runs.find((r) => r.input_key === currentKey);
  // A passed run with a saved output can be measured; the key is the reviewed input the run used.
  const measureKey = run?.status === "passed" && run.output_key ? run.input_key : undefined;
  // Questions per topic in the set that passed, shown beside the topic names at the top of the page.
  const finalPrompts = run?.status === "passed" ? run.result?.prompt_set?.prompts : undefined;
  const topicCountKey = (finalPrompts ?? []).map(p => p.topic).join("\n");
  useEffect(() => {
    if (!run) return;
    const counts: Record<string, number> = {};
    (finalPrompts ?? []).forEach(p => { counts[p.topic] = (counts[p.topic] ?? 0) + 1; });
    onState?.(autoReviewing ? "pending" : run.status, measureKey, finalPrompts ? counts : undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run?.status, measureKey, onState, topicCountKey, autoReviewing]);

  const report = run?.result?.report;
  const pairDecisions = report?.final_pairs?.semantic_decisions ?? [];
  const autoReviewId = inputKey && !readOnly &&
    config?.automatic_pair_review && config.configured && config.chat_configured &&
    run?.status === "needs_review" && run.origin === "provider" && input?.origin === "user_supplied" &&
    !input.review_of && !input.manual_ids?.length && budget > (report?.generator_calls ?? 0) &&
    report?.pair_reviews?.at(-1)?.status === "reviewed" &&
    pairDecisions.some(pair => pair.verdict === "same_answer") &&
    !pairDecisions.some(pair => pair.verdict === "uncertain") ? run.id : undefined;
  useEffect(() => {
    if (!autoReviewId || busy || guard.current || automaticAttempts.current.has(autoReviewId)) return;
    automaticAttempts.current.add(autoReviewId);
    setAutoReviewing(true);
    void perform(async () => {
      const checked = await post<Run>("/b04/runs", { auto_review_of: autoReviewId, confirm_provider: true });
      if (checked.id !== autoReviewId) setReviewedKey(checked.input_key);
      if (checked.status === "passed" && checked.output_key) {
        if (promptJob?.phase === "needs_review" && promptJob.inputKey === run?.input_key) {
          dismissBackgroundPromptJob(roomId);
        }
        window.dispatchEvent(new CustomEvent("folio:prompts-updated", { detail: { roomId } }));
      }
    }).finally(() => setAutoReviewing(false));
    // A stored run is repaired at most once per mounted view. The server also deduplicates across tabs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoReviewId, busy]);

  const staleRun = !!(run?.config?.retained_pair_report_version && config?.retained_pair_report_version &&
    run.config.retained_pair_report_version !== config.retained_pair_report_version);
  const canResume = !staleRun && run?.max_refills === budget && run?.result?.report.pair_reviews?.some(
    review => review.status === "failed" || review.status === "unavailable");
  const canAddManually = !staleRun && run?.status === "not_passed" && !!run.result &&
    run.result.candidate_prompts.length < 30 && (run.result.report.issues.some(issue => issue.code === "refill_limit_exhausted") ||
      !!run.result.report.manual_check);

  const display = useMemo<PromptResult | undefined>(
    () =>
      input
        ? {
            prompt_set: input.prompt_set,
            origin:
              input.origin === "authored_fixture" || input.origin === "fixture"
                ? "fixture"
                : "provider",
            attempts: 0,
            repairs: 0,
            report: {
              passed: !input.review_issues?.length,
              issues: input.review_issues ?? [],
              semantic_quality: "not_evaluated",
              semantic_dedup: "not_run",
            },
          }
        : undefined,
    [input],
  );

  async function perform(action: () => Promise<void>) {
    if (guard.current) return;
    guard.current = true;
    setBusy(true);
    setError("");
    try {
      await action();
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không xử lý được.");
    } finally {
      guard.current = false;
      setBusy(false);
    }
  }

  const loadSampleData = () => {
    setBrand(JSON.stringify(trialBrand, null, 2));
    setPrompts(JSON.stringify(trialPrompts, null, 2));
    setOrigin("authored_fixture");
  };

  const runStatus = run ? states[run.status] || { label: run.status, class: "status-idle" } : null;
  // A passed run is final: keep the rerun controls folded away instead of beside the result.
  const finished = !staleRun && run?.status === "passed";
  const fixtureRun = run?.origin === "fixture" || run?.origin === "authored_fixture";
  // A set short of 30 after the automatic refills is finished by hand: the manual form leads and
  // the rerun controls fold below the results, as for a passed set. Its error is shown in the form.
  const manualLead = !!inputKey && !readOnly && canAddManually;
  const folded = finished || manualLead;
  const pageError = manualLead ? "" : error;

  // In the merged page the progress line shows waiting states, so a disabled run button is left out.
  const waiting = run?.status === "pending" || (!staleRun && run?.status === "needs_review" && !canResume);
  const actionable = !readOnly && !waiting;
  const hasAction = actionable && !(finished && inputKey && !technicalView);
  // An error alone no longer opens the whole card in the merged page (web B04 10/12/2026: a tall
  // empty box above the pair list); it is shown as one line instead.
  const showCard = !inputKey || hasAction || staleRun ||
    !!(config?.configured && !config.chat_configured);
  const controlCard = showCard && (
      <section className={`prompt-dedup-card${inputKey && folded ? " is-quiet" : ""}`} aria-label="Cấu hình phiên bản và thực thi">
        {!inputKey && <div className="prompt-dedup-card-title">
          {inputKey ? <p className="prompt-dedup-set-meta">{input
            ? `${input.prompt_set.prompts.length} câu: ${input.prompt_set.topics.join(", ")}`
            : "Đang tải bộ câu hỏi…"}</p>
            : <h2><Layers size={20} aria-hidden="true" />Lọc trùng câu hỏi</h2>}
          <div className="prompt-dedup-card-actions">
            {input && <span className="prompt-mode">
              {finished && run?.result?.prompt_set ? `Đã lưu bộ câu hỏi v${run.result.prompt_set.version}`
                : `${input.origin === "authored_fixture" || input.origin === "fixture" ? "Bộ câu hỏi mẫu" : "Bộ câu hỏi"} v${input.prompt_set.version}`}
            </span>}
            {onMeasure && run?.status === "passed" && run.output_key &&
              <button type="button" className="button button-primary" onClick={() => onMeasure(run.input_key)}>Đo độ hiện diện</button>}
          </div>
        </div>}

        {!inputKey && <div className="prompt-dedup-controls-grid">
          <div className="prompt-dedup-field">
            <label htmlFor="b04-set-select">Bộ câu hỏi đã lưu</label>
            <select
              id="b04-set-select"
              disabled={busy}
              value={currentKey}
              onChange={(e) => {
                setReviewedKey("");
                setSelected(e.target.value);
              }}
            >
              <option value="">Chọn bộ câu hỏi đã lưu</option>
              {inputs.map((i) => (
                <option key={i.key} value={i.key}>
                  {i.brand.attributes.name || "Hồ sơ chưa đặt tên"} (bộ câu hỏi v{i.prompt_set.version}, {i.prompt_set.prompts.length} câu): {i.prompt_set.topics.join(", ")}
                </option>
              ))}
            </select>
          </div>
        </div>}


        {inputKey && config?.configured && !config.chat_configured && (
          <p role="status">Backend cần cấu hình model sinh câu hỏi để tự động sinh bù khi lọc trùng.</p>
        )}
        {(() => { const actionBar = <div className="prompt-dedup-action-bar">
          <div className="prompt-dedup-action-left">
          </div>

          <div className="prompt-dedup-action-right">
            {!inputKey && <div role="status">
              {busy ? (
                <span className="prompt-dedup-status-badge status-pending">
                  <Loader2 size={13} className="spin" /> Đang xử lý…
                </span>
              ) : runStatus ? (
                <span className={`prompt-dedup-status-badge ${runStatus.class}`}>
                  {runStatus.label}{fixtureRun && ", bộ câu hỏi mẫu"}
                </span>
              ) : input ? (
                <span className="prompt-dedup-status-badge status-idle">
                  Chưa chạy B04
                </span>
              ) : (
                <span className="prompt-dedup-status-badge status-idle">
                  Chưa chọn bộ câu hỏi
                </span>
              )}
            </div>}

            {!readOnly && (
              <button
                className="button button-primary"
                disabled={
                  busy ||
                  !input ||
                  !config?.configured ||
                  (budget > 0 && !config.chat_configured) ||
                  run?.status === "pending" || (!staleRun && run?.status === "needs_review" && !canResume)
                }
                onClick={() =>
                  void perform(async () => {
                    let key = currentKey;
                    if (staleRun && run) {
                      const migrated = await post<Input>("/b04/inputs", { review_of: run.id, choices: {}, apply_policy: true });
                      key = migrated.key;
                      setReviewedKey(key);
                    }
                    await post("/b04/runs", {
                      ...(canResume
                        ? { resume_of: run.id } : {}),
                      input_key: key,
                      request_id: crypto.randomUUID(),
                      max_refills: budget,
                      ...(budget > 0 ? { refill_policy: "automatic" } : {}),
                      workflow_revision: config?.workflow_revision,
                      confirm_provider: true,
                    });
                  })
                }
              >
                {busy ? (
                  <>
                    <Loader2 size={15} className="spin" /> Đang xử lý…
                  </>
                ) : (
                  <>
                    <Play size={15} /> {canResume ? "Tiếp tục xử lý" : !staleRun && run?.status === "needs_review" ? "Rà các cặp bên dưới" : finished ? "Lọc trùng lại" : "Bắt đầu lọc trùng"}
                  </>
                )}
              </button>
            )}
          </div>
        </div>;
          if (inputKey && !actionable) return null;
          if (finished && inputKey && !technicalView) return null;
          return folded && !readOnly ? <details className="prompt-dedup-rerun">
            <summary>Chạy lại lọc trùng</summary>{actionBar}
          </details> : actionBar; })()}

        {staleRun && <p role="status" className="prompt-policy-notice">Quy tắc lọc đã được cập nhật.
          Bấm “Bắt đầu lọc trùng” để kiểm tra bộ đã lưu; không cần sinh lại câu hỏi.</p>}
        {pageError && (
          <p role="alert" className="error-inline" style={{ marginTop: 12 }}>
            <AlertCircle size={15} /> {pageError}
          </p>
        )}
      </section>
  );

  return (
    <div className="prompt-dedup-page" aria-busy={busy}>
      {!inputKey && <PageHeading title="Câu hỏi khách hàng" />}

      {!(inputKey && folded) && controlCard}
      {!showCard && pageError && <p role="alert" className="error-inline prompt-dedup-error">
        <AlertCircle size={15} /> {pageError}</p>}

      {/* JSON Import Section for Writer / Admin */}
      {!readOnly && !inputKey && (
        <details className="prompt-dedup-import">
          <summary>
            <Upload size={16} />
            <span>Nhập JSON B01/B03 mới và kiểm tra phía server</span>
          </summary>
          <div className="prompt-dedup-import-body">
            <div className="prompt-dedup-import-toolbar">
              <button
                type="button"
                className="button"
                disabled={busy}
                onClick={loadSampleData}
                title="Tự động điền dữ liệu fixture chuẩn B01/B03 để thử nghiệm"
              >
                <Sparkles size={14} /> Điền mẫu B01/B03 viết sẵn
              </button>

              <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <label htmlFor="b04-origin-select" style={{ fontSize: 12, fontWeight: 500 }}>
                  Nguồn dữ liệu:
                </label>
                <select
                  id="b04-origin-select"
                  value={origin}
                  onChange={(e) => setOrigin(e.target.value)}
                  disabled={busy}
                  style={{ padding: "4px 8px", fontSize: 12, borderRadius: 4, border: "1px solid var(--line)" }}
                >
                  <option value="authored_fixture">Fixture viết sẵn</option>
                  <option value="user_supplied">Người dùng cung cấp</option>
                </select>
              </div>
            </div>

            <div className="prompt-dedup-import-grid">
              <label>
                <span>Hồ sơ thương hiệu (BrandProfile JSON)</span>
                <textarea
                  rows={8}
                  value={brand}
                  placeholder="Dán JSON BrandProfile hợp lệ theo hợp đồng B01…"
                  onChange={(e) => setBrand(e.target.value)}
                  disabled={busy}
                />
              </label>
              <label>
                <span>Tập câu hỏi (PromptSet JSON)</span>
                <textarea
                  rows={8}
                  value={prompts}
                  placeholder="Dán JSON PromptSet hợp lệ theo hợp đồng B03…"
                  onChange={(e) => setPrompts(e.target.value)}
                  disabled={busy}
                />
              </label>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button
                className="button button-primary"
                disabled={busy || !brand.trim() || !prompts.trim()}
                onClick={() =>
                  void perform(async () => {
                    const saved = await post<Input>("/b04/inputs", {
                      brand: JSON.parse(brand),
                      prompt_set: JSON.parse(prompts),
                      origin,
                    });
                    setSelected(saved.key);
                    setBrand("");
                    setPrompts("");
                  })
                }
              >
                <FileCode size={15} /> Kiểm tra và lưu phiên bản
              </button>
            </div>
          </div>
        </details>
      )}


      {run?.max_refills !== undefined && run.max_refills < budget && run.status !== "passed" &&
        <p role="status">Kết quả đang xem dùng tối đa {run.max_refills} lượt bổ sung. Lượt mới dùng tối đa {budget} lượt.</p>}
      {/* Main Results Panel */}
      {autoReviewing ? <p role="status">
        AI đang xử lý câu trùng, sinh bù và kiểm tra lại…
      </p> : input && display ? (
        <div className="prompt-dedup-panel-card">
          <PromptGenerationPanel
            key={input.key}
            brand={input.brand}
            generate={unused}
            mode={display.origin}
            showTechnical={technicalView}
            suppliedResult={display}
            suppliedDedup={staleRun ? undefined : run?.result}
            topicFilter={topicFilter}
            onTopicFilter={onTopicFilter}
            pairReview={!readOnly && !staleRun && run?.result && (
              <PromptDedupReview key={run.id} result={run.result} busy={busy}
                onCheck={(choices, distinctPairs) => void perform(async () => {
                  const saved = await post<Input>("/b04/inputs", { review_of: run.id, choices, distinct_pairs: distinctPairs });
                  const checked = await post<Run>("/b04/runs", {
                    input_key: saved.key, request_id: crypto.randomUUID(),
                    max_refills: !saved.manual_ids?.length && saved.review_issues?.length ? 3 : 0, confirm_provider: true,
                  });
                  setReviewedKey(saved.key);
                  if (checked.status !== "passed") {
                    await refresh();
                    // New pairs after the check are shown in the pair list itself; no extra error.
                    const left = (checked.result?.report.issues ?? []).filter(issue =>
                      issue.code !== "semantic_pairs_need_review" && issue.code !== "retained_pair_above_threshold");
                    if (checked.status === "needs_review" && !left.length) return;
                    const codes = issueSummary(checked.result?.report.issues ?? []);
                    throw new Error(codes ? `Tập sau rà soát chưa đạt: ${codes}.` : "Chưa kiểm tra xong tập sau rà soát.");
                  }
                })} />
            )}
          />
          {!readOnly && canAddManually && run?.result && (
            <PromptManualAddition key={run.id} result={run.result} input={input} busy={busy} notice={manualLead ? error : ""}
              onCheck={addition => void perform(async () => {
                const saved = await post<Input>("/b04/inputs", { review_of: run.id, choices: {}, addition });
                await post<Run>("/b04/runs", {
                  input_key: saved.key, request_id: crypto.randomUUID(), max_refills: 0, confirm_provider: true,
                });
                setReviewedKey(saved.key);
              })} />
          )}
          {run?.embedding_requests?.some(request => request.error) && <details open>
            <summary>Chẩn đoán embedding</summary>
            <ul>{run.embedding_requests.filter(request => request.error).map(request => <li key={request.request}>
              {request.http_status !== null && `HTTP ${request.http_status}: `}
              <code>{request.error}</code>
            </li>)}</ul>
          </details>}
        </div>
      ) : (
        <Empty title="Chưa chọn bộ câu hỏi">
          Hãy chọn một bộ câu hỏi đã lưu từ danh sách phía trên hoặc nạp dữ liệu mẫu B01/B03 để hiển thị danh sách câu hỏi và trạng thái lọc trùng.
        </Empty>
      )}

      {inputKey && folded && controlCard}

      {/* Immutable Execution History */}
      {!inputKey && <details className="prompt-dedup-history">
        <summary>
          <History size={16} />
          <span>Lịch sử bất biến ({runs.length} lượt chạy)</span>
        </summary>
        <div className="prompt-dedup-history-list">
          {runs.length === 0 ? (
            <p style={{ margin: "12px 0", color: "var(--muted)", fontSize: 13 }}>
              Chưa có lượt chạy B04 nào được ghi nhận.
            </p>
          ) : (
            runs.map((r) => {
              const rStatus = states[r.status] || { label: r.status, class: "status-idle" };
              return (
                <div key={r.id} className="prompt-dedup-history-item">
                  <div className="prompt-dedup-history-row">
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <span className={`prompt-dedup-status-badge ${rStatus.class}`}>
                        {rStatus.label}
                      </span>
                      <strong style={{ fontSize: 13, fontFamily: "monospace" }}>{r.id.slice(0, 18)}…</strong>
                      <span style={{ fontSize: 12, color: "var(--muted)" }}>
                        Nguồn: {r.origin}
                      </span>
                    </div>

                    <button
                      type="button"
                      className="button"
                      onClick={() => { setReviewedKey(""); setSelected(r.input_key); }}
                    >
                      Xem phiên bản này
                    </button>
                  </div>

                  <details>
                    <summary style={{ fontSize: 12, color: "var(--accent)", cursor: "pointer", marginTop: 4 }}>
                      Chi tiết kỹ thuật
                    </summary>
                    <pre className="prompt-dedup-json-preview">
                      {JSON.stringify(r, null, 2)}
                    </pre>
                  </details>
                </div>
              );
            })
          )}
        </div>
      </details>}
    </div>
  );
}
