import {
  ArrowUpRight,
  BookOpen,
  CircleAlert,
  ExternalLink,
  Loader2,
  History,
  PenLine,
  RotateCcw,
  Send,
} from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  agentByNode,
  articleAgents,
  type ArticleAgent,
} from "./articleAgents";
import { dateLabel, isRunning, Modal, timeLabel } from "../../components";
import type { ActivityPage, Article, Trace } from "../../types";
import { AgentMascot } from "./AgentMascot";
import ResearchDisclosure from "./ResearchDisclosure";
import CheckDisclosure from "./CheckDisclosure";

function eventSummary(event: Trace) {
  const message = event.message ?? "";
  if (event.node === "kb-search")
    return message.match(/(\d+) nguồn/)?.[1]
      ? `Đã chọn ${message.match(/(\d+) nguồn/)![1]} nguồn để làm căn cứ.`
      : "Đã tra cứu kho nguồn.";
  if (event.node === "editor" && /\/100/.test(message)) {
    return message
      .replace("Editor toàn bài: ", "Đánh giá toàn bài: ")
      .replace(", pass.", ", đạt.")
      .replace(", revise.", ", cần sửa.")
      .replace(", fail.", ", chưa đạt.");
  }
  if (event.node === "writer" && message.startsWith("Đã tạo bản thảo"))
    return "Đã hoàn tất bản thảo và gắn nguồn tham khảo.";
  if (event.node === "validation" || event.node === "similarity") return "";
  if (event.node === "outline" && event.kind === "completed") return "";
  if (event.node === "web-search" && (message.startsWith("Tìm trang công khai") || message.startsWith("Tải được"))) return "";
  if (/Gọi model|Nạp brand-voice/.test(message)) return "";
  if (event.node === "writer" && event.kind === "warning" && message.includes("giới hạn token"))
    return "Cần thêm một lượt để hoàn thành phần đang viết.";
  if (message.includes("sửa schema")) return "";
  if (event.node === "supervisor" && (/^\{[\s\S]*\}$/.test(message.trim()) || /Traceback|Exception:/i.test(message))) {
    return "Bé Lứt đang rà soát lại bước xử lý.";
  }
  return message;
}

function pageAddress(url: string) {
  try {
    const address = new URL(url);
    return address.protocol === "https:" || address.protocol === "http:"
      ? address
      : null;
  } catch {
    return null;
  }
}

function researchCaption(event: Trace): string {
  if (!event.researchEvent) return "";
  const stage = event.researchEvent.researchStage;
  const base = stage === "allowlist" ? "Cắt lọc từ Nguồn tin cậy" : stage === "discovery" ? "Tìm kiếm và kiểm duyệt nguồn" : "";
  if (!event.supplementalRound) return base;
  return base ? `${base} (bổ sung lượt ${event.supplementalRound})` : `Tìm nguồn bổ sung, lượt ${event.supplementalRound}`;
}
function supplementalRounds(events: Trace[]): Trace[] {
  const rounds = new Map<string, { number: number; active: boolean }>();
  return events.map(event => {
    const run = event.activityId ?? "";
    const round = rounds.get(run) ?? { number: 0, active: false };
    if (event.kind === "handoff" && event.recipient === "research" &&
        (event.node === "writer" || event.node === "fact-check" || event.node === "supervisor")) {
      round.number = event.supplementalRound ?? round.number + 1;
      round.active = true;
    }
    const result = event.supplementalRound || !round.active ? event : { ...event, supplementalRound: round.number };
    if (event.node === "source-curation" && event.kind === "handoff" &&
        (event.recipient === "writer" || event.recipient === "check")) round.active = false;
    rounds.set(run, round);
    return result;
  });
}

function PageRow({ page }: { page: ActivityPage }) {
  const address = pageAddress(page.url);
  if (!address) return null;
  return (
    <a
      className="activity-source"
      href={address.href}
      target="_blank"
      rel="noreferrer"
    >
      <BookOpen size={14} />
      <span>
        <strong>{page.title || address.hostname}</strong>
        <small>
          {page.status === "opening"
            ? "Đang đọc"
            : page.status === "read"
              ? "Đã đọc"
              : page.status === "excluded" ? "Không chọn"
              : "Chưa đọc được"}, {address.hostname}
        </small>
        {page.reason && <small>{page.reason}</small>}
      </span>
      <ExternalLink size={13} />
    </a>
  );
}

export default function ArticleActivity({
  article,
  onLocate,
  onRevise,
  onOutline,
  onSend,
  draftMessage,
  onUpdated,
  onSources,
  mode = "chat",
}: {
  article: Article;
  onLocate: (location: string) => void;
  onRevise?: () => void;
  onOutline?: () => void;
  onSend?: (note: string, recipient: ArticleAgent) => Promise<void>;
  draftMessage?: { id: number; recipient: ArticleAgent; note: string } | null;
  onUpdated?: () => Promise<void>;
  onSources?: () => void;
  mode?: "chat" | "notes";
}) {
  const [showHistory, setShowHistory] = useState(false);
  const [note, setNote] = useState("");
  const [recipient, setRecipient] = useState<ArticleAgent>("writer");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState("");
  const [draftFlash, setDraftFlash] = useState(false);
  const chat = useRef<HTMLDivElement>(null);
  const chatList = useRef<HTMLOListElement>(null);
  const composerInputRef = useRef<HTMLTextAreaElement>(null);
  const historyButton = useRef<HTMLButtonElement>(null);
  const [readingHistory, setReadingHistory] = useState(false);
  const followsLatest = useRef(true);

  function setFollowLatest(value: boolean) {
    followsLatest.current = value;
    setReadingHistory(!value);
  }

  function jumpToLatest() {
    setFollowLatest(true);
    const scroller = chat.current;
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }

  useEffect(() => {
    if (!draftMessage) return;
    setRecipient(draftMessage.recipient);
    setNote(draftMessage.note);
    setSendError("");
    setDraftFlash(true);
    const frame = requestAnimationFrame(() => {
      const input = composerInputRef.current;
      if (input) {
        input.focus();
        input.setSelectionRange(input.value.length, input.value.length);
        input.scrollIntoView({ block: "nearest" });
      }
    });
    const timer = setTimeout(() => setDraftFlash(false), 1200);
    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(timer);
    };
  }, [draftMessage]);
  const latest = article.activityId ?? "";
  const running = isRunning(article.status);
  const current = running ? article.activeActivity : null;
  const persistedIds = new Set(article.trace.map(event => event.id));
  const events = supplementalRounds([...article.trace, ...(current?.researchEvents || []).filter(event => !persistedIds.has(event.id))]);
  const latestEvents = events.filter((event) => (event.activityId || "") === latest);
  const hasActiveFailure =
    !running &&
    (!!article.lastError ||
      article.status === "failed" ||
      article.status === "paused_by_budget" ||
      article.status === "failed_budget");
  const failure = hasActiveFailure
    ? latestEvents
        .slice()
        .reverse()
        .find((event) => event.node === "error" || event.node === "stale-result")
    : undefined;
  const finished = latestEvents
    .slice()
    .reverse()
    .find((event) => event.node === "editorial-result");
  const activeRole =
    running
      ? (current && agentByNode[current.node]) ||
        (article.status === "researching"
          ? "research"
          : article.status === "writing"
            ? "writer"
            : article.stageIndex === 2 ? "editor" : "check")
      : undefined;
  const focusIndex = current?.location?.match(/^content\.(\d+)\./)?.[1];
  const focusHeading = focusIndex === undefined
    ? current?.location === "title" ? "Tiêu đề bài" : current?.location === "excerpt" ? "Mở bài" : undefined
    : article.content[Number(focusIndex)]?.heading;
  const checkedClaims = article.verification?.mode === "ai"
    ? article.claims.filter((claim) => claim.checked)
    : [];
  const claimIssues = checkedClaims.filter((claim) => claim.verdict !== "supported" && !claim.supervisorAccepted);
  const notes = article.engine === "ai" ? [...claimIssues]
    .sort((a, b) => Number(b.verdict === "contradicted") - Number(a.verdict === "contradicted"))
    .map((claim) => ({
      id: claim.id,
      path: claim.location?.path?.split(".sentence.")[0],
      quote: claim.text,
      verdict: claim.verdict === "contradicted" ? "contradicted" : "unresolved",
      label: claim.verdict === "contradicted" ? "Mâu thuẫn với nguồn" : "Chưa đủ bằng chứng",
      reason: claim.explanation,
      action: claim.suggestedCorrection ?? (claim.action === "remove" ? "Đề nghị Bé Gạo bỏ câu này nếu chưa có nguồn." :
        claim.action === "rewrite" ? "Đề nghị Bé Gạo sửa theo nguồn." : undefined),
    })) : [];
  const researchByRun = new Map<string, Trace[]>();
  const researchKey = (event: Trace) => `${event.activityId ?? ""}:${event.researchEvent?.researchStage ?? "legacy"}:${event.supplementalRound ?? 0}`;
  for (const event of events) {
    if (!event.researchEvent) continue;
    const key = researchKey(event);
    researchByRun.set(key, [...(researchByRun.get(key) || []), event]);
  }
  const pagesByRun = new Map<string, { firstId: string; pages: Map<string, ActivityPage> }>();
  for (const event of events) {
    if (!event.page) continue;
    const run = event.activityId ?? "";
    const group = pagesByRun.get(run) ?? { firstId: event.id, pages: new Map() };
    group.pages.set(event.page.url, event.page);
    pagesByRun.set(run, group);
  }
  const rawMessages = events.flatMap((event) => {
    const agent = agentByNode[event.node ?? ""];
    if ((!agent && event.node !== "editorial-chat" && event.node !== "calendar-recovery") || event.kind === "started" ||
        (event.kind === "completed" && event.node !== "outline")) return [];
    if (!event.researchEvent && !event.supplementalRound && agent === 'research' && event.kind !== 'chat-reply' &&
        events.some(item => item.activityId === event.activityId && item.researchEvent)) return [];
    const body = eventSummary(event);
    const research = researchByRun.get(researchKey(event)) || [];
    if (event.researchEvent) return research[0]?.id === event.id
      ? [{ event, agent: event.researchEvent.researchStage === 'discovery' ? 'research' as const : 'curator' as const, body: "", pages: [] as ActivityPage[], research }]
      : [];
    if (event.researchQueries && !event.supplementalRound && events.some(item => item.activityId === event.activityId && item.researchEvent)) return [];
    const sourceGroup = event.page ? pagesByRun.get(event.activityId ?? "") : undefined;
    const pages = sourceGroup?.firstId === event.id ? [...sourceGroup.pages.values()] : [];
    return body && !event.page || pages.length ? [{ event, agent, body, pages, research: [] as Trace[] }] : [];
  });
  type ChatMessage = (typeof rawMessages)[number] & { checkEntries?: Trace[] };
  const messages: ChatMessage[] = [];
  let checkGroup: ChatMessage | undefined;
  for (const message of rawMessages) {
    const { event, agent } = message;
    const isWork = agent === "check" && !event.recipient && event.kind !== "chat-reply";
    if (isWork) {
      if (!checkGroup || checkGroup.event.activityId !== event.activityId) {
        checkGroup = { ...message, checkEntries: [] };
        messages.push(checkGroup);
      }
      checkGroup.checkEntries!.push(event);
      continue;
    }
    if (agent === "check" && event.recipient && /Đã đối chiếu \d+ khẳng định, còn/.test(message.body)) {
      if (!checkGroup) {
        checkGroup = { ...message, event: { ...event, id: `${event.id}-summary`, recipient: undefined }, checkEntries: [] };
        messages.push(checkGroup);
      }
      checkGroup.checkEntries!.push(event);
      messages.push({ ...message, body: message.body.replace(/^Đã đối chiếu \d+ khẳng định, còn \d+ câu cần xử lý\.\s*/, "") });
    } else messages.push(message);
    checkGroup = undefined;
  }
  if (activeRole === "check" && (!checkGroup || checkGroup.event.activityId !== latest)) {
    checkGroup = { event: { id: `${latest}-check-live-${messages.length}`, activityId: latest,
      node: "fact-check", kind: "focus", at: current?.at || "" }, agent: "check", body: "", pages: [], research: [], checkEntries: [] };
    messages.push(checkGroup);
  }
  const latestCheck = [...messages].reverse().find(message => message.checkEntries && (message.event.activityId || "") === latest);
  const runStarts = new Map(events.filter((event) => event.node === "start")
    .map((event) => [event.activityId ?? "", event]));
  const firstMessages = new Map<string, Trace>();
  const requests = new Map<string, Trace>();
  for (const { event } of messages) {
    const run = event.activityId ?? "";
    if (!firstMessages.has(run)) firstMessages.set(run, event);
    if (event.node === "editorial-chat" && event.kind !== "passage-note") requests.set(run, event);
  }
  function runTitle(run: string) {
    const request = requests.get(run)?.message;
    if (request) return request.length > 64 ? request.slice(0, 63).trimEnd() + "…" : request;
    const message = runStarts.get(run)?.message ?? "";
    if (/kiểm chứng|đối chiếu/.test(message)) return "Kiểm chứng bản thảo";
    if (/dàn ý/.test(message)) return "Viết theo dàn ý";
    if (/góp ý|nhận xét/.test(message)) return "Sửa bài theo góp ý";
    return run ? "Soạn và rà soát bản thảo" : "Trao đổi ban đầu";
  }
  const hasMessages = messages.length > 0 || !!activeRole;
  const headerRun = firstMessages.has(latest) || activeRole ? latest : [...firstMessages.keys()].at(-1);
  useLayoutEffect(() => {
    const scroller = chat.current;
    const list = chatList.current;
    if (!scroller || !list) return;
    function scrollToLatest() {
      if (followsLatest.current && scroller) scroller.scrollTop = scroller.scrollHeight;
    }
    scrollToLatest();
    const observer = new ResizeObserver(scrollToLatest);
    observer.observe(scroller);
    observer.observe(list);
    return () => observer.disconnect();
  }, [hasMessages, mode]);

  useLayoutEffect(() => {
    if (followsLatest.current && chat.current) chat.current.scrollTop = chat.current.scrollHeight;
  }, [messages.at(-1)?.event.id, current?.at, readingHistory]);

  return (
    <aside className={mode === "chat" ? "article-activity article-activity-chat" : "article-activity"} aria-label={mode === "chat" ? "Quá trình làm bài" : "Nhận xét"}>
      {mode === "chat" && <header className="article-activity-heading">
        <div className="activity-heading-label">
          <h2>{headerRun === undefined ? "Trao đổi" : runTitle(headerRun)}</h2>
          {article.engine !== "ai" && <small>Dữ liệu mẫu</small>}
        </div>
        <button ref={historyButton} type="button" className="icon-button activity-history-toggle" aria-haspopup="dialog"
          onClick={() => setShowHistory(true)}>
          <History size={14} aria-hidden="true" /> Lịch sử
        </button>
      </header>}
      {mode === "chat" && showHistory && (
        <Modal open onOpenChange={setShowHistory} title="Lịch sử bài viết" description="Xem lại các lượt trao đổi của bài viết."
          onCloseAutoFocus={(event) => { event.preventDefault(); historyButton.current?.focus({ preventScroll: true }); }}>
        <nav className="activity-history" aria-label="Lịch sử trao đổi">
          {[...firstMessages].reverse().map(([run, event]) => (
            <button key={run} type="button" onClick={() => {
              setFollowLatest(false);
              setShowHistory(false);
              requestAnimationFrame(() => {
                const list = chat.current;
                const marker = list?.querySelector<HTMLElement>(`[data-chat-run="${CSS.escape(run)}"]`);
                if (list && marker) list.scrollTop += marker.getBoundingClientRect().top - list.getBoundingClientRect().top;
              });
            }}>
              <strong>{runTitle(run)}</strong>
              <small>{dateLabel(event.at)}, {timeLabel(event.at)}</small>
            </button>
          ))}
          {!firstMessages.size && <p className="activity-request">Chưa có trao đổi.</p>}
        </nav>
        </Modal>
      )}
      {mode === "notes" && claimIssues.length > 0 && !running && onRevise && (
        <div className="activity-review-summary">
          <button type="button" className="button button-primary" onClick={onRevise}>
            <PenLine size={14} /> Giao Bé Gạo sửa
          </button>
        </div>
      )}
      {mode === "notes" && !notes.length && (
        <details className="activity-findings activity-findings-empty">
          <summary>Nhận xét biên tập (0)</summary>
          <p className="activity-request">Chưa có nhận xét trên bản thảo.</p>
        </details>
      )}
      {mode === "notes" && notes.length > 0 && (
        <section className="activity-findings" aria-label="Nhận xét trên bản thảo">
          <h3>Nhận xét biên tập ({notes.length})</h3>
          {notes.map((note) => {
            const index = note.path?.match(/^content\.(\d+)\./)?.[1];
            const location = index !== undefined
              ? article.content[Number(index)]?.heading
              : note.path === "title" ? "Tiêu đề bài" : note.path === "excerpt" ? "Mở bài" :
                note.path === "metaDescription" ? "Mô tả bài" : "Toàn bài";
            return (
              <details key={note.id} className="activity-finding">
                <summary>
                  <span className="activity-finding-summary">
                    <span className="activity-finding-meta" data-verdict={note.verdict}>{note.label}</span>
                    {note.reason && <span className="activity-finding-reason">{note.reason}</span>}
                    <span className="activity-finding-location">Mục: {location || "Toàn bài"}</span>
                  </span>
                </summary>
                <div className="activity-finding-detail">
                  {note.quote && <q>{note.quote}</q>}
                  {note.action && <p><strong>Gợi ý sửa</strong> {note.action}</p>}
                  {note.path && (
                    <button type="button" className="text-link" onClick={() => onLocate(note.path!)}>
                      Tới đoạn <ArrowUpRight size={13} />
                    </button>
                  )}
                </div>
              </details>
            );
          })}
        </section>
      )}
      {mode === "chat" && <>
      <div className="activity-chat-scroll" ref={chat} onScroll={(event) => {
        const list = event.currentTarget;
        if (list.clientHeight > 0) setFollowLatest(list.scrollHeight - list.scrollTop - list.clientHeight <= 8);
      }}>
      {!hasMessages && !running && (
        <p className="activity-request">{article.engine === "ai"
          ? "Chưa có trao đổi trong lượt làm bài."
          : "Bài dữ liệu mẫu chưa có trao đổi để hiển thị."}</p>
      )}
      {hasMessages && (
        <ol ref={chatList} className="activity-chat" aria-label="Trao đổi trong tòa soạn">
          {messages.map((message) => {
            const { event, agent, body, pages, research, checkEntries } = message;
            const speaker = agent ? articleAgents[agent] : undefined;
            const recovery = event.node === "calendar-recovery";
            const run = event.activityId ?? "";
            const discovery = event.researchEvent?.researchStage === "discovery";
            const caption = researchCaption(event);
            const beginsRun = firstMessages.get(run) === event;
            const focusIndex = event.location?.match(/^content\.(\d+)\./)?.[1];
            const eventFocusHeading = focusIndex === undefined
              ? event.location === "title" ? "Tiêu đề bài" : event.location === "excerpt" ? "Mở bài" : undefined
              : article.content[Number(focusIndex)]?.heading;
            return (
              <li key={event.id} className="activity-chat-message" data-agent={agent} data-recovery={recovery || undefined}
                data-discovery={discovery || undefined} data-research={event.researchEvent ? true : undefined}
                data-chat-run={beginsRun ? run : undefined}>
                {beginsRun && run !== headerRun && <h3 className="activity-chat-run-title">{runTitle(run)}</h3>}
                <span className={`activity-role-icon${!recovery && speaker && article.engine === "ai" ? " has-mascot" : ""}`}>
                  {recovery ? (
                    <RotateCcw size={15} />
                  ) : speaker && article.engine === "ai" ? (
                    <AgentMascot agent={agent!} size={28} />
                  ) : speaker ? (
                    <speaker.icon size={15} />
                  ) : (
                    <PenLine size={15} />
                  )}
                </span>
                <div>
                  <div className="activity-chat-byline">
                    {agent === "outline" && onOutline ? (
                      <button type="button" className="agent-outline-link" onClick={onOutline}>
                        {articleAgents.outline.name}
                      </button>
                    ) : <strong>{recovery ? "Hệ thống" : speaker ? article.engine === "ai" ? speaker.name : speaker.role : event.actor || "Biên tập viên"}</strong>}
                    <time dateTime={event.at}>{timeLabel(event.at)}</time>
                    {event.kind === "passage-note" && <span>Ghi chú</span>}
                  </div>
                  {caption && <p className="activity-chat-caption">{caption}</p>}
                  <div className="activity-chat-body">
                    {checkEntries ? <CheckDisclosure entries={checkEntries}
                      current={activeRole === "check" && message === checkGroup ? current || { node: "fact-check", at: "", message: "Đang kiểm tra bản thảo." } : null}
                      claims={message === latestCheck ? (current?.verificationSnapshot?.claims ||
                        (article.verification?.contentHash === article.contentHash ? article.claims : [])) : []}
                      onLocate={onLocate} /> : <>
                    {!!research.length && <ResearchDisclosure entries={research} articleId={article.id} busy={running} onUpdated={onUpdated} sources={article.evidenceSources || []} onSources={onSources}
                      running={running && (activeRole === "research" || activeRole === "curator") && run === latest &&
                        !(event.supplementalRound && events.some(item => item.activityId === event.activityId &&
                          item.supplementalRound === event.supplementalRound && item.node === "source-curation" &&
                          item.kind === "handoff" && (item.recipient === "writer" || item.recipient === "check"))) &&
                        researchKey([...events].reverse().find(item => item.researchEvent) ?? event) === researchKey(event)} />}
                    {event.recipient && <strong className="activity-mention">@{articleAgents[event.recipient].name}</strong>}
                    {event.selection && <q className="activity-chat-selection">{event.selection}</q>}
                    {body && !event.page && <p>{body}</p>}
                    {!!event.points?.length && !(agent === "check" && event.recipient) && (
                      <ul className="activity-chat-points">
                        {event.points.map((point, index) => <li key={index}>{point}</li>)}
                      </ul>
                    )}
                    {event.kind === "focus" && event.subject && (
                      <div className="activity-focus">
                        <strong>{eventFocusHeading || "Đoạn đang kiểm tra"}{(event.batchCount ?? 0) > 1 && `, nhóm ${event.batchCount} mục`}</strong>
                        <q>{event.subject}</q>
                        {event.criterion && <p>{event.criterion}</p>}
                      </div>
                    )}
                    {!!pages.length && (
                      <details className="activity-detail" open={run === latest}>
                        <summary>Đã xem {pages.length} trang nguồn</summary>
                        {pages.map((page) => <PageRow key={page.url} page={page} />)}
                      </details>
                    )}
                    </>}
                  </div>
                </div>
              </li>
            );
          })}
          {activeRole && activeRole !== "check" && !((activeRole === "research" || activeRole === "curator") && [...researchByRun.keys()].some(key => key.startsWith(`${latest}:`))) && (
            <li className="activity-chat-message" data-agent={activeRole}>
              <span className={`activity-role-icon${article.engine === "ai" ? " has-mascot is-working" : ""}`}>
                {article.engine === "ai" ? (
                  <AgentMascot agent={activeRole} size={28} working />
                ) : (
                  <Loader2 className="spin" size={15} />
                )}
              </span>
              <div>
                <div className="activity-chat-byline">
                  <strong>{articleAgents[activeRole].name}</strong>
                  <span>Đang làm</span>
                </div>
                <div className="activity-chat-body">
                  <p>{current?.message || articleAgents[activeRole].role}</p>
                  {current?.subject && (
                    <div className="activity-focus">
                      <strong>{focusHeading || "Đoạn đang kiểm tra"}{(current.batchCount ?? 0) > 1 && `, nhóm ${current.batchCount} mục`}</strong>
                      <q>{current.subject}</q>
                      <p>{current.criterion}</p>
                    </div>
                  )}
                  {current?.page && <PageRow page={current.page} />}
                </div>
              </div>
            </li>
          )}
        </ol>
      )}
      {onOutline && !messages.some(({ agent }) => agent === "outline") && (
        <button type="button" className="agent-outline-link activity-outline-shortcut" onClick={onOutline}>
          Bé Mè
        </button>
      )}
      {finished?.editorialNote && (
        <details className="activity-detail activity-editorial-note">
          <summary>Nhận xét đã gửi</summary>
          <blockquote>{finished.selection}</blockquote>
          <p>{finished.editorialNote}</p>
        </details>
      )}
      {failure && (
        <p className="workflow-error">
          <CircleAlert size={15} />
          {failure.message}
        </p>
      )}
      </div>
      {readingHistory && (
        <button type="button" className="activity-latest" onClick={jumpToLatest}>
          Về tin mới nhất ↓
        </button>
      )}
      {onSend && (
        <form className={`activity-composer${draftFlash ? " is-prefilled" : ""}`} onSubmit={async (event) => {
          event.preventDefault();
          if (running || sending || note.trim().length < 3) return;
          setSending(true);
          setSendError("");
          try {
            await onSend(note.trim(), recipient);
            jumpToLatest();
            setNote("");
          } catch (error) {
            setSendError((error as Error).message);
          } finally {
            setSending(false);
          }
        }}>
          <label className="activity-recipient">
            Gửi đến
            <select value={recipient} onChange={(event) => setRecipient(event.target.value as ArticleAgent)}>
              {Object.entries(articleAgents).map(([id, agent]) => (
                <option key={id} value={id}>{agent.name} ({agent.role})</option>
              ))}
            </select>
          </label>
          <div className="activity-composer-input">
            <textarea ref={composerInputRef} aria-label="Tin nhắn" rows={2} maxLength={1000} value={note}
              placeholder={running ? "Soạn tin nhắn trong khi các bé làm việc…" : recipient === "writer"
                ? "Ví dụ: Rút gọn mở bài còn hai câu." : `Nhắn ${articleAgents[recipient].name}…`}
              onChange={(event) => setNote(event.target.value)} />
            <button type="submit" className="button button-primary" aria-label="Gửi tin nhắn"
              disabled={running || sending || note.trim().length < 3}>
              <Send size={15} />
            </button>
          </div>
          {sendError && <p className="error-inline" role="alert">{sendError}</p>}
        </form>
      )}
      </>}
    </aside>
  );
}
