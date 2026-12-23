import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CircleAlert, Clock, FileText, Loader2 } from "lucide-react";
import type { Article } from "../../types";
import { isRunning } from "../../components";
import { AgentMascot } from "./AgentMascot";
import {
  agentByNode,
  agentTask,
  activeArticleAgents,
  articleAgents,
  editorialRounds,
  type ArticleAgent,
} from "./articleAgents";
import { computeAgentTiming } from "./agentTiming";

const steps: ArticleAgent[] = [
  "research",
  "curator",
  "outline",
  "writer",
  "check",
  "editor",
];

const MAX_IDLE_GAP_MS = 10 * 60 * 1000;

function sumEventSpan(
  timed: { event: Article["trace"][number]; ms: number }[],
  isActiveRun: boolean,
  nowMs: number,
  updatedAt?: string,
): number {
  if (!timed.length) return 0;
  let total = 0;
  let segStart: number | null = timed[0].ms;
  let lastMs = timed[0].ms;

  for (let i = 1; i < timed.length; i += 1) {
    const { event, ms } = timed[i];
    if (segStart === null) {
      segStart = ms;
    } else if (ms - lastMs > MAX_IDLE_GAP_MS) {
      total += Math.max(0, lastMs - segStart);
      segStart = event.node === "error" ? null : ms;
    } else if (event.node === "error") {
      total += Math.max(0, ms - segStart);
      segStart = null;
    }
    lastMs = ms;
  }

  if (isActiveRun) {
    const activeSince = segStart ?? lastMs;
    total += Math.max(0, nowMs - activeSince);
  } else if (segStart !== null) {
    const updatedMs = updatedAt ? Date.parse(updatedAt) : Number.NaN;
    const endMs =
      Number.isFinite(updatedMs) && updatedMs >= lastMs && updatedMs - lastMs < 60_000
        ? updatedMs
        : lastMs;
    total += Math.max(0, endMs - segStart);
  }

  return total;
}

export function computeRunElapsedMs(article: Article | undefined, running: boolean, nowMs: number): number | null {
  if (!article) return null;
  const scoped = article.activityId
    ? article.trace.filter((event) => event.activityId === article.activityId && event.at)
    : article.trace.filter((event) => event.at);
  const timed = scoped
    .map((event) => ({ event, ms: Date.parse(event.at) }))
    .filter((item) => Number.isFinite(item.ms))
    .sort((a, b) => a.ms - b.ms);

  if (!timed.length) {
    if (!running) return null;
    const fallback = Date.parse(article.activeActivity?.at || article.updatedAt || article.createdAt);
    return Number.isFinite(fallback) ? Math.max(0, nowMs - fallback) : 0;
  }

  return sumEventSpan(timed, running, nowMs, article.updatedAt);
}

export function computeTotalElapsedMs(article: Article | undefined, running: boolean, nowMs: number): number | null {
  if (!article) return null;
  const groups = new Map<string, { event: Article["trace"][number]; ms: number }[]>();
  for (const event of article.trace) {
    if (!event.at) continue;
    const ms = Date.parse(event.at);
    if (!Number.isFinite(ms)) continue;
    const key = event.activityId || "__default__";
    const bucket = groups.get(key);
    if (bucket) bucket.push({ event, ms });
    else groups.set(key, [{ event, ms }]);
  }

  if (!groups.size) {
    if (!running) return null;
    const fallback = Date.parse(article.activeActivity?.at || article.updatedAt || article.createdAt);
    return Number.isFinite(fallback) ? Math.max(0, nowMs - fallback) : 0;
  }

  const keys = Array.from(groups.keys());
  const latestKey = article.activityId && groups.has(article.activityId)
    ? article.activityId
    : keys[keys.length - 1];
  let total = 0;

  for (const [key, items] of groups.entries()) {
    items.sort((a, b) => a.ms - b.ms);
    const isCurrent = key === latestKey;
    total += sumEventSpan(items, running && isCurrent, nowMs, isCurrent ? article.updatedAt : undefined);
  }

  if (running && article.activityId && !groups.has(article.activityId)) {
    const fallback = Date.parse(article.activeActivity?.at || article.updatedAt);
    if (Number.isFinite(fallback)) total += Math.max(0, nowMs - fallback);
  }

  return total;
}

export function formatElapsed(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (value: number) => String(value).padStart(2, "0");
  if (hours > 0) return `${hours}:${pad(minutes)}:${pad(seconds)}`;
  return `${pad(minutes)}:${pad(seconds)}`;
}

export default function ArticleWorkflow({
  article,
  onOutline,
  followControl,
}: {
  article?: Article;
  onOutline?: () => void;
  followControl?: React.ReactNode;
}) {
  const activity = article?.activeActivity;
  const running = !!article && isRunning(article.status);
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    setNowMs(Date.now());
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [running, article?.id, article?.activityId]);
  const timing = computeAgentTiming(article, running, nowMs);
  const elapsedMs = timing ? timing.total : computeRunElapsedMs(article, running, nowMs);
  const agentTime = (agent: string) => timing && agent in timing.agents && (
    <span className={`agent-step-time${timing.working.has(agent) ? " is-running" : ""}`}>
      {formatElapsed(timing.agents[agent])}
    </span>
  );
  const isAI = article?.engine !== "demo";
  const active = activeArticleAgents(article, running);
  const events = article?.trace.filter((event) => !article.activityId || event.activityId === article.activityId) ?? [];
  const rounds = editorialRounds(events);
  const tooltipId = useId();
  const [hovered, setHovered] = useState<{ agent: ArticleAgent; left: number; top: number } | null>(null);
  const closeTimer = useRef<number | undefined>(undefined);
  const bubbleRef = useRef<HTMLDivElement>(null);
  const clearClose = () => window.clearTimeout(closeTimer.current);
  const closeBubble = () => { clearClose(); closeTimer.current = window.setTimeout(() => setHovered(null), 120); };
  const showBubble = (agent: ArticleAgent, element: HTMLElement) => {
    clearClose();
    const box = element.getBoundingClientRect();
    const width = Math.min(272, window.innerWidth - 24);
    const left = box.right + width + 16 < window.innerWidth ? box.right + 10 : Math.max(12, box.left - width - 10);
    setHovered({ agent, left, top: Math.max(12, Math.min(box.top, window.innerHeight - 292)) });
  };
  useEffect(() => {
    const close = () => setHovered(null);
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") close(); };
    const scroll = (event: Event) => {
      if (!(event.target instanceof Node) || !bubbleRef.current?.contains(event.target)) close();
    };
    window.addEventListener("resize", close);
    document.addEventListener("keydown", escape);
    document.addEventListener("scroll", scroll, { capture: true, passive: true });
    return () => {
      window.clearTimeout(closeTimer.current);
      window.removeEventListener("resize", close);
      document.removeEventListener("keydown", escape);
      document.removeEventListener("scroll", scroll, true);
    };
  }, []);
  useEffect(() => { setHovered(null); }, [article?.id]);
  const turnsFor = (agent: ArticleAgent) => rounds.flatMap((round, index) =>
    index > 0 && (round.some((event) => event.node && agentByNode[event.node] === agent) ||
      (index === rounds.length - 1 && active.has(agent) && ["writer", "check", "editor"].includes(agent))) ? [index] : []);
  const hoveredEvent = hovered && [...events].reverse().find((event) => event.node && agentByNode[event.node] === hovered.agent && event.message);
  const hoveredActivity = hovered && activity && agentByNode[activity.node] === hovered.agent ? activity : null;
  const sectionId = hoveredActivity?.sectionIds?.[0];
  const activeHeading = sectionId
    ? (article?.pendingOutline ?? article?.outline)?.sections.find((section) => section.id === sectionId)?.heading
    : undefined;

  const supervisorState = (() => {
    const liveSup = activity?.supervisorState;
    const savedSup = article?.supervisor?.state;
    const supActive = running && (active.has("supervisor") || activity?.node === "supervisor" || liveSup === "analyzing" || liveSup === "coordinating");
    if (supActive) {
      return {
        mode: "active" as const,
        label: liveSup === "analyzing" ? "Đang phân tích" : "Đang điều phối",
      };
    }
    if (running && article?.queuePosition && article.queuePosition > 0) {
      return { mode: "watching" as const, label: `Đang chờ lượt (#${article.queuePosition})` };
    }
    if (running) {
      return { mode: "watching" as const, label: "Đang theo dõi" };
    }
    if (savedSup === "ready") {
      return { mode: "ready" as const, label: "Đã rà soát đạt" };
    }
    if (savedSup === "stale") {
      return { mode: "escalated" as const, label: "Cần kiểm tra lại" };
    }
    if (savedSup === "escalated") {
      return { mode: "escalated" as const, label: "Cần quyết định" };
    }
    return { mode: "idle" as const, label: articleAgents.supervisor.role };
  })();
  const supervisorLastEvent = [...events].reverse().find((event) => event.node === "supervisor" && event.message);
  const supervisorBubbleText =
    (activity?.node === "supervisor" ? activity.message : "") ||
    article?.supervisor?.lastSummary ||
    supervisorLastEvent?.message ||
    articleAgents.supervisor.role;

  return (
    <section
      className="workflow-card agent-workflow"
      aria-label="Tiến độ tạo bài"
    >
      <div className="agent-workflow-head">
        <h2>Tiến độ tạo bài</h2>
        {elapsedMs !== null && (
          <span
            className={`agent-workflow-timer${running ? " is-running" : ""}`}
            title={
              running
                ? "Thời gian các bé làm việc trong lượt hiện tại, không tính lúc chờ"
                : "Thời gian các bé làm việc trong lượt gần nhất, không tính lúc chờ"
            }
            aria-label={`${running ? "Thời gian lượt hiện tại" : "Thời gian lượt gần nhất"} ${formatElapsed(elapsedMs)}`}
          >
            <Clock size={12} aria-hidden="true" />
            <span>{formatElapsed(elapsedMs)}</span>
          </span>
        )}
      </div>
      <div className="agent-workflow-controls">{followControl}</div>
      {isAI && (
        <div
          className="agent-supervisor"
          data-agent="supervisor"
          data-state={supervisorState.mode}
          tabIndex={0}
          aria-label={`${articleAgents.supervisor.name}: ${supervisorState.label}`}
          onPointerEnter={(event) => {
            if (event.pointerType === "mouse" && !window.matchMedia("(max-width: 960px)").matches) {
              showBubble("supervisor", event.currentTarget);
            }
          }}
          onPointerLeave={closeBubble}
          onFocus={(event) => showBubble("supervisor", event.currentTarget)}
          onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) closeBubble(); }}
        >
          <span className="agent-step-icon has-mascot">
            <AgentMascot
              agent="supervisor"
              size={32}
              state={
                supervisorState.mode === "active" || supervisorState.mode === "watching"
                  ? "working"
                  : supervisorState.mode === "ready"
                    ? "done"
                    : undefined
              }
              descriptionId={hovered?.agent === "supervisor" ? tooltipId : undefined}
            />
          </span>
          <div className="agent-step-copy">
            <div className="agent-step-name">
              <strong>{articleAgents.supervisor.name}</strong>
              {agentTime("supervisor")}
            </div>
            <small>{articleAgents.supervisor.role}</small>
            {supervisorState.mode !== "idle" && (
              <span className="agent-supervisor-status" data-state={supervisorState.mode}>
                {supervisorState.label}
              </span>
            )}
          </div>
        </div>
      )}
      <ul className="agent-steps" aria-label="Các thành viên tòa soạn">
        {steps.map((step) => {
          const agent = articleAgents[step];
          const working = active.has(step);
          const turns = turnsFor(step);
          return (
            <li key={step} data-agent={step} data-state={working ? "active" : "idle"}
              onPointerEnter={(event) => {
                if (event.pointerType === "mouse" && !window.matchMedia("(max-width: 960px)").matches) {
                  showBubble(step, event.currentTarget);
                }
              }}
              onPointerLeave={closeBubble}
              onFocus={(event) => showBubble(step, event.currentTarget)}
              onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) closeBubble(); }}
              tabIndex={isAI ? undefined : 0}>
              <span className={`agent-step-icon${isAI ? " has-mascot" : ""}`}>
                {isAI ? <AgentMascot agent={step} size={32} state={working ? "working" : "waiting"}
                  descriptionId={hovered?.agent === step ? tooltipId : undefined} /> : <agent.icon size={16} aria-hidden="true" />}
              </span>
              <div className="agent-step-copy">
                <div className="agent-step-name">
                  {step === "outline" && onOutline ? (
                    <button type="button" className="agent-outline-link" onClick={onOutline}>{agent.name}</button>
                  ) : <strong>{isAI ? agent.name : agent.role}</strong>}
                  {working && <span className="sr-only">Đang làm việc</span>}
                  {agentTime(step)}
                </div>
                {isAI && <small>{agent.role}</small>}
                {!!turns.length && <div className="agent-step-turns" aria-label="Các lượt chỉnh sửa">
                  <span>Lượt sửa</span>{turns.map((turn) => <span key={turn} title={agentTask(step, turn)}>{turn}</span>)}
                </div>}
              </div>
            </li>
          );
        })}
      </ul>
      {hovered && createPortal(
        <div ref={bubbleRef} id={tooltipId} role="tooltip" className="agent-workflow-bubble" data-agent={hovered.agent}
          style={{ left: hovered.left, top: hovered.top }} onPointerEnter={clearClose} onPointerLeave={closeBubble}>
          <strong>{articleAgents[hovered.agent].name}</strong>
          <p>{hovered.agent === "supervisor" ? supervisorBubbleText : hoveredActivity?.message || hoveredEvent?.message || articleAgents[hovered.agent].role}</p>
          {hoveredActivity?.page && <small>{hoveredActivity.page.title || hoveredActivity.page.url}</small>}
          {activeHeading && <small>{activeHeading}</small>}
          {hoveredActivity?.subject && <q>{hoveredActivity.subject}</q>}
          {!!turnsFor(hovered.agent).length && <div className="agent-workflow-turn-history">
            {turnsFor(hovered.agent).map((turn) => <small key={turn}>{agentTask(hovered.agent, turn)}{hovered.agent !== "writer" && `, lượt ${turn}`}</small>)}
          </div>}
        </div>, document.body)}
      {article?.lastError && (
        <p className="workflow-error" role="alert">
          <CircleAlert size={15} aria-hidden="true" />
          <span>
            {article.lastError}
            {article.lastFailure?.code && (
              <>
                <br />
                <small className="muted">Mã lỗi: <code>{article.lastFailure.code}</code></small>
              </>
            )}
          </span>
        </p>
      )}
    </section>
  );
}

export function ArticleDraftPlaceholder({
  running = false,
  canRun = true,
  savedOutline = false,
  activity,
}: {
  running?: boolean;
  canRun?: boolean;
  savedOutline?: boolean;
  activity?: Article["activeActivity"];
}) {
  const current = activity && agentByNode[activity.node];
  return (
    <div className="draft-placeholder compact-draft-placeholder" data-agent={current || undefined} role={running ? "status" : undefined}>
      <span className="draft-placeholder-icon">
        {running ? <Loader2 size={20} className="spin" aria-hidden="true" /> : <FileText size={20} aria-hidden="true" />}
      </span>
      <h2>
        {running
          ? "Đang chuẩn bị bản thảo"
          : savedOutline
            ? "Bản thảo chưa hoàn tất"
            : "Chưa có bản thảo"}
      </h2>
      <p>
        {running
          ? current && activity
            ? `${articleAgents[current].name}: ${activity.message}`
            : "Các bé đang chuẩn bị nội dung."
          : savedOutline
            ? "Dàn ý và nguồn đã được lưu."
            : canRun
              ? "Bản thảo sẽ xuất hiện tại đây khi bạn bắt đầu tạo bài."
              : "Nội dung sẽ xuất hiện tại đây khi bài được tạo."}
      </p>
    </div>
  );
}
