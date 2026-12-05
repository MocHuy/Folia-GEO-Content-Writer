import { useCallback, useEffect, useLayoutEffect, useRef, useState, type MutableRefObject } from "react";
import {
  ArrowRight,
  CircleAlert,
  ExternalLink,
  Loader2,
  Play,
} from "lucide-react";
import ArticleWorkflow, {
  ArticleDraftPlaceholder,
} from "./ArticleWorkflow";
import ArticleEditor from "./ArticleEditor";
import ArticleDocument from "./ArticleDocument";
import ArticleToc from "./ArticleToc";
import OutlineEditor from "./OutlineEditor";
import PassageComment, {
  type Passage,
} from "./PassageComment";
import { AgentDocumentMark } from "./AgentDocumentMark";
import { agentByNode, type ArticleAgent } from "./articleAgents";
import ArticleActivity from "./ArticleActivity";
import AIRefreshForm from "./AIRefreshForm";
import "./editorial-desk.css";
import PublicationPanel from "./PublicationPanel";
import "./writer.css";
import EvidenceInspector from "../../EvidenceInspector";
import SourceDetails from "../../SourceDetails";
import SourceManager from "../research/SourceManager";
import ArticleCategories from "../research/ArticleCategories";
import {
  Modal,
  StatusTag,
  dateLabel,
  isRunning,
} from "../../components";
import type { Article, OutlinePlan, RefreshProposal, Source } from "../../types";
import type { Role } from "../../auth";
import { post } from "../../api";

function refreshLocationLabel(path: string, article: Article) {
  if (path === 'title') return 'Tiêu đề';
  if (path === 'excerpt') return 'Mở bài';
  const [, sectionIndex, field, index, column] = path.split('.');
  const heading = article.content[Number(sectionIndex)]?.heading || 'Nội dung';
  if (field === 'heading') return `Đề mục ${Number(sectionIndex) + 1}`;
  const item = field === 'table' ? `Ô bảng ${Number(index) + 1}, ${Number(column) + 1}`
    : `${field === 'list' ? 'Ý' : 'Đoạn'} ${Number(index) + 1}`;
  return `${item} · ${heading}`;
}

function RefreshProposalPanel({
  proposal,
  article,
  onSubmitRewrite,
  canApprove,
  pending,
  onApprove,
  onReject,
}: {
  proposal: RefreshProposal;
  article: Article;
  onSubmitRewrite?: (edits: Record<string, string>, reason: string) => void;
  canApprove: boolean;
  pending: string;
  onApprove: () => void;
  onReject: () => void;
}) {
  const [edits, setEdits] = useState<Record<string, string>>(() =>
    Object.fromEntries(proposal.changes.map(change => [change.location, change.after])),
  );
  const [reason, setReason] = useState("");
  const fields: Record<string, string> = { title: article.title, excerpt: article.excerpt };
  article.content.forEach((section, i) => {
    const prefix = `content.${i}`;
    fields[`${prefix}.heading`] = section.heading;
    for (const kind of ["paragraphs", "list"] as const) {
      section[kind]?.forEach((value, j) => { fields[`${prefix}.${kind}.${j}`] = value; });
    }
    section.table?.forEach((row, j) => row.forEach((value, k) => { fields[`${prefix}.table.${j}.${k}`] = value; }));
  });
  return (
    <section className="article-refresh-panel" aria-label="Đề xuất làm mới bài cũ">
      <div className="article-refresh-heading">
        <strong>{proposal.decision === "keep" ? "Giữ nguyên bài" : proposal.decision === "patch" ? "Đề xuất sửa một phần" : "Đề xuất viết lại bài"}</strong>
        <span>{proposal.findings.length} phát hiện · {proposal.changes.length} thay đổi</span>
      </div>
      {proposal.origin === 'ai' && <p>Bản sửa do AI tạo · {proposal.model} · {proposal.scope === 'all' ? 'Toàn bài' : 'Phần được chọn'}</p>}
      <p role="status">Đề xuất đang chờ duyệt. Nội dung bài hiện tại được giữ đến khi đề xuất được chấp nhận.</p>
      <ul>
        {proposal.findings.map((finding) => (
          <li key={finding.id}>{finding.reason}</li>
        ))}
      </ul>
      {proposal.changes.map((change) => (
        <details key={change.id}>
          <summary>{refreshLocationLabel(change.location, article)}</summary>
          <p className="refresh-change-reason">{change.reason}</p>
          <div className="article-refresh-diff">
            <div><span>Hiện tại</span><del>{change.before}</del></div>
            <div><span>Đề xuất</span><ins>{change.after}</ins></div>
          </div>
          {!!change.evidence?.length && <details className="refresh-evidence"><summary>Nguồn đối chiếu ({change.evidence.length})</summary>
            {change.evidence.map((item, index) => <blockquote key={index}><strong>{item.title || 'Nguồn tham khảo'}</strong><p>{item.quote}</p></blockquote>)}
          </details>}
        </details>
      ))}
      {proposal.requiresWriter && (
        <p>Đang chờ người viết gửi bản sửa để duyệt.</p>
      )}
      {proposal.decision === "rewrite" && onSubmitRewrite && (
        <details>
          <summary>Soạn bản viết lại</summary>
          <form className="form-stack" onSubmit={event => { event.preventDefault(); onSubmitRewrite(edits, reason); }}>
            {Object.entries(fields).map(([path, value]) => (
              <label key={path}>{refreshLocationLabel(path, article)}
                <textarea value={edits[path] ?? value} onChange={e => setEdits({ ...edits, [path]: e.target.value })} />
              </label>
            ))}
            <label>Lý do sửa<textarea required minLength={3} maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>
            <button className="button button-secondary" disabled={!!pending || !Object.entries(edits).some(([p, v]) => v !== fields[p])}>Gửi bản sửa để duyệt</button>
          </form>
        </details>
      )}
      {canApprove && (
        <div className="article-toolbar-actions">
          {!proposal.requiresWriter && (
            <button className="button button-primary" disabled={!!pending} onClick={onApprove}>
              Duyệt áp dụng
            </button>
          )}
          <button className="button button-secondary" disabled={!!pending} onClick={onReject}>
            Từ chối
          </button>
        </div>
      )}
    </section>
  );
}

export interface ArticleSidebarState {
  tab: "document" | "publication";
  running: boolean;
  editing: boolean;
  canPublishTab: boolean;
  showEdit: boolean;
  editDisabled: boolean;
  showRecheck: boolean;
  recheckLabel: string;
  recheckDisabled: boolean;
  showRefresh: boolean;
  refreshDisabled: boolean;
}

export interface ArticleSidebarActions {
  selectDocument: () => void;
  selectPublish: () => void;
  toggleEdit: () => void;
  recheck: () => void;
  openRefresh: () => void;
}

export default function ArticleDetail({
  article,
  sources,
  refresh,
  notify,
  connected,
  aiConfigured,
  researchConfigured,
  librarySourceCount,
  onOpenSources,
  onOpenSettings,
  onDirtyChange,
  role,
  canPublish,
  newsroomId,
  onSidebarStateChange,
  sidebarActionsRef,
}: {
  article: Article;
  sources: Source[];
  refresh: () => Promise<void>;
  notify: (message: string) => void;
  connected: boolean;
  aiConfigured: boolean;
  researchConfigured: boolean;
  librarySourceCount: number;
  onOpenSources: () => void;
  onOpenSettings: () => void;
  onDirtyChange: (dirty: boolean) => void;
  role: Role;
  canPublish?: boolean;
  newsroomId?: string;
  onSidebarStateChange?: (state: ArticleSidebarState | null) => void;
  sidebarActionsRef?: MutableRefObject<ArticleSidebarActions | null>;
}) {
  const [tab, setTab] = useState<"document" | "publication">("document");
  const [pending, setPending] = useState("");
  const [refreshOpen, setRefreshOpen] = useState(false);
  const [requestQueued, setRequestQueued] = useState(false);
  const [followAgent, setFollowAgent] = useState(false);
  const [sourceOpen, setSourceOpen] = useState<Source | null>(null);
  const [error, setError] = useState("");
  const [editorOpen, setEditorOpen] = useState(false);
  const [outlineOpen, setOutlineOpen] = useState(false);
  const [editLocation, setEditLocation] = useState<{ value: string }>();
  const [editClaimId, setEditClaimId] = useState<string>();
  const editorDirty = useRef(false);
  const outlineDirty = useRef(false);
  const documentRef = useRef<HTMLDivElement>(null);
  const [researchMode, setResearchMode] = useState(
    article.researchMode ?? (researchConfigured ? "web" : "library"),
  );
  const [evidenceSource, setEvidenceSource] = useState<Source | null>(null);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [selectedClaimId, setSelectedClaimId] = useState<string | null>(null);
  const [locationMessage, setLocationMessage] = useState("");
  const live = article.engine === "ai";
  const running = isRunning(article.status);
  const busy = running || requestQueued;
  const activity = running && live ? article.activeActivity : null;
  const visibleOutline = article.pendingOutline ?? article.outline;
  const showDraftPreview =
    running &&
    live &&
    !!visibleOutline &&
    article.status === "writing" &&
    article.editorialRequest?.kind !== "comment";
  const pendingSections = new Set<string>();
  const partial = activity?.preview;
  const draft =
    showDraftPreview && visibleOutline
      ? {
          ...article,
          excerpt: partial?.excerpt ?? article.excerpt,
          sourceIds: partial?.sourceIds ?? article.sourceIds,
          content: [
            ...visibleOutline.sections.map((plan) => {
              const written =
                partial?.sections.find((section) => section.id === plan.id) ??
                article.content.find((section) => section.id === plan.id);
              if (written) return written;
              pendingSections.add(plan.id);
              return {
                id: plan.id,
                heading: plan.heading,
                level: plan.level === 3 ? (3 as const) : (2 as const),
                paragraphs: [],
              };
            }),
            ...article.content.filter((section) =>
              section.id?.startsWith("faq-"),
            ),
          ],
        }
      : article;
  const reviewItems =
    live &&
    article.editorReview?.method !== "fixture" &&
    article.editorReview?.contentHash === article.contentHash
      ? (article.editorReview?.items ?? []).filter((item) => !item.passed)
      : [];
  const activeTitleAgent =
    activity?.location === "title" ? agentByNode[activity.node] : undefined;
  const editing = editorOpen;
  const showRunSettings =
    !running && (!article.content.length || article.status === "failed");
  const showWorkflow = tab === "document" && (running || showRunSettings ||
    (live && !!visibleOutline));
  const showPublication = !running && article.content.length > 0;
  const activeTab =
    tab === "publication" && !showPublication ? "document" : tab;
  const showActivity =
    activeTab === "document";
  const deskRef = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const desk = deskRef.current;
    if (!showActivity || !desk) return;
    let frame = 0;
    function measure() {
      if (!desk) return;
      const stickyTop = Math.ceil(document.querySelector(".topbar")?.getBoundingClientRect().bottom ?? 0) + 12;
      desk.style.setProperty("--desk-panel-top", `${stickyTop}px`);
      const offset = Math.max(stickyTop, Math.ceil(desk.getBoundingClientRect().top));
      desk.style.setProperty("--desk-panel-offset", `${offset}px`);
    }
    function schedule() {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(measure);
    }
    measure();
    const observer = new ResizeObserver(schedule);
    if (desk.previousElementSibling) observer.observe(desk.previousElementSibling);
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, { passive: true });
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule);
    };
  }, [showActivity, showWorkflow]);
  const sourceReady =
    !live ||
    (researchMode === "web" ? researchConfigured : librarySourceCount > 0);
  const canEdit =
    (role === "writer" || role === "owner") &&
    live &&
    !busy &&
    article.status !== "published" &&
    !!article.content.length &&
    connected;
  const canManageKnowledge = (role === 'writer' || role === 'owner') && connected && !busy && article.status !== 'published';
  const canRevise =
    (role === "writer" || role === "owner") &&
    live &&
    aiConfigured &&
    !busy &&
    connected &&
    article.status !== "published" &&
    !!article.evidenceSources?.some(
      (source) =>
        source.origin === "web" &&
        !!source.originalUrl &&
        !source.duplicateOf &&
        source.chunks?.some((chunk) => !chunk.security?.suspicious),
    );
  const canRefresh = connected && !busy &&
    (role === "writer" || role === "owner") && article.status === "published";
  const canApproveRefresh = connected && !busy &&
    (role === "reviewer" || role === "owner") &&
    article.refreshProposal?.status === "pending";
  const canSavePassage = connected && !!newsroomId && !busy &&
    (role === "owner" || role === "writer" || role === "reviewer");
  const canResumeWriting =
    live &&
    article.status === "failed" &&
    article.stageIndex === 0 &&
    article.lastFailure?.stage === "writer" &&
    !!article.outline &&
    !!article.evidenceSources?.length &&
    !article.editorialRequest;
  const canRun =
    (role === "writer" || role === "owner") &&
    !busy &&
    article.status !== "published" &&
    (!live || aiConfigured) &&
    connected;
  const canResumeEditor = live && article.status === 'failed' && article.stageIndex === 2 &&
    article.lastFailure?.stage === 'editor' && !!article.writerContractVersion &&
    !!article.content.length && !!article.evidenceSources?.length;
  const unresolved = article.claims.filter(
    (claim) => !claim.checked || claim.verdict !== "supported",
  );
  const activeClaim =
    article.claims.find((claim) => claim.id === selectedClaimId) ||
    unresolved[0] ||
    article.claims[0];
  useEffect(() => {
    if (!followAgent || !activity || activeTab !== "document") return;
    const frame = requestAnimationFrame(() => {
      const target = documentRef.current?.querySelector(".agent-selection");
      target?.scrollIntoView({
        block: "center",
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      });
    });
    return () => cancelAnimationFrame(frame);
  }, [
    activeTab,
    activity?.location,
    activity?.node,
    activity?.sectionIds?.[0],
    followAgent,
  ]);

  const markEditorDirty = useCallback(
    (dirty: boolean) => {
      editorDirty.current = dirty;
      onDirtyChange(dirty);
    },
    [onDirtyChange],
  );
  const switchTab = useCallback(
    (next: "document" | "publication") => {
      if (next === tab) return true;
      if (
        editorDirty.current &&
        !window.confirm("Bỏ những thay đổi chưa lưu?")
      ) {
        return false;
      }
      markEditorDirty(false);
      setTab(next);
      setEditLocation(undefined);
      setEditClaimId(undefined);
      setEditorOpen(false);
      setEvidenceOpen(false);
      return true;
    },
    [markEditorDirty, tab],
  );

  function openPublicationReview() {
    if (!switchTab("document")) return;
    setSourcesOpen(false);
    setReviewOpen(true);
    setLocationMessage("");
    requestAnimationFrame(() => {
      const reviewTab = document.getElementById("article-review-tab");
      reviewTab?.scrollIntoView({ block: "nearest" });
      reviewTab?.focus({ preventScroll: true });
    });
  }

  async function requestRevision(
    body:
      | { kind: "outline"; outline: OutlinePlan }
      | ({ kind: "comment"; note: string; recipient: "writer" | "check" } & Passage)
      | { kind: "chat"; note: string; recipient: ArticleAgent }
      | { kind: "retry" | "feedback" },
  ) {
    if (editorDirty.current) {
      throw new Error(
        "Hãy lưu hoặc hủy phần đang sửa trước khi gửi yêu cầu mới.",
      );
    }
    setError("");
    try {
      await post(`/articles/${article.id}/revise`, {
        ...body,
        contentVersion: article.contentVersion,
        contentHash: article.contentHash,
      });
    } catch (cause) {
      if (body.kind !== "comment") setError((cause as Error).message);
      throw cause;
    }
    setEvidenceOpen(false);
    setRequestQueued(true);
    notify("Đã gửi yêu cầu chỉnh bài. Theo dõi trong Quá trình làm bài.");
    void refresh()
      .catch(() => {})
      .finally(() => setRequestQueued(false));
  }
  function showSource(source: Source | null) {
    setEvidenceSource(source);
    if (source) {
      setEvidenceOpen(true);
      setReviewOpen(true);
      requestAnimationFrame(() =>
        document
          .getElementById("article-evidence-panel")
          ?.scrollIntoView({ block: "start" }),
      );
    }
  }
  function selectClaim(id: string) {
    setSelectedClaimId(id);
    setEvidenceSource(null);
    setEvidenceOpen(true);
    setReviewOpen(true);
  }
  function locateClaim(id = activeClaim?.id) {
    if (!id) return;
    selectClaim(id);
    if (!editorOpen) setTab("document");
    requestAnimationFrame(() => {
      const target = document.querySelector<HTMLElement>("[data-active-claim]");
      setLocationMessage(
        target
          ? ""
          : "Không tìm thấy nguyên văn câu trong bản thảo hiện tại. Hãy đối chiếu nội dung câu và nguồn; vị trí có thể đã thay đổi.",
      );
      if (window.innerWidth > 1180) {
        target?.scrollIntoView({ block: "center" });
        target?.focus({ preventScroll: true });
      } else
        document
          .getElementById("article-evidence-panel")
          ?.scrollIntoView({ block: "start" });
    });
  }
  function editClaim(id = activeClaim?.id) {
    if (canEdit) {
      if (id) setSelectedClaimId(id);
      setEditClaimId(id);
      setEditLocation(undefined);
      setTab("document");
      setEditorOpen(true);
      setEvidenceOpen(true);
    }
  }
  function closeEditor() {
    if (editorDirty.current && !window.confirm("Bỏ những thay đổi chưa lưu?")) return;
    markEditorDirty(false);
    setEditorOpen(false);
    setEvidenceOpen(false);
    setTab("document");
  }
  function locateIssue(location: string) {
    if (editorOpen && location !== "article") {
      setEditClaimId(undefined);
      setEditLocation({ value: location });
      return;
    }
    if (editorOpen) {
      notify("Nhận xét này áp dụng cho toàn bài.");
      return;
    }
    setTab("document");
    setEvidenceOpen(false);
    requestAnimationFrame(() => {
      const target =
        location === "article" || location === "title"
          ? document.querySelector<HTMLElement>(".article-heading h1")
          : Array.from(
              document.querySelectorAll<HTMLElement>("[data-location]"),
            ).find((element) => element.dataset.location === location);
      if (target) {
        const details = target.closest("details");
        if (details) details.open = true;
        target.tabIndex = -1;
        target.scrollIntoView({ block: "center" });
        target.focus({ preventScroll: true });
      } else notify("Vị trí đã thay đổi. Hãy chạy kiểm tra lại bản hiện tại.");
    });
  }
  async function action(name: string, resumeWriting = false, payload: Record<string, unknown> = {}) {
    if (!connected || pending) return;
    if (editorDirty.current) {
      notify("Hãy lưu thay đổi trước khi kiểm tra bản hiện tại.");
      return;
    }
    setPending(name);
    setError("");
    try {
      const runOptions = resumeWriting ? { resumeWriting: true } : { researchMode, ...payload };
      const refreshOptions = name.startsWith("refresh")
        ? {
            proposalId: article.refreshProposal?.id,
            ...(name === "refresh" ? {
              contentVersion: article.contentVersion,
              contentHash: article.contentHash,
            } : {}),
            ...payload,
          }
        : {};
      await post(`/articles/${article.id}/${name}`, name === "run" && live ? runOptions : refreshOptions);
      if (name === "recheck") notify("Đang kiểm tra bản hiện tại.");
      if (name === 'editor') notify('Đang tiếp tục biên tập bản thảo và nguồn đã lưu.');
      if (name === "refresh") notify("Đã gửi đề xuất làm mới để duyệt. Nội dung bài hiện tại được giữ nguyên.");
      if (name === 'refresh') setRefreshOpen(false);
      if (name === "refresh-approve") notify(article.refreshProposal?.decision === "keep"
        ? "Đã duyệt giữ nguyên bài." : "Đã áp dụng đề xuất; bài đang chờ kiểm tra và duyệt lại.");
      if (name === "refresh-reject") notify("Đã từ chối đề xuất làm mới.");
      if (name === "editor" || name === "recheck") {
        setEditorOpen(false);
        setEvidenceOpen(false);
        setTab("document");
      }
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending("");
    }
  }
  const articleHeading = (
    <>
    <header className="article-heading article-desk-heading">
      <h1>
        <AgentDocumentMark
          text={
            draft === article
              ? article.title
              : (partial?.title ?? article.title)
          }
          agent={activeTitleAgent}
          track={running && live}
          revising={activity?.revising}
        >
          {draft === article
            ? article.title
            : (partial?.title ?? article.title)}
        </AgentDocumentMark>
      </h1>
      <div className="article-meta">
        <StatusTag status={article.status} article={article} />
        <span>Bản {article.contentVersion ?? 0}</span>
        <span title={new Date(article.updatedAt).toLocaleString('vi-VN')}>{dateLabel(article.updatedAt)}</span>
      </div>
      {(article.lastEditedBy || article.createdBy) && (
        <p className="article-attribution">
          {article.lastEditedBy ? `Chỉnh sửa bởi ${article.lastEditedBy}` : `Tạo bởi ${article.createdBy}`}
        </p>
      )}
      {!live && <p className="article-attribution"><span className="engine-label">Dữ liệu mẫu</span></p>}
      <ArticleCategories articleId={article.id} categories={article.categories} assignment={article.categoryAssignment} readOnly={!canManageKnowledge} refresh={refresh} />
      {!editing && canEdit && article.outline && <button type="button" className="button button-secondary" disabled={running || !!pending} onClick={() => {
        if (!switchTab('document')) return;
        setEditorOpen(true);
        requestAnimationFrame(() => document.getElementById('article-citations')?.scrollIntoView({ block: 'center' }));
      }}>Gắn trích dẫn</button>}
      {!!article.sourceWarnings?.length && <p className="warning-banner">Nguồn đã thay đổi, cần cập nhật nghiên cứu/kiểm chứng.</p>}
      <details className="article-context-details">
        <summary>Thông tin bài viết</summary>
        <dl>
          <div><dt>Từ khóa chính</dt><dd>{article.keyword || 'Chưa có'}</dd></div>
          <div><dt>Mục đích</dt><dd>{{ informational: 'Chia sẻ kiến thức', navigational: 'Hướng dẫn tìm thông tin', commercial: 'So sánh và lựa chọn', transactional: 'Hỗ trợ quyết định' }[article.intent] || article.intent}</dd></div>
          <div><dt>Nguồn tham khảo</dt><dd>{article.sourceIds.length} nguồn</dd></div>
          <div><dt>Số từ</dt><dd>{article.wordCount || 0}</dd></div>
          {live && article.model && <div><dt>Model</dt><dd>{article.model}</dd></div>}
        </dl>
        {!!article.targetPrompts?.length && <div className="article-context-prompts"><strong>Câu hỏi mục tiêu</strong><ul>{article.targetPrompts.map(prompt => <li key={prompt.id}>{prompt.text}</li>)}</ul></div>}
      </details>
    </header>
    {(requestQueued || article.editorialRequest) && activeTab === "document" && (
      <div className="article-editorial-status" role="status">
        <Loader2 size={15} className="spin" />
        {article.editorialRequest?.kind === "outline" &&
          "Đang viết theo dàn ý đã chỉnh"}
        {article.editorialRequest?.kind === "comment" &&
          "Đang xử lý nhận xét"}
        {requestQueued && !running && "Đã đưa yêu cầu vào hàng chờ"}
        {article.editorialRequest?.kind === "chat" && "Đang xử lý tin nhắn"}
      </div>
    )}
    {article.lastError && !showWorkflow && (
      <div className="warning-banner" role="alert">
        <CircleAlert size={17} /> {article.lastError}
      </div>
    )}
    </>
  );
  const isAuthorRole = role === "writer" || role === "owner";
  const showEditControl = isAuthorRole && article.status !== "published";
  const editDisabled = running || !canEdit;
  const showRecheckControl = isAuthorRole && live && article.status !== "published";
  const recheckLabel =
    article.status === "failed" &&
    article.stageIndex === 1 &&
    article.lastFailure?.code !== "stale_verification" &&
    (article.lastFailure?.stage === "claim-extraction" ||
      article.lastFailure?.stage === "fact-check")
      ? "Tiếp tục kiểm chứng"
      : "Kiểm tra lại";
  const recheckDisabled =
    running || !article.content.length || !canEdit || !!pending || editorOpen;
  const showRefreshControl = canRefresh;
  const refreshDisabled = running || !!pending || editorOpen;

  if (sidebarActionsRef) {
    sidebarActionsRef.current = {
      selectDocument: () => {
        switchTab("document");
      },
      selectPublish: () => {
        if (showPublication) switchTab("publication");
      },
      toggleEdit: () => {
        if (editing) {
          closeEditor();
          return;
        }
        if (editDisabled) return;
        if (!switchTab("document")) return;
        setEditClaimId(undefined);
        const at = Math.max(110, window.innerHeight * 0.26);
        const block = Array.from(
          documentRef.current?.querySelectorAll<HTMLElement>("[data-location]") ?? [],
        ).find((element) => element.getBoundingClientRect().bottom > at);
        const location = block?.dataset.location;
        setEditLocation(location ? { value: location } : undefined);
        setEditorOpen(true);
      },
      recheck: () => {
        if (recheckDisabled) return;
        if (!switchTab("document")) return;
        void action("recheck");
      },
      openRefresh: () => {
        if (refreshDisabled) return;
        if (!switchTab("document")) return;
        setError("");
        setRefreshOpen(true);
      },
    };
  }

  useEffect(() => {
    onSidebarStateChange?.({
      tab: activeTab,
      running,
      editing,
      canPublishTab: showPublication,
      showEdit: showEditControl,
      editDisabled,
      showRecheck: showRecheckControl,
      recheckLabel,
      recheckDisabled,
      showRefresh: showRefreshControl,
      refreshDisabled,
    });
  }, [
    onSidebarStateChange,
    activeTab,
    running,
    editing,
    showPublication,
    showEditControl,
    editDisabled,
    showRecheckControl,
    recheckLabel,
    recheckDisabled,
    showRefreshControl,
    refreshDisabled,
  ]);

  useEffect(() => {
    return () => {
      onSidebarStateChange?.(null);
      if (sidebarActionsRef) sidebarActionsRef.current = null;
    };
  }, [onSidebarStateChange, sidebarActionsRef]);

  return (
    <>
      <Modal open={refreshOpen} onOpenChange={setRefreshOpen} title="Làm mới bài viết" description={article.title}>
        <AIRefreshForm article={article} configured={aiConfigured} pending={!!pending}
          onGenerate={options => void action('refresh', false, options)} />
        <details className="refresh-analysis-disclosure">
          <summary>Kiểm tra nội dung hiện tại</summary>
          <p>Đối chiếu độ cũ của nguồn, liên kết và hồ sơ thương hiệu trước khi yêu cầu viết lại.</p>
          <button className="button button-secondary" disabled={!!pending} onClick={() => void action('refresh')}>Phân tích làm mới</button>
        </details>
        {error && <p role="alert" className="error-inline">{error}</p>}
      </Modal>
      <div ref={deskRef} className={`article-desk-grid${showWorkflow ? "" : " article-desk-no-rail"}`}>
        {showWorkflow && (
          <div className="article-desk-rail">
            <aside className="article-workbench-rail" aria-label="Tạo bản thảo">
              {showRunSettings && (
                <section className="workflow-card form-stack">
                  <h2>Thông tin bài viết</h2>
                  {live && (role === "writer" || role === "owner") ? (
                    <label>
                      {canResumeWriting ? "Nguồn khi chạy lại từ đầu" : "Nguồn nghiên cứu"}
                      <select
                        value={researchMode}
                        onChange={(event) =>
                          setResearchMode(
                            event.target.value === "web" ? "web" : "library",
                          )
                        }
                      >
                        <option value="web" disabled={!researchConfigured}>
                          Tìm nguồn mới trên web
                        </option>
                        <option value="library">
                          Nguồn của bài và thương hiệu ({librarySourceCount})
                        </option>
                      </select>
                    </label>
                  ) : (
                    !live && (
                      <p className="workflow-note">Bài dùng dữ liệu mẫu.</p>
                    )
                  )}
                  {(role === "writer" || role === "owner") && (
                    <>
                      {live && !aiConfigured && (
                        <p className="workflow-note">
                          Tạo bài bằng AI đang không khả dụng.
                        </p>
                      )}
                      {!sourceReady && (
                        <div className="workflow-note">
                          <p>
                            {researchMode === "web"
                              ? "Tìm kiếm web chưa khả dụng. Hãy dùng nguồn của bài và tài liệu thương hiệu."
                              : "Thêm nguồn web để tạo bản thảo."}
                          </p>
                          <button className="text-link" onClick={onOpenSources}>
                            Mở nguồn tài liệu <ArrowRight size={14} />
                          </button>
                        </div>
                      )}
                      <button
                        className="button button-primary"
                        disabled={
                          !canRun || (!canResumeWriting && !canResumeEditor && !sourceReady) || !!pending || editorOpen
                        }
                        onClick={() => {
                          if (switchTab("document"))
                            void action(canResumeEditor ? 'editor' : 'run', canResumeWriting);
                        }}
                      >
                        {pending === "run" || pending === 'editor' ? (
                          <Loader2 size={15} className="spin" />
                        ) : (
                          <Play size={15} />
                        )}
                        {canResumeEditor ? 'Tiếp tục biên tập' : canResumeWriting
                          ? "Tiếp tục viết"
                          : article.status === "draft"
                            ? "Bắt đầu tạo bài"
                            : live
                              ? "Chạy lại"
                              : "Chạy lại dữ liệu mẫu"}
                      </button>
                      {canResumeEditor && <p className="workflow-note" role="status">
                        Bản thảo và kết quả kiểm chứng được giữ lại. Chỉ chạy lại bước biên tập, không tự duyệt hay xuất bản.
                      </p>}
                      {canResumeWriting && (
                        <button
                          className="button button-secondary"
                          disabled={!canRun || !sourceReady || !!pending}
                          onClick={() => void action("run")}
                        >
                          Chạy lại từ đầu
                        </button>
                      )}
                    </>
                  )}
                </section>
              )}
              {live && connected && (role === 'writer' || role === 'owner') && article.status === 'researching' && (article.stageIndex ?? -1) < 0 && <div className="workflow-note">
                <button className="button button-secondary" disabled={!!pending || article.activeActivity?.stopRequested}
                  onClick={() => void action('run', false, { stopResearch: true })}>
                  {article.activeActivity?.stopRequested ? 'Đang dừng…' : 'Dừng nghiên cứu'}
                </button>
                {article.activeActivity?.stopRequested && <p role="status">Đang chờ thao tác hiện tại kết thúc để lưu tiến độ.</p>}
              </div>}
              {(['paused_by_budget', 'failed_budget'].includes(article.status) ||
                (live && (article.stageIndex ?? -1) < 0 && ['failed', 'review'].includes(article.status))) && <div className="workflow-note">
                <p>Đã lưu tiến độ. Chọn Chạy tiếp để tiếp tục phần đang dừng.</p>
                <button className="button button-primary" disabled={!canRun || !!pending} onClick={() => void action('run', false, { resumeStage: true })}>Chạy tiếp</button>
              </div>}
              <ArticleWorkflow article={article} onOutline={visibleOutline ? () => setOutlineOpen(true) : undefined}
                followControl={running && live && (
                  <button type="button" className="text-link follow-agent" aria-pressed={followAgent}
                    onClick={() => setFollowAgent(!followAgent)}>
                    Theo dõi con trỏ
                  </button>
                )}>
                {error && (
                  <p className="error-inline" role="alert">
                    {error}
                  </p>
                )}
              </ArticleWorkflow>
              {!editing && draft.content.length > 0 && (
                <ArticleToc
                  sections={draft.content}
                  documentRef={documentRef}
                  onOutline={visibleOutline ? () => setOutlineOpen(true) : undefined}
                />
              )}
            </aside>
          </div>
        )}
        <div className="article-desk-main">
          {error && !showWorkflow && (
            <p className="error-inline" role="alert">
              {error}
            </p>
          )}
          {activeTab === "publication" ? (
            <div
              id="article-tab-panel"
              role="tabpanel"
              aria-label="Đăng WordPress"
              className="article-publication-view"
            >
              <header className="publication-article-header">
                <h1>{article.title}</h1>
                <div className="article-meta">
                  <StatusTag status={article.status} article={article} />
                  <span>Bản {article.contentVersion ?? 0}</span>
                  {!live && <span className="engine-label">Dữ liệu mẫu</span>}
                  {article.status === "published" && article.approvalCurrent && (
                    <a
                      className="text-link"
                      href={
                        newsroomId
                          ? `/api/articles/${article.id}/preview?newsroom=${encodeURIComponent(newsroomId)}`
                          : `/preview/${article.id}`
                      }
                      target="_blank"
                      rel="noreferrer"
                    >
                      Xem bản duyệt local <ExternalLink size={14} aria-hidden="true" />
                    </a>
                  )}
                </div>
              </header>
              <PublicationPanel
                article={article}
                role={role}
                canPublish={canPublish}
                connected={connected}
                refresh={refresh}
                onOpenSettings={onOpenSettings}
                onOpenReview={openPublicationReview}
              />
            </div>
          ) : (
            <div
              className={`article-layout ${showActivity ? "article-with-sidebar" : ""}`}
            >
              <section
                id="article-tab-panel"
                role="tabpanel"
                aria-label="Nội dung"
                className={`document-panel ${tab !== "document" && !editing ? "panel-non-document" : ""}`}
              >
                {articleHeading}
                {activeTab === 'document' && article.refreshProposal?.status === 'pending' && (
                  <RefreshProposalPanel key={article.refreshProposal.id} article={article}
                    onSubmitRewrite={canRefresh ? (edits, reason) => void action('refresh', false, { edits, reason }) : undefined}
                    proposal={article.refreshProposal} canApprove={canApproveRefresh} pending={pending}
                    onApprove={() => void action('refresh-approve')}
                    onReject={() => void action('refresh-reject', false, { reason: 'Đề xuất chưa đủ căn cứ để áp dụng.' })} />
                )}
                {editing ? (
                  <ArticleEditor
                    article={article}
                    open
                    onClose={() => {
                      markEditorDirty(false);
                      setEditorOpen(false);
                      setEvidenceOpen(false);
                      setTab("document");
                    }}
                    onSaved={refresh}
                    onDirtyChange={markEditorDirty}
                    selectedText={
                      article.claims.find((claim) => claim.id === editClaimId)
                        ?.text
                    }
                    selectedLocation={editLocation}
                    connected={connected}
                  />
                ) : (
                  <>
                    {activeTab === "document" &&
                      (draft.content.length ? (
                        <div ref={documentRef}>
                          <ArticleDocument
                            article={draft}
                            running={running && live}
                            activity={activity}
                            preview={showDraftPreview}
                            pendingSections={pendingSections}
                            reviewItems={
                              showDraftPreview && partial ? [] : reviewItems
                            }
                            sources={sources}
                            activeClaim={activeClaim}
                            highlight={evidenceOpen}
                            onSource={showSource}
                          />
                          {(canRevise || canSavePassage) && !evidenceOpen && (
                            <PassageComment
                              root={documentRef}
                              key={article.contentVersion}
                              canRevise={canRevise}
                              canSave={canSavePassage}
                              onSubmit={async (passage, note, recipient) => {
                                if (recipient === "save") {
                                  await post(`/articles/${article.id}/passage-note`, {
                                    ...passage, note, contentHash: article.contentHash,
                                  });
                                  notify("Đã lưu ghi chú trong Quá trình làm bài.");
                                  void refresh().catch(() => {});
                                } else {
                                  await requestRevision({ kind: "comment", ...passage, note, recipient });
                                }
                              }}
                            />
                          )}
                        </div>
                      ) : (
                        <ArticleDraftPlaceholder
                          running={running}
                          activity={activity}
                          canRun={role === "writer" || role === "owner"}
                          savedOutline={canResumeWriting}
                        />
                      ))}
                    {activeTab === "document" &&
                      article.editorialRequest &&
                      !running &&
                      canRevise && (
                        <button
                          className="button button-secondary"
                          onClick={() =>
                            void requestRevision({ kind: "retry" }).catch(
                              () => {},
                            )
                          }
                        >
                          Thử lại yêu cầu chỉnh bài
                        </button>
                      )}
                  </>
                )}
              </section>
              {showActivity && (
                <div className="article-side-panel">
                  <div className="article-side-tabs" role="tablist" aria-label="Công cụ bản thảo"
                    onKeyDown={(event) => {
                      if (!["Home", "End", "ArrowLeft", "ArrowRight"].includes(event.key)) return;
                      const available = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
                      const index = available.findIndex((button) => button === event.target);
                      const next = event.key === "Home" ? available[0] :
                        event.key === "End" ? available.at(-1) :
                        available[(index + (event.key === "ArrowRight" ? 1 : available.length - 1)) % available.length];
                      event.preventDefault();
                      next?.click();
                      next?.focus();
                    }}>
                    <button type="button" id="article-activity-tab" role="tab" aria-selected={!reviewOpen && !sourcesOpen}
                      aria-controls="article-activity-panel" tabIndex={reviewOpen || sourcesOpen ? -1 : 0}
                      onClick={() => { setEvidenceOpen(false); setReviewOpen(false); setSourcesOpen(false); setLocationMessage(""); }}>
                      Quá trình
                    </button>
                    <button type="button" id="article-review-tab" role="tab" aria-selected={reviewOpen}
                      aria-controls="article-review-panel" tabIndex={reviewOpen ? 0 : -1}
                      aria-label="Đối chiếu và nhận xét"
                      disabled={!article.content.length} onClick={() => { setSourcesOpen(false); setReviewOpen(true); }}>
                      Kiểm tra
                    </button>
                    <button type="button" id="article-sources-tab" role="tab" aria-selected={sourcesOpen}
                      aria-controls="article-sources-panel" tabIndex={sourcesOpen ? 0 : -1}
                      aria-label="Nguồn đã dùng"
                      onClick={() => { setEvidenceOpen(false); setReviewOpen(false); setSourcesOpen(true); }}>
                      Nguồn
                    </button>
                  </div>
                  <div id="article-activity-panel" role="tabpanel" aria-labelledby="article-activity-tab" hidden={reviewOpen || sourcesOpen}>
                    <ArticleActivity
                      onUpdated={refresh}
                      onSources={() => { setEvidenceOpen(false); setReviewOpen(false); setSourcesOpen(true); }}
                      article={article}
                      onLocate={locateIssue}
                      canRestore={connected && !busy && (role === "writer" || role === "owner")}
                      onRestored={async () => {
                        notify("Đã khôi phục phiên bản; bài đang chờ kiểm tra và duyệt lại.");
                        await refresh();
                      }}
                      onOutline={visibleOutline ? () => setOutlineOpen(true) : undefined}
                      onSend={live && !!visibleOutline && !!article.content.length && article.status !== "published" &&
                        (role === "owner" || role === "writer")
                        ? (note, recipient) => requestRevision({ kind: "chat", note, recipient })
                        : undefined}
                    />
                  </div>
                  <div id="article-review-panel" role="tabpanel" aria-labelledby="article-review-tab" hidden={!reviewOpen}>
                    <ArticleActivity article={article} mode="notes" onLocate={locateIssue}
                      onRevise={canRevise && article.outline && article.verification?.complete
                        ? () => void requestRevision({ kind: "feedback" }).then(() => setReviewOpen(false)).catch(() => {})
                        : undefined}
                    />
                    {locationMessage && <p className="source-security-note">{locationMessage}</p>}
                    <div id="article-evidence-panel">
                      <EvidenceInspector
                        article={article}
                        sources={sources}
                        source={evidenceSource}
                        onSource={showSource}
                        selectedId={selectedClaimId}
                        onSelect={selectClaim}
                        onLocate={(id) => locateClaim(id)}
                        onEdit={canEdit ? editClaim : undefined}
                      />
                    </div>
                  </div>
                  <div id="article-sources-panel" role="tabpanel" aria-labelledby="article-sources-tab" hidden={!sourcesOpen}>
                    {sourcesOpen && <SourceManager articleId={article.id} researchVersion={(article.evidenceSources || []).map(s => `${s.id}:${s.snapshotId}:${s.chunks?.map(c => c.id).join(',')}`).join('|')} readOnly={!canManageKnowledge} canEditPolicy={role === 'owner'} refresh={refresh} onRecheck={canEdit && !pending ? () => void action('recheck') : undefined} />}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
      {visibleOutline && outlineOpen && (
        <Modal
          open
          onOpenChange={(open) => {
            if (!open && (!outlineDirty.current || window.confirm("Bỏ thay đổi dàn ý chưa lưu?"))) {
              outlineDirty.current = false;
              onDirtyChange(editorDirty.current);
              setOutlineOpen(false);
            }
          }}
          title="Dàn ý của Bé Mè"
          description="Các đề mục và câu hỏi dùng để viết bản thảo."
        >
          <OutlineEditor
            outline={visibleOutline}
            activeSection={activity?.sectionIds?.[0]}
            canEdit={canRevise && !editing}
            onDirty={(dirty) => {
              outlineDirty.current = dirty;
              onDirtyChange(dirty || editorDirty.current);
            }}
            onRun={async (outline) => {
              await requestRevision({ kind: "outline", outline });
              setOutlineOpen(false);
            }}
          />
        </Modal>
      )}
      <Modal
        open={!!sourceOpen}
        onOpenChange={(open) => {
          if (!open) setSourceOpen(null);
        }}
        title={sourceOpen?.title || "Nguồn tài liệu"}
        description={
          sourceOpen?.originalUrl || "Nguồn mẫu tự biên soạn, chưa có URL gốc."
        }
      >
        {sourceOpen && <SourceDetails source={sourceOpen} />}
      </Modal>
    </>
  );
}
