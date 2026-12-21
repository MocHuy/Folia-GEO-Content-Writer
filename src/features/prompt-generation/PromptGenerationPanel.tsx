import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import { ArrowRight, ChartNoAxesColumn, Check, CheckCircle2, CircleAlert, History, Loader2, Pencil, Plus, Sparkles, X } from "lucide-react";
import type { BrandProfile } from "../brand-brief/types";
import { profileSource, profileSourceLabels } from "../brand-brief/types";
import type { Intent, PromptFailure, PromptGenerator, PromptHandoff, PromptResult, ReusablePromptSet, RuleIssue, SemanticDeduplicator, SemanticDedupResult } from "./types";
import { AI_TOPIC_SUGGESTION_COUNT, intentLabels } from "./types";
import { formatPercent, formatScore, issueLabel, failedRowDetail, intentReviewCause, issueSummary, issueWhere, promptIdLabel, isManualPrompt, manualOrder, openPairCount } from "./issues";
import { QuestionReusePopover } from "./QuestionReusePopover";
import "./prompt-generation.css";

const topicKey = (value: string) => value.trim().replace(/\s+/g, " ").toLowerCase();

const intents = Object.keys(intentLabels) as Intent[];
const STATS_OPEN_KEY = "folio.promptStats.open";

/** Injected service boundary: no fetch, secret, API writes or shared persistence. */
/** Personas are stored as "Minh, nhân viên văn phòng..."; the table shows the name with the role under it,
 * or the need when the brief gave only a name. */
function PersonaCell({ persona, fallback }: { persona?: { name: string; need: string }; fallback: string }) {
  const full = persona?.name || fallback;
  const [name, ...rest] = full.split(",");
  const role = rest.join(",").trim() || persona?.need.trim() || "";
  if (!name.trim() || !role) return <span className="prompt-row-persona">{full}</span>;
  return <><span className="prompt-row-persona">{name.trim()}</span>
    <span className="prompt-row-persona-role">{role.charAt(0).toLocaleUpperCase("vi") + role.slice(1)}</span></>;
}

export default function PromptGenerationPanel({ brand, generate, mode, sampleTopics = [], deduplicate, suppliedResult, suppliedDedup, pairReview, handoff, initialResult, initialTopics = [], suggestTopics, showTechnical = true, compactHeaderRight, existingSets = [], reuseSets = [], topicCounts, topicFilter: sharedTopic, onTopicFilter }: {
  brand: BrandProfile; generate: PromptGenerator; mode: "fixture" | "provider"; sampleTopics?: string[];
  deduplicate?: SemanticDeduplicator;
  handoff?: PromptHandoff;
  initialResult?: PromptResult;
  initialTopics?: string[];
  suggestTopics?: (profile: BrandProfile) => Promise<string[]>;
  existingSets?: { label: string; topics: string[] }[];
  reuseSets?: ReusablePromptSet[];
  topicCounts?: Record<string, number>;
  /** Topic filter shared with the topic chips at the top of the page, when the parent owns it. */
  topicFilter?: string;
  onTopicFilter?: (topic: string) => void;
  showTechnical?: boolean;
  compactHeaderRight?: ReactNode;
  suppliedResult?: PromptResult; suppliedDedup?: SemanticDedupResult | null; pairReview?: ReactNode;
}) {
  const id = useId();
  const seedTopics = initialResult?.prompt_set.topics ?? initialTopics;
  const [topicsText, setTopicsText] = useState(() => seedTopics.join("\n"));
  const [topicItems, setTopicItems] = useState<string[]>(() => seedTopics.slice(0, 3));
  const [reuseKey, setReuseKey] = useState("");
  const [reuseTopics, setReuseTopics] = useState<string[]>([]);
  const [reuseIds, setReuseIds] = useState<string[]>([]);
  const chosenSource = reuseSets.find(set => set.key === reuseKey);
  const keptRows = chosenSource?.promptSet.prompts.filter(row =>
    reuseIds.includes(row.id) && topicItems.some(topic => topicKey(topic) === topicKey(row.topic))) ?? [];
  const [topicDraft, setTopicDraft] = useState("");
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [editingDraft, setEditingDraft] = useState("");
  const [aiSuggestions, setAiSuggestions] = useState<string[]>([]);
  const [aiSuggestLoading, setAiSuggestLoading] = useState(false);
  const [aiSuggestError, setAiSuggestError] = useState("");
  const topicFooterRef = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PromptResult | null>(initialResult ?? null);
  const [failure, setFailure] = useState<PromptFailure | null>(null);
  const [error, setError] = useState("");
  const [dedupResult, setDedupResult] = useState<SemanticDedupResult | null>(null);
  const [dedupBusy, setDedupBusy] = useState(false);
  const [intentFilter, setIntentFilter] = useState("");
  const [mentionFilter, setMentionFilter] = useState(false);
  // The statistics stay folded until asked for; the choice is kept for the next visit.
  const [statsOpen, setStatsOpen] = useState(() => {
    try { return localStorage.getItem(STATS_OPEN_KEY) === "1"; } catch { return false; }
  });
  const statsButton = useRef<HTMLButtonElement>(null);
  function toggleStats(open: boolean) {
    setStatsOpen(open);
    if (!open) statsButton.current?.focus();
    try { localStorage.setItem(STATS_OPEN_KEY, open ? "1" : "0"); } catch { /* Storage may be disabled. */ }
  }
  const [localTopic, setLocalTopic] = useState("");
  const topicFilter = onTopicFilter ? sharedTopic ?? "" : localTopic;
  const setTopicFilter = onTopicFilter ?? setLocalTopic;
  const [showCompared, setShowCompared] = useState(false);
  const ticket = useRef(0);
  const initialTopicsKey = seedTopics.join("\n");
  useEffect(() => {
    ticket.current += 1;
    setResult(initialResult ?? null); setFailure(null); setError(""); setBusy(false); setDedupResult(null); setDedupBusy(false);
    setTopicsText(initialTopicsKey);
    setTopicItems(initialTopicsKey ? initialTopicsKey.split("\n").map(t => t.trim()).filter(Boolean).slice(0, 3) : []);
    setTopicDraft(""); setEditingIndex(null); setEditingDraft("");
    return () => { ticket.current += 1; };
  }, [brand, generate, mode, initialResult, initialTopicsKey]);
  useEffect(() => {
    ticket.current += 1; setDedupResult(null); setDedupBusy(false); setBusy(false);
    return () => { ticket.current += 1; };
  }, [deduplicate]);
  useEffect(() => { if (suppliedResult) setResult(suppliedResult); setDedupResult(suppliedDedup ?? null); }, [suppliedResult, suppliedDedup]);

  const jobFailure = handoff?.failure;
  useEffect(() => { if (jobFailure) setFailure(jobFailure); }, [jobFailure]);

  const onResultChange = handoff?.onResultChange;
  useEffect(() => {
    onResultChange?.(result?.report.passed ? result : undefined);
  }, [onResultChange, result]);
  const locked = busy || Boolean(handoff?.pending) || Boolean(handoff?.backgroundBusy);
  const saved = !!result && (!!result.savedInputKey || result.prompt_set === handoff?.savedSet);
  // Once Lọc trùng shows the saved set, this panel is only the topic line unless the user reopens it.
  // It also folds while the passed set is being saved and sent to Lọc trùng, so the B03 table
  // does not stand above the B04 progress.
  const compact = !!handoff?.collapsed && (!busy || !!handoff.pending) && !error && !handoff.error;
  // In the merged questions page the topic entry is an interactive 1-3 topic card list with inline edit and AI suggest.
  const integratedForm = !!handoff?.integrated && !suppliedResult && !compact && mode !== "fixture";
  const draftParts = topicDraft.split("\n").map(t => t.trim().replace(/\s+/g, " ")).filter(Boolean);
  const effectiveTopics = integratedForm
    ? [...topicItems, ...draftParts.filter(part => !topicItems.some(t => t.toLowerCase() === part.toLowerCase()))]
    : topicsText.split("\n").map(t => t.trim()).filter(Boolean);
  const topicCount = effectiveTopics.length;
  const topicsFull = topicItems.length >= 3;

  function syncTopicItems(next: string[]) {
    if (!handoff?.collapsed) handoff?.onProgress?.("idle");
    ticket.current += 1;
    const surviving = reuseTopics.filter(topic => next.some(item => topicKey(item) === topicKey(topic)));
    setReuseTopics(surviving);
    setReuseIds(ids => ids.filter(key => chosenSource?.promptSet.prompts.some(row =>
      row.id === key && surviving.some(topic => topicKey(topic) === topicKey(row.topic)))));
    if (!surviving.length) setReuseKey("");
    setTopicItems(next);
    setTopicsText(next.join("\n"));
    setResult(null); setFailure(null); setError(""); setBusy(false); setDedupResult(null); setDedupBusy(false);
  }

  function usePreviousTopic(source: ReusablePromptSet, topic: string) {
    const same = topicItems.some(item => topicKey(item) === topicKey(topic));
    if (!same && topicsFull) return;
    syncTopicItems(same ? topicItems : [...topicItems, topic]);
    setReuseKey(source.key);
    setReuseTopics(previous => [...new Set([...previous, topic])]);
  }

  function addTopicsFromDraft() {
    if (!draftParts.length || topicsFull) return;
    const next = [...topicItems];
    for (const part of draftParts) {
      if (next.length >= 3) break;
      if (Array.from(part).length > 160) {
        setError("Mỗi chủ đề tối đa 160 ký tự.");
        return;
      }
      if (next.some(item => item.toLowerCase() === part.toLowerCase())) {
        setError("Chủ đề này đã có trong danh sách.");
        return;
      }
      next.push(part);
    }
    syncTopicItems(next);
    setTopicDraft("");
  }

  function removeTopicAt(index: number) {
    if (editingIndex === index) {
      setEditingIndex(null);
      setEditingDraft("");
    }
    syncTopicItems(topicItems.filter((_, i) => i !== index));
  }

  function startEditTopic(index: number) {
    setEditingIndex(index);
    setEditingDraft(topicItems[index] ?? "");
    setError("");
  }

  function saveEditTopic() {
    if (editingIndex === null) return;
    const clean = editingDraft.trim().replace(/\s+/g, " ");
    if (!clean) {
      setError("Chủ đề không được để trống.");
      return;
    }
    if (Array.from(clean).length > 160) {
      setError("Mỗi chủ đề tối đa 160 ký tự.");
      return;
    }
    if (topicItems.some((item, i) => i !== editingIndex && item.toLowerCase() === clean.toLowerCase())) {
      setError("Chủ đề này đã trùng với chủ đề khác.");
      return;
    }
    syncTopicItems(topicItems.map((item, i) => i === editingIndex ? clean : item));
    setEditingIndex(null);
    setEditingDraft("");
  }

  function toggleSuggestedTopic(topic: string) {
    setError("");
    const existsIndex = topicItems.findIndex(item => item.toLowerCase() === topic.toLowerCase());
    if (existsIndex >= 0) {
      removeTopicAt(existsIndex);
      return;
    }
    if (topicItems.length >= 3) return;
    syncTopicItems([...topicItems, topic]);
    if (topicItems.length === 2) {
      requestAnimationFrame(() => topicFooterRef.current?.scrollIntoView({ block: "nearest" }));
    }
  }

  async function requestAiTopics() {
    if (!suggestTopics || aiSuggestLoading || locked) return;
    setAiSuggestLoading(true);
    setAiSuggestError("");
    try {
      const list = await suggestTopics(brand);
      setAiSuggestions(list);
    } catch (cause) {
      setAiSuggestError(cause instanceof Error ? cause.message : "Chưa gợi ý được chủ đề bằng AI.");
    } finally {
      setAiSuggestLoading(false);
    }
  }

  function handleDraftKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.preventDefault();
      if (topicDraft.trim() && !topicsFull) addTopicsFromDraft();
    }
  }

  function edit(text: string) {
    // While a saved set stands, typing new topics does not reset its progress until Tạo bộ câu hỏi.
    if (!handoff?.collapsed) handoff?.onProgress?.("idle");
    ticket.current += 1;
    setTopicsText(text); setResult(null); setFailure(null); setError(""); setBusy(false); setDedupResult(null); setDedupBusy(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (locked) return;
    setError(""); setResult(null); setFailure(null); setIntentFilter(""); setTopicFilter(""); setDedupResult(null);
    const topics = integratedForm ? effectiveTopics : topicsText.split("\n").map(t => t.trim()).filter(Boolean);
    if (topics.length < 1 || topics.length > 3 || topics.some(t => Array.from(t).length > 160)) {
      setError("Nhập 1-3 chủ đề, mỗi chủ đề tối đa 160 ký tự."); return;
    }
    if (integratedForm) {
      setTopicItems(topics);
      setTopicsText(topics.join("\n"));
      setTopicDraft("");
      setEditingIndex(null);
    }
    if (handoff?.start) {
      handoff.start(topics, chosenSource && keptRows.length ? { sourceKey: chosenSource.key, promptIds: keptRows.map(row => row.id) } : undefined);
      return;
    }
    const current = ++ticket.current;
    setBusy(true);
    handoff?.onProgress?.("generating");
    try {
      const value = await generate(brand, topics);
      if (current !== ticket.current) return;
      if ("error" in value) {
        setFailure(value);
        const keepPlainError = showTechnical ||
          value.error.clarification_questions.length > 0 ||
          value.error.code === "competitors_required" ||
          value.error.code === "client_unavailable";
        setError(keepPlainError
          ? value.error.message
          : "AI chưa hoàn tất được bộ câu hỏi đạt chuẩn ở lượt này. Bạn bấm “Tạo bộ câu hỏi” để thử lại nhé.");
        handoff?.onProgress?.("failed");
        return;
      }
      if (value.origin !== mode) throw new Error("Nguồn kết quả không khớp chế độ sinh prompt.");
      if (value.prompt_set.brand_profile.id !== brand.id || value.prompt_set.brand_profile.version !== brand.version)
        throw new Error("Kết quả thuộc phiên bản thương hiệu khác.");
      setResult(value);
      if (!value.report.passed) handoff?.onProgress?.("failed");
    } catch (cause) {
      if (current === ticket.current) setError(cause instanceof Error ? cause.message : "Chưa sinh được bộ câu hỏi.");
      handoff?.onProgress?.("failed");
    } finally {
      if (current === ticket.current) setBusy(false);
    }
  }

  async function runDedup() {
    if (busy || !result || !deduplicate) return;
    const current = ++ticket.current;
    setBusy(true); setDedupBusy(true); setError(""); setDedupResult(null);
    try {
      const value = await deduplicate(brand, structuredClone(result.prompt_set));
      if (current !== ticket.current) return;
      if (value.status === "passed" && (!value.prompt_set || value.prompt_set.id !== result.prompt_set.id ||
        value.prompt_set.version !== result.prompt_set.version + 1))
        throw new Error("Kết quả B04 không khớp phiên bản đầu vào.");
      setDedupResult(value);
    } catch (cause) {
      if (current === ticket.current) setError(cause instanceof Error ? cause.message : "Chưa hoàn tất B04.");
    } finally {
      if (current === ticket.current) { setBusy(false); setDedupBusy(false); }
    }
  }

  const report = dedupResult?.report.rules || result?.report || failure?.report;
  const issues: RuleIssue[] = dedupResult?.report.issues || report?.issues || failure?.error.issues || [];
  const removed = dedupResult?.report.rounds.flatMap(r => r.removed) || [];
  const keptIds = new Set(dedupResult?.report.kept_ids ?? []);
  const droppedIds = new Set(removed.map(r => r.dropped_id));
  const detectedMentions = new Map((report?.detected_mentions ?? []).map(x => [x.prompt_id, x.mentions_brand]));
  const originalRows = result?.prompt_set.prompts || [];
  const rows = dedupResult ? dedupResult.comparison_prompts ?? [...dedupResult.candidate_prompts, ...originalRows.filter(p =>
    droppedIds.has(p.id) && !keptIds.has(p.id))] : originalRows;
  const manualIds = manualOrder(rows.map(p => p.id));
  const finalOnly = dedupResult?.status === "passed" && !showCompared;
  const shownRows = finalOnly ? rows.filter(p => keptIds.has(p.id)) : rows;
  const mentionsBrand = (p: { id: string; mentions_brand?: boolean }) => !!(detectedMentions.get(p.id) ?? p.mentions_brand);
  const filtered = shownRows.filter(p => (!intentFilter || p.intent === intentFilter) && (!topicFilter || p.topic === topicFilter)
    && (!mentionFilter || mentionsBrand(p)));
  const filtering = !!intentFilter || !!topicFilter || mentionFilter;
  const visibleKept = filtered.filter(p => keptIds.has(p.id)).length;
  const visibleDropped = filtered.filter(p => droppedIds.has(p.id)).length;
  // Refill reserves are compared but never needed once the set passes.
  const spare = dedupResult?.status === "passed" ? filtered.length - visibleKept - visibleDropped : 0;
  // While pairs wait for a decision, the pair list is the page; counts, codes and the full table fold away.
  const reviewing = !!dedupResult && dedupResult.status !== "passed" && !!pairReview;
  const b04Details = dedupResult && <details className="prompt-tech">
    <summary>Chi tiết kiểm tra B04</summary>
    {reviewing && issues.length > 0 && <p>Vi phạm hiện tại: {issues.map(i => issueLabel(i.code)).join("; ")}.</p>}
    {dedupResult.report.reviews?.filter(review => review.accepted_ids).map(review => <p key={review.round}>
      Bổ sung lượt {review.round}: {review.accepted_ids?.length} câu đạt, {review.rejected_ids?.length ?? 0} câu bị loại, {review.uncertain_ids?.length ?? 0} câu chưa rõ.
    </p>)}
    <p>Ngưỡng cosine {formatScore(dedupResult.report.threshold)}, {dedupResult.report.embedding_calls} lượt gọi embedding.</p>
    {dedupResult.report.final_pairs && <p>Đã kiểm {dedupResult.report.final_pairs.checked_pairs} cặp, cosine lớn nhất {formatScore(dedupResult.report.final_pairs.max_similarity)}.</p>}
    <p>{dedupResult.report.embedding_origin === "fixture" ? "Dùng vector giả lập." : "Vector từ client embedding đã cấu hình."} Kiểm tra tự động chưa đánh giá toàn bộ chất lượng ngữ nghĩa.</p>
    {!!dedupResult.report.reviews?.length && <details className="prompt-tech-raw">
      <summary>Chi tiết kỹ thuật</summary><pre>{JSON.stringify(dedupResult.report.reviews, null, 2)}</pre>
    </details>}
  </details>;
  return <section className="prompt-generation" aria-label="Sinh và kiểm tra bộ câu hỏi" aria-busy={locked}>
    {/* A supplied set is shown under the brand line already on the page; fixtures keep their label. */}
    {(!suppliedResult || mode === "fixture") && !integratedForm &&
      (!compact || compactHeaderRight || mode === "fixture") && <div className="prompt-toolbar">
      {(!compact || mode === "fixture") && <span className="prompt-profile-name">{brand.attributes.name || "Chưa có tên thương hiệu"}, hồ sơ {profileSourceLabels[profileSource(brand)].toLocaleLowerCase("vi")}</span>}
      {mode === "fixture" && <span className="prompt-mode">{suppliedResult ? "Bộ câu hỏi mẫu" : "Mẫu offline, không gọi AI"}</span>}
      {mode === "fixture" && sampleTopics.length > 0 && <button className="button" type="button" disabled={busy}
        onClick={() => edit(sampleTopics.join("\n"))}>Điền chủ đề mẫu</button>}
      {compact && compactHeaderRight}
    </div>}
    {!suppliedResult && compact && <div className="prompt-topic-summary">
      <span className="sr-only">Chủ đề</span>
      <ul aria-label="Chủ đề đã dùng">
        {(handoff?.savedSet?.topics ?? topicsText.split("\n")).map(t => t.trim()).filter(Boolean).map(topic => (
          <li key={topic} title={topic}>{(() => {
            const count = topicCounts?.[topic] != null && <span className="prompt-topic-summary-count">{topicCounts[topic]} câu</span>;
            return onTopicFilter
            ? <button type="button" aria-pressed={sharedTopic === topic}
                aria-label={`${topic}: lọc bảng câu hỏi theo chủ đề này`}
                onClick={() => onTopicFilter(sharedTopic === topic ? "" : topic)}>
                <span>{topic}</span>{count}
              </button>
            : <>{topic}{count}</>; })()}</li>
        ))}
      </ul>
    </div>}
    {integratedForm && <form className="prompt-topic-new" onSubmit={submit} noValidate>
      <div className="prompt-topic-new-head">
        <div className="prompt-topic-new-title">
          <label htmlFor={`${id}-topics`}>Chủ đề được chọn</label>
          <div className="prompt-profile-meta">
            <span className="prompt-profile-name">
              {brand.attributes.name || "Chưa có tên thương hiệu"}, hồ sơ {profileSourceLabels[profileSource(brand)].toLocaleLowerCase("vi")}
            </span>
            <span className="prompt-profile-sep" aria-hidden="true">;</span>
            <span className="prompt-profile-stat">
              {brand.attributes.personas.length} chân dung
              {(brand.attributes.competitors?.length ?? 0) > 0 ? `, ${brand.attributes.competitors.length} đối thủ` : ""}
            </span>
          </div>
        </div>
        <div className="prompt-topic-head-actions">
          {!locked && !!reuseSets.length && <QuestionReusePopover label="Chọn từ câu hỏi cũ" icon={<History size={14} aria-hidden="true" />}>
            <div className="prompt-reuse-list">
              {(chosenSource ? [chosenSource] : reuseSets).map(source => <div key={source.key} className="prompt-reuse-group">
                <strong>{source.label}</strong>
                {source.promptSet.topics.map(topic => {
                  const attached = reuseTopics.some(item => topicKey(item) === topicKey(topic));
                  const inList = topicItems.some(item => topicKey(item) === topicKey(topic));
                  const count = source.promptSet.prompts.filter(row => row.topic === topic).length;
                  return <button key={topic} type="button" disabled={attached || (!inList && topicsFull) || !count}
                    onClick={event => { usePreviousTopic(source, topic); const menu = event.currentTarget.closest("details");
                      if (menu) { menu.open = false; menu.querySelector("summary")?.focus(); } }}>
                    <span>{topic}</span><small>{attached ? "Đã chọn" : `${count} câu`}</small>
                  </button>;
                })}
              </div>)}
            </div>
          </QuestionReusePopover>}
        {!locked && suggestTopics && (
          <button
            type="button"
            className="button button-secondary prompt-topic-suggest-btn"
            disabled={aiSuggestLoading}
            onClick={() => void requestAiTopics()}
          >
            {aiSuggestLoading ? <Loader2 size={14} className="spin" aria-hidden="true" /> : <Sparkles size={14} aria-hidden="true" />}
            {aiSuggestLoading ? "Đang gợi ý…" : "Gợi ý chủ đề AI"}
          </button>
        )}
        </div>
      </div>
      <p className="prompt-topic-new-lead" id={`${id}-hint`}>
        Chọn 1 đến 3 chủ đề trọng tâm để AI sinh bộ câu hỏi khách hàng theo đúng chân dung và ý định tìm kiếm.
      </p>

      {topicItems.length > 0 && (
        <ol className="prompt-topic-cards" aria-label="Danh sách chủ đề đã chọn">
          {topicItems.map((topic, index) => (
            <li key={`${topic}-${index}`} className="prompt-topic-card">
              <span className="prompt-topic-num" aria-hidden="true">{index + 1}</span>
              {editingIndex === index ? (
                <div className="prompt-topic-edit-row">
                  <input
                    type="text"
                    value={editingDraft}
                    maxLength={160}
                    autoFocus
                    disabled={locked}
                    aria-label={`Sửa chủ đề ${index + 1}`}
                    onChange={e => setEditingDraft(e.target.value)}
                    onKeyDown={e => {
                      if (e.key === "Enter") { e.preventDefault(); saveEditTopic(); }
                      else if (e.key === "Escape") { setEditingIndex(null); setEditingDraft(""); }
                    }}
                  />
                  <button type="button" className="button button-secondary prompt-topic-row-btn" onClick={saveEditTopic}>
                    <Check size={13} aria-hidden="true" /> Lưu
                  </button>
                  <button type="button" className="button button-secondary prompt-topic-row-btn" onClick={() => { setEditingIndex(null); setEditingDraft(""); }}>
                    Hủy
                  </button>
                </div>
              ) : (
                <>
                  <span className="prompt-topic-card-text">{topic}</span>
                  {!locked && <div className="prompt-topic-card-actions">
                    {reuseTopics.some(item => topicKey(item) === topicKey(topic)) && chosenSource && (() => {
                      const rows = chosenSource.promptSet.prompts.filter(row => topicKey(row.topic) === topicKey(topic));
                      const selected = rows.filter(row => reuseIds.includes(row.id)).length;
                      return <QuestionReusePopover label={`Câu hỏi cũ (${selected}/${rows.length})`} name={`Chọn câu hỏi cũ cho chủ đề ${topic}`}>
                        <div className="prompt-reuse-list">
                          {rows.map(row => <label key={row.id} className="prompt-reuse-option">
                            <input type="checkbox" checked={reuseIds.includes(row.id)}
                              disabled={keptRows.length >= 30 && !reuseIds.includes(row.id)}
                              onChange={event => setReuseIds(ids => event.target.checked ? [...ids, row.id] : ids.filter(key => key !== row.id))} />
                            <span>{row.text}<small>{intentLabels[row.intent]}</small></span>
                          </label>)}
                        </div>
                      </QuestionReusePopover>;
                    })()}

                    <button
                      type="button"
                      className="prompt-topic-icon-btn"
                      aria-label={`Sửa chủ đề ${topic}`}
                      title="Sửa chủ đề"
                      onClick={() => startEditTopic(index)}
                    >
                      <Pencil size={14} aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      className="prompt-topic-icon-btn is-danger"
                      aria-label={`Xóa chủ đề ${topic}`}
                      title="Xóa chủ đề"
                      onClick={() => removeTopicAt(index)}
                    >
                      <X size={14} aria-hidden="true" />
                    </button>
                  </div>}
                </>
              )}
            </li>
          ))}
        </ol>
      )}

      {!locked && <div className="prompt-topic-input-bar">
        <input
          id={`${id}-topics`}
          type="text"
          value={topicDraft}
          maxLength={160}
          disabled={topicsFull}
          aria-describedby={`${id}-hint ${id}-count`}
          onChange={e => {
            if (!handoff?.collapsed) handoff?.onProgress?.("idle");
            setTopicDraft(e.target.value);
            if (error) setError("");
          }}
          onKeyDown={handleDraftKeyDown}
          placeholder={
            topicsFull
              ? "Đã đủ 3/3 chủ đề, sửa hoặc xóa bớt để thêm chủ đề mới"
              : "Nhập chủ đề mới rồi nhấn Enter hoặc bấm Thêm…"
          }
        />
        <button
          type="button"
          className="button button-secondary prompt-topic-add-btn"
          disabled={topicsFull || !topicDraft.trim()}
          onClick={addTopicsFromDraft}
        >
          <Plus size={14} aria-hidden="true" />
          Thêm chủ đề
        </button>
      </div>}

      {aiSuggestError && <p className="error-inline" role="alert">{aiSuggestError}</p>}

      {!locked && aiSuggestions.length > 0 && (
        <div className="prompt-topic-ai-box">
          <span className="prompt-topic-ai-label">
            <Sparkles size={12} aria-hidden="true" /> Chọn nhanh từ gợi ý AI
          </span>
          {aiSuggestions.length < AI_TOPIC_SUGGESTION_COUNT && <p className="prompt-topic-new-lead" role="status">
            Tìm được {aiSuggestions.length}/{AI_TOPIC_SUGGESTION_COUNT} gợi ý. Bạn có thể chọn hoặc tự nhập thêm.
          </p>}
          <div className="prompt-topic-ai-list" role="group" aria-label="Gợi ý chủ đề từ AI">
            {aiSuggestions.map(item => {
              const selected = topicItems.some(t => t.toLowerCase() === item.toLowerCase());
              return (
                <button
                  key={item}
                  type="button"
                  className={`prompt-topic-ai-option${selected ? " is-selected" : ""}`}
                  aria-pressed={selected}
                  disabled={locked || (!selected && topicsFull)}
                  onClick={() => toggleSuggestedTopic(item)}
                >
                  <span className="prompt-topic-ai-check" aria-hidden="true">
                    {selected && <Check size={11} strokeWidth={3} />}
                  </span>
                  <span>{item}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {!locked && (() => {
        // Said before the run: an identical topic group replaces that saved set, and a topic shared
        // with another set may yield questions that repeat across the two sets (B04 checks one set).
        const norm = (topic: string) => topic.trim().toLowerCase();
        const chosen = topicItems.map(norm);
        if (!chosen.length) return null;
        const groupKey = (topics: string[]) => [...topics.map(norm)].sort().join("\n");
        const same = existingSets.find(item => groupKey(item.topics) === groupKey(topicItems));
        if (same) return <p className="prompt-topic-overlap" role="status">
          Trùng đúng các chủ đề của bộ “{same.label}”. Tạo bộ này sẽ thay bộ đó; kết quả đo cũ vẫn được giữ.</p>;
        const shared = existingSets.flatMap(item => item.topics.filter(topic => chosen.includes(norm(topic)))
          .map(topic => ({ topic, label: item.label })));
        if (!shared.length) return null;
        return <p className="prompt-topic-overlap" role="status">
          {shared.map(row => `“${row.topic}” đã có trong bộ “${row.label}”`).join("; ")}. Câu hỏi về chủ đề này có thể lặp
          giữa hai bộ, vì lọc trùng chỉ so trong từng bộ.</p>;
      })()}

      <div className="prompt-topic-new-foot" ref={topicFooterRef}>
        <span id={`${id}-count`} className="prompt-topic-count" data-state={topicCount > 3 ? "over" : topicCount ? "ok" : "empty"}>
          {topicCount > 3 ? `${topicCount} chủ đề, tối đa 3` : `${topicCount}/3 chủ đề`}</span>
        <small>
          {locked
            ? "Đang tạo bộ câu hỏi từ các chủ đề đã chọn…"
            : keptRows.length
              ? `Giữ nguyên ${keptRows.length} câu cũ, ${keptRows.length < 30 ? `sinh thêm ${30 - keptRows.length} câu mới` : "không sinh thêm câu mới"}.`
              : showTechnical
              ? "Phủ đủ 4 ý định (≥ 15%/ý định), nhắc thương hiệu ≤ 10% và tự lọc trùng ngữ nghĩa (cosine < 0,9)."
              : "AI tự sinh 30 câu hỏi đa dạng theo 4 ý định tìm kiếm và tự lọc bỏ các câu trùng ý."}
        </small>
        {!locked && <button className="button button-primary" disabled={!topicCount}><Sparkles size={16} aria-hidden="true" />Tạo bộ câu hỏi</button>}
      </div>
    </form>}
    {!suppliedResult && !compact && !integratedForm && <form className="prompt-topic-form" onSubmit={submit} noValidate>
      <label htmlFor={`${id}-topics`}>Chủ đề được chọn</label>
      <textarea id={`${id}-topics`} rows={3} value={topicsText} disabled={locked}
        aria-describedby={`${id}-hint`} onChange={e => edit(e.target.value)} placeholder="Mỗi dòng một chủ đề" />
      <div className="prompt-toolbar"><small id={`${id}-hint`}>Nhập từ 1 đến 3 chủ đề, mỗi dòng một chủ đề.</small>
        <button className="button button-primary" disabled={locked}><Sparkles size={16} aria-hidden="true" />{busy ? "Đang xử lý…" : mode === "fixture" ? "Xem bộ câu hỏi mẫu" : handoff?.integrated ? "Tạo bộ câu hỏi" : "Sinh bộ câu hỏi"}</button>
      </div>
    </form>}
    {/* In the integrated page the progress bar above already says what is running. */}
    <div role="status" aria-live="polite">
      {handoff?.pending
        ? <p>Đang lưu bộ câu hỏi và lọc trùng…</p>
        : busy
          ? <p>{dedupBusy
            ? (showTechnical ? "Đang kiểm embedding và loại trùng…" : "Đang lọc bỏ các câu hỏi trùng ý…")
            : (showTechnical ? "Đang sinh và kiểm tra quy tắc…" : "AI đang tạo và tự rà soát bộ câu hỏi theo hồ sơ thương hiệu…")}</p>
          : !result && !error && !compact && !integratedForm && <p className="muted">Chưa có câu hỏi. Nhập chủ đề để bắt đầu.</p>}
    </div>
    {(error || handoff?.error) && <p role="alert" className="error-inline">{error || handoff?.error}</p>}
    {result?.saveError && !saved && !handoff?.error && !handoff?.pending && <p role="alert" className="error-inline">
      Chưa lưu bộ câu hỏi. {result.saveError} Bấm Chuyển sang lọc trùng để thử lưu lại.
    </p>}
    {showTechnical && failure && report?.total != null && report.brand_mention_count != null &&
      issues.some(issue => issue.code === "brand_ratio_exceeded") &&
      <p>{report.brand_mention_count}/{report.total} câu nhắc thương hiệu, tối đa {Math.floor(report.total / 10)}.</p>}
    {showTechnical && failure && <p>{failure.attempts} lượt sinh, {failure.repairs} lần sửa.</p>}
    {failure?.error.clarification_questions.length ? <ul>{failure.error.clarification_questions.map((q, i) => <li key={i}>{q.question}</li>)}</ul> : null}
    {showTechnical && report && !compact && !dedupResult && <div className="prompt-report" aria-label="Báo cáo kiểm tra quy tắc">
      <div className={`prompt-report-title ${report.passed ? "is-passed" : "is-warning"}`}>
        {report.passed ? <CheckCircle2 size={17} aria-hidden="true" /> : <CircleAlert size={17} aria-hidden="true" />}
        <strong>{report.passed ? "Đạt kiểm tra quy tắc B03" : "Còn vi phạm quy tắc"}</strong>
        {saved && result && !handoff?.integrated && <span className="prompt-mode">Đã lưu bộ câu hỏi v{result.prompt_set.version}, trước lọc trùng</span>}
      </div>
      {dedupResult ? <p className="prompt-report-line">{[
        report.total != null ? `${report.total} câu` : "",
        report.intent_counts ? intents.map(intent => `${intentLabels[intent]} ${report.intent_counts?.[intent] ?? 0}`).join(", ") : "",
        report.brand_mention_count != null ? `${report.brand_mention_count} câu nhắc thương hiệu` : "",
      ].filter(Boolean).join(", ")}</p> : <div className="prompt-metrics">
        {report.total != null && <div><strong>{report.total}</strong><span>Câu hỏi</span></div>}
        {report.brand_mention_count != null && <div><strong>{report.brand_mention_count}</strong><span>Câu nhắc thương hiệu</span></div>}
        {report.intent_counts && intents.map(intent => <div key={intent}><strong>{report.intent_counts?.[intent] ?? 0}</strong><span>{intentLabels[intent]}</span></div>)}
      </div>}
      <details className="prompt-tech">
        <summary>Phạm vi kiểm tra B03</summary>
        <p>{report.semantic_quality === "model_assisted_intent_review" ? "Ý định đã được model đối chiếu theo nội dung. Độ tự nhiên và hữu ích vẫn cần rà soát." : "Chưa đánh giá độ đúng của intent, độ tự nhiên hoặc độ hữu ích của câu hỏi."}</p>
        {!suppliedResult && !!result?.attempts && <p>{result.attempts} lượt sinh, {result.repairs} lượt sửa.</p>}
        {!!result?.planning?.calls && <p>{result.planning.calls} lượt lập kế hoạch khía cạnh theo chủ đề, {result.planning.review_calls ?? 0} lượt rà ý định kế hoạch.</p>}
        {report.brand_mention_ratio != null && <p>Tỷ lệ câu nhắc thương hiệu {formatPercent(report.brand_mention_ratio)}.</p>}
      </details>
    </div>}
    {result?.report.passed && handoff && !handoff.integrated && <button className="button button-primary prompt-next" type="button"
      disabled={locked} onClick={handoff.open}>Chuyển sang lọc trùng <ArrowRight size={16} aria-hidden="true" /></button>}
    {result && deduplicate && <button className="button" type="button" disabled={busy} onClick={runDedup}>
      {dedupBusy ? "Đang kiểm B04…" : "Kiểm tra trùng ngữ nghĩa B04"}
    </button>}
    {dedupResult && (showTechnical || dedupResult.status !== "passed" || reviewing) && <div className={`prompt-report${dedupResult.status === "passed" && !reviewing ? " is-compact-passed" : ""}`} aria-label="Báo cáo B04">
      <div className={`prompt-report-title ${dedupResult.status === "passed" ? "is-passed" : "is-warning"}`}>
        {dedupResult.status === "passed" ? <CheckCircle2 size={16} aria-hidden="true" /> : <CircleAlert size={16} aria-hidden="true" />}
        <strong>{dedupResult.status === "passed" ? `Đạt lọc trùng: bộ câu hỏi v${dedupResult.prompt_set?.version}`
          : dedupResult.status === "needs_review" ? "Cần rà soát các câu gần giống nhau" : "Chưa đạt kiểm tra lọc trùng"}</strong>
        {dedupResult.status === "passed" && !reviewing && (
          <span className="prompt-report-inline-stat">
            {dedupResult.report.kept_ids.length} câu hỏi{removed.length > 0 ? `, đã lọc ${removed.length} câu trùng` : ""}
          </span>
        )}
      </div>
      {!reviewing && dedupResult.report.issues.some(issue => issue.code === "semantic_pairs_need_review") &&
        <p role="status">Có cặp cần bạn quyết định. Chọn giữ cả hai, bỏ một câu hoặc sửa nội dung ở phần bên dưới.</p>}
      {dedupResult.status !== "passed" && showTechnical && (
        <div className="prompt-metrics">
          <div><strong>{dedupResult.report.compared_count ?? rows.length}</strong><span>Câu đã đối chiếu</span></div>
          <div><strong>{dedupResult.report.kept_ids.length}</strong><span>Câu giữ lại</span></div>
          <div><strong>{removed.length}</strong><span>Câu bị loại</span></div>
          <div><strong>{dedupResult.report.generator_calls}</strong><span>Lượt bổ sung</span></div>
        </div>
      )}
      {showTechnical && !reviewing && b04Details}
      {!pairReview && !!dedupResult.report.final_pairs?.protected_pairs?.length && <details open>
        <summary>Vượt ngưỡng cosine nhưng khác tiêu chí so sánh</summary>
        <p>B04 giữ cả hai câu trong kết quả tạm để rà trước khi lưu phiên bản mới.</p>
        <ul>{dedupResult.report.final_pairs.protected_pairs.map(pair => <li key={`${pair.left_id}/${pair.right_id}`}>
          <strong>{promptIdLabel(pair.left_id, manualIds)} ↔ {promptIdLabel(pair.right_id, manualIds)}</strong>, cosine {formatScore(pair.similarity)}
          <div>{rows.find(row => row.id === pair.left_id)?.text}</div>
          <div>{rows.find(row => row.id === pair.right_id)?.text}</div>
        </li>)}</ul>
      </details>}
      {!pairReview && !!dedupResult.report.final_pairs?.review_pairs?.length && <details open>
        <summary>Cặp gần trùng cần rà ({dedupResult.report.final_pairs.review_pair_count})</summary>
        <p>Các câu này vẫn được giữ. Danh sách hiển thị tối đa 12 cặp để đối chiếu.</p>
        <ul>{dedupResult.report.final_pairs.review_pairs.map(pair => <li key={`${pair.left_id}/${pair.right_id}`}>
          <strong>{promptIdLabel(pair.left_id, manualIds)} ↔ {promptIdLabel(pair.right_id, manualIds)}</strong>, cosine {formatScore(pair.similarity)},
          {pair.reason === "similar_purchase_request" ? " Nhu cầu mua tương tự" : " Sát ngưỡng lọc"}
          <div>{rows.find(row => row.id === pair.left_id)?.text}</div>
          <div>{rows.find(row => row.id === pair.right_id)?.text}</div>
        </li>)}</ul>
      </details>}
      {dedupResult.report.pair_reviews?.filter(review => review.status === 'failed').map((review, index) => <details key={index} open>
        <summary>Rà cặp chưa hoàn tất</summary>
        <p>Đã có {review.judgments.length} kết luận; còn {review.missing_pairs?.length ?? 'một số'} cặp chưa rà xong.</p>
        {review.error && <details className="prompt-tech-raw"><summary>Chi tiết kỹ thuật</summary>
          <p><code>{review.error.code}</code>{review.error.http_status != null && `, HTTP ${review.error.http_status}`}</p>
          {!!review.error.schema_issues?.length && <ul>{review.error.schema_issues.map((issue, i) =>
            <li key={i}><code>{issue.path}</code>: {issue.keyword}</li>)}</ul>}
        </details>}
      </details>)}
      {pairReview}
      {!dedupResult.prompt_set && !reviewing && <p>Bảng dưới là dữ liệu tạm và câu bị loại để đối chiếu, chưa phải tập đạt yêu cầu.</p>}
      {!pairReview && removed.length > 0 && <details open><summary>Cặp giữ/bỏ theo từng vòng</summary><ul>{removed.map((r, i) =>
        <li key={i}>Giữ {r.kept_id}, bỏ {r.dropped_id}, cosine {formatScore(r.similarity)}</li>)}</ul></details>}
    </div>}
    {showTechnical && issues.length > 0 && !compact && !reviewing && <details className="prompt-issues" open><summary>Vi phạm ({issues.length})</summary>
      <ul>{issues.map((i, index) => <li key={index}>
        {issueWhere(i) && <strong>{issueWhere(i)}: </strong>}
        {i.code === 'intent_semantic_mismatch' && typeof i.expected === 'string' && typeof i.actual === 'string'
          ? `Nội dung đang thuộc ${intentLabels[i.actual as Intent] ?? 'ý định chưa rõ'}, cần viết lại đúng ${intentLabels[i.expected as Intent] ?? i.expected}.`
          : issueLabel(i.code)}
        {i.code === 'intent_semantic_mismatch' && report?.intent_diagnostics?.filter(row => i.path === `/prompts/${row.index}/intent`).map(row =>
          <div key={row.prompt_id}><p>{row.text}</p><small>{row.reason}</small></div>)}
        {i.code === 'intent_review_failed' && (() => { const cause = intentReviewCause(failure?.report?.intent_review_causes);
          return cause && <div><small>{cause}</small></div>; })()}
        {i.code !== 'intent_semantic_mismatch' && (() => { const detail = failedRowDetail(i, failure);
          return detail && <div><p>{detail.text}</p>{detail.reason && <small>{detail.reason}</small>}</div>; })()}
      </li>)}</ul>
      <details className="prompt-tech-raw"><summary>Chi tiết kỹ thuật</summary>
        <ul>{issues.map((i, index) => <li key={index}><code>{i.code}</code>, <code>{i.path}</code>{i.prompt_id && `, ${i.prompt_id}`}</li>)}</ul>
      </details>
    </details>}
    {result && !compact && (() => {
      const hasExtraComparedRows = !!dedupResult && (rows.length > dedupResult.report.kept_ids.length || removed.length > 0);
      const showIssuesCol = !finalOnly || issues.length > 0;
      // Stats of the set itself (kept rows once B04 ran), so they match what is measured in UC07.
      const statRows = dedupResult ? rows.filter(p => keptIds.has(p.id)) : rows;
      const statTotal = statRows.length;
      const mentionCount = statRows.filter(mentionsBrand).length;
      const share = (n: number) => statTotal ? Math.round(n * 100 / statTotal) : 0;
      const intentCounts = intents.map(intent => ({ intent, n: statRows.filter(p => p.intent === intent).length }));
      const mentionMax = Math.floor(statTotal / 10);
      // Summary of the set in a panel beside the table: intent mix against the 15% floor, then brand
      // mentions. Questions per topic sit beside the topic names at the top of the page. Rows filter the table.
      const intentOk = intentCounts.every(({ n }) => share(n) >= 15);
      const mentionOk = mentionCount <= mentionMax;
      const verdict = (ok: boolean) => <span className={`prompt-summary-verdict${ok ? " is-ok" : " is-bad"}`}>
        {ok ? <Check size={12} strokeWidth={2.5} aria-hidden="true" /> : <CircleAlert size={12} aria-hidden="true" />}
        {ok ? "Đạt" : "Chưa đạt"}</span>;
      const statsShown = statsOpen && statTotal > 0;
      // Coverage counts what the profile and the chosen topics offer against what the kept set uses.
      const topicsUsed = new Set(statRows.map(p => p.topic));
      const personasUsed = new Set(statRows.map(p => p.persona));
      const personasListed = brand.attributes.personas.length;
      const pairsWaiting = openPairCount(dedupResult);
      const ready = dedupResult?.status === "passed" && !!dedupResult.prompt_set;
      const stats = statsShown && <section className="prompt-summary" id={`${id}-stats`} aria-label="Thống kê bộ câu hỏi"
        onKeyDown={event => { if (event.key === "Escape") toggleStats(false); }}>
        <header className="prompt-summary-head">
          <h2>Thống kê</h2><small>{statTotal} câu</small>
          <button type="button" aria-label="Đóng thống kê" title="Đóng thống kê" onClick={() => toggleStats(false)}>
            <X size={16} aria-hidden="true" /></button>
        </header>
        <div className="prompt-summary-section">
          <header><h3>Ý định tìm kiếm</h3><small>mỗi ý định từ 15%</small>{verdict(intentOk)}</header>
          <ul className="prompt-summary-rows">{intentCounts.map(({ intent, n }) => <li key={intent}>
            <SummaryBar label={intentLabels[intent]} n={n} share={share(n)} mark={15} low={share(n) < 15}
              pressed={intentFilter === intent} title="Bấm để lọc bảng theo ý định này"
              onClick={() => setIntentFilter(intentFilter === intent ? "" : intent)} /></li>)}</ul>
          <div className="prompt-summary-mention">
            <header><h3>Nhắc thương hiệu</h3><small>tối đa 10%</small>{verdict(mentionOk)}</header>
            <button type="button" aria-pressed={mentionFilter} className={mentionOk ? "" : "is-low"}
              title="Bấm để xem các câu nêu tên thương hiệu" onClick={() => setMentionFilter(!mentionFilter)}>
              <span className="prompt-summary-count">{mentionCount}</span>
              <span className="prompt-summary-mention-name">câu nêu tên {brand.attributes.name}</span>
              <span className="prompt-summary-share">{share(mentionCount)}%</span>
            </button>
          </div>
        </div>
        <div className="prompt-summary-section">
          <header><h3>Độ phủ</h3></header>
          <ul className="prompt-summary-facts">
            <li>{topicsUsed.size} chủ đề có câu hỏi</li>
            {personasListed > 0 && <li>{[...personasUsed].filter(id => brand.attributes.personas.some(x => x.id === id)).length}/{personasListed} chân dung khách hàng có câu hỏi</li>}
            {dedupResult && <li>{removed.length} câu đã bị loại vì trùng ý</li>}
            {pairsWaiting > 0 && <li>{pairsWaiting} cặp câu gần giống còn chờ bạn xác nhận</li>}
          </ul>
          {dedupResult && <p className="prompt-summary-ready" data-ready={ready ? "yes" : "no"}>{ready
            ? `Bộ câu hỏi v${dedupResult.prompt_set?.version} đã qua lọc trùng, dùng được cho phép đo độ hiện diện.`
            : "Chưa dùng được cho phép đo độ hiện diện: bộ câu hỏi cần qua lọc trùng trước."}</p>}
          <p className="prompt-summary-note">Đây là kiểm tra tự động theo quy tắc, chưa phải đánh giá chất lượng của người đọc.</p>
        </div>
      </section>;
      const table = <div className="prompt-results">
        <div className="prompt-filters">
          <label className="prompt-filter-inline">
            <span>Ý định</span>
            <select value={intentFilter} onChange={e => setIntentFilter(e.target.value)}>
              <option value="">Tất cả ý định</option>{intents.map(i => <option key={i} value={i}>{intentLabels[i]}</option>)}
            </select>
          </label>
          {/* With topic chips above, the chips filter the table; a select would repeat them. */}
          {!onTopicFilter && result.prompt_set.topics.length > 1 && (
            <label className="prompt-filter-inline">
              <span>Chủ đề</span>
              <select value={topicFilter} onChange={e => setTopicFilter(e.target.value)}>
                <option value="">Tất cả chủ đề</option>{result.prompt_set.topics.map(t => <option key={t}>{t}</option>)}
              </select>
            </label>
          )}
          {dedupResult?.status === "passed" && hasExtraComparedRows && (
            <label className="prompt-filter-inline">
              <span>Hiển thị</span>
              <select value={showCompared ? "all" : "final"} onChange={e => setShowCompared(e.target.value === "all")}>
                <option value="final">Bộ câu hỏi cuối</option><option value="all">Tất cả câu đã đối chiếu</option>
              </select>
            </label>
          )}
          <span className="prompt-filter-count">{finalOnly
            ? (filtered.length === shownRows.length ? `${shownRows.length} câu` : `${filtered.length}/${shownRows.length} câu`)
            : dedupResult
              ? `Đang xem ${filtered.length}/${rows.length} câu, giữ ${visibleKept}, loại ${visibleDropped}${spare > 0 ? `, dự phòng ${spare}` : ""}`
              : `${filtered.length}/${rows.length} câu`}
            {filtering && <button type="button" className="prompt-filter-clear" onClick={() => {
              setIntentFilter(""); setTopicFilter(""); setMentionFilter(false);
            }}><X size={13} aria-hidden="true" />Bỏ lọc</button>}</span>
          {statTotal > 0 && <button ref={statsButton} type="button" className="prompt-stats-toggle" aria-expanded={statsShown}
            aria-controls={statsShown ? `${id}-stats` : undefined} onClick={() => toggleStats(!statsShown)}>
            <ChartNoAxesColumn size={15} aria-hidden="true" />Thống kê
            {/* A broken rule must be noticeable while the panel is folded. */}
            {intentOk && mentionOk ? <Check className="is-ok" size={14} strokeWidth={2.5} aria-hidden="true" />
              : <CircleAlert className="is-bad" size={14} aria-hidden="true" />}
            <span className="sr-only">{intentOk && mentionOk ? ", đạt" : ", có mục chưa đạt"}</span>
          </button>}
        </div>
        <div className={`prompt-results-body${statsShown ? " has-stats" : ""}`}>
        {stats}
        <div className="prompt-table-scroll" role="region" aria-label="Bảng câu hỏi" tabIndex={0}><table role="table">
          <caption className="sr-only">Bộ câu hỏi và vi phạm theo từng câu</caption>
          <colgroup>
            <col className="col-id" />
            <col className="col-question" />
            <col className="col-keywords" />
            <col className="col-persona" />
            <col className="col-intent" />
            <col className="col-topic" />
            <col className="col-brand" />
            {dedupResult && !finalOnly && <col className="col-state" />}
            {showIssuesCol && <col className="col-issues" />}
          </colgroup>
          <thead role="rowgroup">
            <tr role="row">
              <th scope="col" role="columnheader">{finalOnly ? "#" : "ID"}</th>
              <th scope="col" role="columnheader">Câu hỏi</th>
              <th scope="col" role="columnheader">Từ khóa</th>
              <th scope="col" role="columnheader">Chân dung</th>
              <th scope="col" role="columnheader">Ý định</th>
              <th scope="col" role="columnheader">Chủ đề</th>
              <th scope="col" role="columnheader">Nhắc tên</th>
              {dedupResult && !finalOnly && <th scope="col" role="columnheader">Lọc trùng</th>}
              {showIssuesCol && <th scope="col" role="columnheader">Vi phạm</th>}
            </tr>
          </thead>
          <tbody role="rowgroup">{filtered.map((p, index) => {
            const keywords = p.keywords?.join(", ") || "Chưa có";
            const persona = brand.attributes.personas.find(x => x.id === p.persona);
            const mention = mentionsBrand(p) ? "Có" : "Không";
            const issue = showIssuesCol ? issueSummary(issues.filter(i => i.prompt_id === p.id)) : undefined;
            return <tr role="row" key={`${p.id}-${index}`}>
            <td role="cell" className="prompt-row-id" title={p.id}>{finalOnly ? index + 1 : promptIdLabel(p.id, manualIds)}</td>
            <td role="cell" className="prompt-row-question">{p.text}
              {isManualPrompt(p.id) && <span className="prompt-row-manual">Tự thêm</span>}</td>
            <td role="cell" className="prompt-row-keywords"><span className="prompt-mobile-field" aria-hidden="true">Từ khóa</span>{p.keywords?.length ? keywords : <span className="prompt-row-muted">{keywords}</span>}</td>
            <td role="cell" className="prompt-row-persona-cell"><span className="prompt-mobile-field" aria-hidden="true">Chân dung</span><PersonaCell persona={persona} fallback={p.persona} /></td>
            <td role="cell" className="prompt-row-intent-cell"><span className="prompt-mobile-field" aria-hidden="true">Ý định</span><span className={`prompt-intent intent-${p.intent}`}>{intentLabels[p.intent]}</span></td>
            <td role="cell" className="prompt-row-topic" title={p.topic}><span className="prompt-mobile-field" aria-hidden="true">Chủ đề</span><span className="prompt-row-topic-clamp">{p.topic}</span></td>
            <td role="cell" className="prompt-row-brand"><span className="prompt-mobile-field" aria-hidden="true">Nhắc tên</span>{mentionsBrand(p) ? mention : <span className="prompt-row-muted">{mention}</span>}</td>
            {dedupResult && !finalOnly && <td role="cell" className="prompt-row-review"><span className="prompt-mobile-field" aria-hidden="true">Lọc trùng</span>{keptIds.has(p.id) ? <span className="prompt-row-state is-kept">Giữ</span>
              : droppedIds.has(p.id) ? <span className="prompt-row-state is-dropped">Loại vì trùng</span>
                : <span className="prompt-row-state">{dedupResult.status === "passed" ? "Dự phòng chưa dùng" : "Chưa kết luận"}</span>}</td>}
            {showIssuesCol && <td role="cell" className="prompt-row-review"><span className="prompt-mobile-field" aria-hidden="true">Vi phạm</span>{issue || <span className="prompt-row-ok">{report ? "Đạt" : "Chưa kiểm tra"}</span>}</td>}
          </tr>;
          })}</tbody>
        </table>
          {!filtered.length && <p className="prompt-table-empty">Không có câu hỏi khớp bộ lọc.</p>}
        </div>
        </div>
      </div>;
      return reviewing ? <details className="prompt-review-table">
        <summary>Xem toàn bộ {rows.length} câu đã đối chiếu</summary>
        <p className="prompt-review-table-note">Dữ liệu tạm gồm cả câu bị loại, chưa phải bộ câu hỏi đạt yêu cầu.</p>
        {table}
      </details> : table;
    })()}
    {showTechnical && reviewing && b04Details}
  </section>;
}

/** One row of the set summary: count against a limit mark; clicking filters the table. */
function SummaryBar({ label, n, share, mark, low, pressed, title, onClick }: { label: string; n: number; share: number;
  mark: number; low: boolean; pressed: boolean; title: string; onClick: () => void }) {
  return <button type="button" aria-pressed={pressed} className={low ? "is-low" : ""} title={title} onClick={onClick}>
    <span className="prompt-summary-name">{label}</span>
    <span className="prompt-summary-track" aria-hidden="true">
      <span className="prompt-summary-fill" style={{ width: `${share}%` }} />
      <span className="prompt-summary-floor" style={{ left: `${mark}%` }} />
    </span>
    <span className="prompt-summary-count">{n}</span>
    <span className="prompt-summary-share">{share}%</span>
  </button>;
}
