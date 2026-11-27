import { Check, CircleAlert, FileText, Loader2 } from "lucide-react";
import type { Article } from "../../types";
import {
  agentByNode,
  agentTask,
  articleAgents,
  editorialRounds,
  type ArticleAgent,
} from "./articleAgents";

const steps: ArticleAgent[] = [
  "research",
  "outline",
  "writer",
  "check",
  "editor",
];

export default function ArticleWorkflow({
  article,
  children,
  onOutline,
  followControl,
}: {
  article?: Article;
  children?: React.ReactNode;
  onOutline?: () => void;
  followControl?: React.ReactNode;
}) {
  const activity = article?.activeActivity;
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
    : steps.filter((step) => step !== "outline" && step !== "editor");
  const rounds = editorialRounds(
    article?.trace.filter((event) => event.activityId === article.activityId) ?? [],
  );
  const latestRound = rounds.length - 1;
  const currentSteps = latestRound ? steps.slice(2) : visibleSteps;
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
          ? 2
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
      <h2>Tiến độ tạo bài</h2>
      {followControl}
      <ol className="agent-steps">
        {rounds.flatMap((_, round) => (round ? steps.slice(2) : visibleSteps).map((step, index) => {
          const agent = articleAgents[step];
          const active = round === latestRound && step === current;
          const done = round < latestRound || index < doneCount;
          return (
            <li
              key={`${round}-${step}`}
              data-agent={isAI ? step : undefined}
              data-state={active ? "active" : done ? "done" : "waiting"}
              aria-current={active ? "step" : undefined}
            >
              <span className="agent-step-icon">
                {done ? <Check size={14} /> : <agent.icon size={14} />}
              </span>
              <div>
                {step === "outline" && onOutline ? (
                  <button type="button" className="agent-outline-link" onClick={onOutline}>
                    {agent.name}
                  </button>
                ) : <strong>{isAI ? agent.name : agent.role}</strong>}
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
      {children}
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
