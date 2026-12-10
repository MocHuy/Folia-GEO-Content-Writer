import { useEffect, useState } from "react";
import { Check, CircleAlert, Clock, FileText, Loader2 } from "lucide-react";
import type { Article } from "../../types";
import { isRunning } from "../../components";
import { AgentMascot } from "./AgentMascot";
import {
  agentByNode,
  agentTask,
  articleAgents,
  editorialRounds,
  type ArticleAgent,
} from "./articleAgents";

const steps: ArticleAgent[] = [
  "research",
  "curator",
  "outline",
  "writer",
  "check",
  "editor",
];

function computeElapsedMs(article: Article | undefined, running: boolean, nowMs: number): number | null {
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

  let total = 0;
  let segStart: number | null = timed[0].ms;
  let lastMs = timed[0].ms;

  for (let i = 1; i < timed.length; i += 1) {
    const { event, ms } = timed[i];
    if (segStart === null) {
      segStart = ms;
    } else if (event.node === "error") {
      total += Math.max(0, ms - segStart);
      segStart = null;
    }
    lastMs = ms;
  }

  if (running) {
    const activeSince = segStart ?? lastMs;
    total += Math.max(0, nowMs - activeSince);
  } else if (segStart !== null) {
    const updatedMs = Date.parse(article.updatedAt);
    const endMs =
      Number.isFinite(updatedMs) && updatedMs >= lastMs && updatedMs - lastMs < 60_000
        ? updatedMs
        : lastMs;
    total += Math.max(0, endMs - segStart);
  }

  return total;
}

function formatElapsed(ms: number): string {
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
  const elapsedMs = computeElapsedMs(article, running, nowMs);
  const progress = article?.progress ?? 0;
  const current = activity
    ? agentByNode[activity.node]
    : article?.status === "researching"
      ? "research"
      : article?.status === "writing"
        ? "writer"
        : article?.status === "checking"
          ? progress >= 90 && article.outline
            ? "editor"
            : "check"
          : undefined;
  const failed = article?.status === "failed" || !!article?.lastError;
  const isAI = article?.engine !== "demo";
  const visibleSteps = isAI
    ? steps
    : steps.filter((step) => step !== "curator" && step !== "outline" && step !== "editor");
  const rounds = editorialRounds(
    article?.trace.filter((event) => event.activityId === article.activityId) ?? [],
  );
  const latestRound = rounds.length - 1;
  const currentSteps = latestRound ? steps.slice(3) : visibleSteps;
  const completed =
    !failed &&
    (article?.status === "review" ||
      article?.status === "published" ||
      article?.status === "rejected") &&
    !!article.content.length;
  const currentIndex = current ? currentSteps.indexOf(current) : -1;
  const doneCount = completed
    ? currentSteps.length
    : currentIndex >= 0
      ? currentIndex
      : progress >= 65
        ? currentSteps.indexOf("check")
        : !latestRound && progress >= 30 && article?.outline
          ? 3
          : 0;
  const page = activity?.page;
  const outline = article?.pendingOutline ?? article?.outline;
  const sectionId = activity?.sectionIds?.[0];
  const activeHeading = sectionId
    ? outline?.sections.find((section) => section.id === sectionId)?.heading
    : undefined;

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
            title={running ? "Thời gian đang xử lý" : "Tổng thời gian xử lý"}
            aria-label={`Thời gian xử lý ${formatElapsed(elapsedMs)}`}
          >
            <Clock size={12} aria-hidden="true" />
            <span>{formatElapsed(elapsedMs)}</span>
          </span>
        )}
      </div>
      {followControl}
      <ol className="agent-steps">
        {rounds.flatMap((_, round) => (round ? steps.slice(3) : visibleSteps).map((step, index) => {
          const agent = articleAgents[step];
          const active = running && round === latestRound && step === current;
          const done = round < latestRound || index < doneCount;
          const state = active ? "working" : done ? "done" : "waiting";
          return (
            <li
              key={`${round}-${step}`}
              data-agent={isAI ? step : undefined}
              data-state={active ? "active" : done ? "done" : "waiting"}
              aria-current={active ? "step" : undefined}
            >
              <span className={`agent-step-icon${isAI ? " has-mascot" : ""}`}>
                {isAI ? (
                  <>
                    <AgentMascot agent={step} size={32} state={state} />
                    {done && (
                      <span className="agent-step-done-badge" aria-hidden="true">
                        <Check size={8} strokeWidth={3} />
                      </span>
                    )}
                  </>
                ) : done ? (
                  <Check size={14} />
                ) : (
                  <agent.icon size={14} />
                )}
              </span>
              <div>
                <div className="agent-step-name">
                  {step === "outline" && onOutline ? (
                    <button type="button" className="agent-outline-link" onClick={onOutline}>
                      {agent.name}
                    </button>
                  ) : <strong>{isAI ? agent.name : agent.role}</strong>}
                  {isAI && <span className="agent-step-state">{active ? "Đang làm" : done ? "Xong lượt" : "Chờ"}</span>}
                </div>
                {isAI && <small>{agentTask(step, round)}</small>}
              </div>
              {active && (
                <Loader2 className="spin" size={13} aria-label="Đang làm" />
              )}
              {active && isAI && activity && (
                <div className="agent-workflow-now" role="status">
                  <p>{activity.message}</p>
                  {page && <small>{page.title || page.url}</small>}
                  {activeHeading && <small>{activeHeading}</small>}
                </div>
              )}
            </li>
          );
        }))}
      </ol>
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
            ? `${articleAgents[current].name} · ${activity.message}`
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
