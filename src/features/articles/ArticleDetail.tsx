import { useCallback, useEffect, useRef, useState, type MutableRefObject } from "react";
import {
  Archive,
  ArchiveRestore,
  ArrowLeft,
  ChevronRight,
  CircleAlert,
  Loader2,
  MousePointer2,
  PencilLine,
  PanelRightOpen,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Square,
  X,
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
import { agentByNode, articleAgents, type ArticleAgent } from "./articleAgents";
import { isClaimResolved, readyToReview, waitingForReview } from "./state";
import ArticleActivity from "./ArticleActivity";
import ArticleToolsDrawer from "./ArticleToolsDrawer";
import { useMobileViewport } from "../dashboard/useMobileDrawer";
import ResearchDisclosure from "./ResearchDisclosure";
import RefreshProposalPanel from "./RefreshProposalPanel";
import AIRefreshForm from "./AIRefreshForm";
import "./editorial-desk.css";
import PublicationPanel, { prefetchPublicationState } from "./PublicationPanel";
import "./writer.css";
import EvidenceInspector from "../../EvidenceInspector";
import SourceDetails from "../../SourceDetails";
import SourceManager from "../research/SourceManager";
import {
  Modal,
  isRunning,
} from "../../components";
import type { Article, OutlinePlan, Source } from "../../types";
import type { Role } from "../../auth";
import { post } from "../../api";

export interface ArticleSidebarState {
  articleId: string;
  newsroomId?: string;
  revisionKey: string;
  canRestore: boolean;
  actionHint: string;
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
  restored: () => Promise<void>;
  selectDocument: () => void;
  selectPublish: () => void;
  toggleEdit: () => void;
  recheck: () => void;
  openRefresh: () => void;
}

export default function ArticleDetail({
  article: loadedArticle,
  brandName,
  sources,
  refresh,
  notify,
  connected,
  aiConfigured,
  researchConfigured,
  onOpenSettings,
  onBack,
  onDirtyChange,
  role,
  username,
  canPublish,
  newsroomId,
  onSidebarStateChange,
  sidebarActionsRef,
}: {
  article: Article;
  brandName?: string;
  sources: Source[];
  refresh: () => Promise<void>;
  notify: (message: string) => void;
  connected: boolean;
  aiConfigured: boolean;
  researchConfigured: boolean;
  onOpenSettings: () => void;
  onBack: () => void;
  onDirtyChange: (dirty: boolean) => void;
  role: Role;
  username: string;
  canPublish?: boolean;
  newsroomId?: string;
  onSidebarStateChange?: (state: ArticleSidebarState | null) => void;
  sidebarActionsRef?: MutableRefObject<ArticleSidebarActions | null>;
}) {
  const [savedArticle, setSavedArticle] = useState<Article | null>(null);
  const article = savedArticle && (savedArticle.contentVersion || 0) >= (loadedArticle.contentVersion || 0)
    ? savedArticle : loadedArticle;
  useEffect(() => {
    if (savedArticle && loadedArticle.contentHash === savedArticle.contentHash &&
        (loadedArticle.contentVersion || 0) >= (savedArticle.contentVersion || 0)) setSavedArticle(null);
  }, [loadedArticle, savedArticle]);
  const [dismissedSourceWarning, setDismissedSourceWarning] = useState('');
  const [dismissedResearchConsent, setDismissedResearchConsent] = useState('');
  const researchConsentKey = `${article.id}:${article.researchConsent?.id}`;
  const sourceWarningKey = article.id + JSON.stringify(article.sourceWarnings);
  const [tab, setTab] = useState<"document" | "publication">(() => {
    try {
      if (sessionStorage.getItem("folio.wp.returnArticle") === loadedArticle.id) {
        sessionStorage.removeItem("folio.wp.returnArticle");
        return "publication";
      }
    } catch {
      /* ignore */
    }
    return "document";
  });
  const [pending, setPending] = useState("");
  const [refreshOpen, setRefreshOpen] = useState(false);
  const [requestQueued, setRequestQueued] = useState(false);
  const [followAgent, setFollowAgent] = useState(true);
  const mobile = useMobileViewport();
  const [toolsOpen, setToolsOpen] = useState(false);
  const toolsOpenRef = useRef(false);
  toolsOpenRef.current = mobile && toolsOpen;
  const closeTools = () => setToolsOpen(false);
  const [sourceOpen, setSourceOpen] = useState<Source | null>(null);
  const [error, setError] = useState("");
  const [editorOpen, setEditorOpen] = useState(false);
  const [outlineOpen, setOutlineOpen] = useState(false);
  const [editLocation, setEditLocation] = useState<{ value: string }>();
  const [editClaimId, setEditClaimId] = useState<string>();
  const editorDirty = useRef(false);
  const outlineDirty = useRef(false);
  const proposalDirty = useRef(false);
  const documentRef = useRef<HTMLDivElement>(null);
  const [evidenceSource, setEvidenceSource] = useState<Source | null>(null);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [sideTab, setSideTab] = useState<"activity" | "review" | "sources">("activity");
  const [selectedClaimId, setSelectedClaimId] = useState<string | null>(null);
  const [locationMessage, setLocationMessage] = useState("");
  const [rewriteModalOpen, setRewriteModalOpen] = useState(false);
  const [rewriteTargetId, setRewriteTargetId] = useState("");
  const [rewriteRecipient, setRewriteRecipient] = useState<ArticleAgent>("writer");
  const [rewriteNote, setRewriteNote] = useState("");
  const [composerDraft, setComposerDraft] = useState<{ id: number; recipient: ArticleAgent; note: string } | null>(null);
  const live = article.engine === "ai";
  const currentSourceIds = article.articleSources
    ? [...new Set(article.articleSources.filter(source => !source.removedAt && source.sourceId).map(source => source.sourceId!))]
    : article.sourceIds;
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
  const archived = Boolean(article.archivedAt);
  const editing = editorOpen && !archived;
  const showRunSettings =
    !archived && !running && (!article.content.length || article.status === "failed");
  const showPublication = !archived && !running && article.content.length > 0;
  useEffect(() => {
    if (!showPublication || !connected || tab === "publication") return;
    const timer = window.setTimeout(() => {
      prefetchPublicationState(article, newsroomId);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [showPublication, connected, tab, article.id, article.contentVersion, article.contentHash, newsroomId]);
  const activeTab =
    tab === "publication" && !showPublication ? "document" : tab;
  const showWorkflow = activeTab === "document" && (running || showRunSettings ||
    (live && (!!visibleOutline || !!article.supervisor)));
  const showActivity =
    activeTab === "document";
  const sourceReady = !live || researchConfigured;
  const canEdit =
    !archived &&
    (role === "writer" || role === "owner") &&
    live &&
    !busy &&
    article.status !== "published" &&
    !!article.content.length &&
    connected;
  const canManageKnowledge = !archived && (role === 'owner' || (role === 'writer' && (!article.assignment?.writer || article.assignment.writer === username)))
    && connected && !busy && !pending && article.status !== 'published';
  const removedSourceIds = new Set(article.articleSources?.filter(m => m.removedAt).map(m => m.sourceId));
  const activeSourceCount = article.sourceIds.filter(id => !removedSourceIds.has(id)).length;
  const canRevise =
    !archived &&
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
  const canRefresh = !archived && connected && !busy &&
    (role === "writer" || role === "owner") && article.status === "published";
  const canApproveRefresh = !archived && connected && !busy &&
    (role === "reviewer" || role === "owner") &&
    article.refreshProposal?.status === "pending";
  const canSavePassage = !archived && connected && !!newsroomId && !busy &&
    (role === "owner" || role === "writer" || role === "reviewer");
  const canResumeWriting =
    !archived &&
    live &&
    article.status === "failed" &&
    article.stageIndex === 0 &&
    article.lastFailure?.stage === "writer" &&
    !!article.outline &&
    !!article.evidenceSources?.length &&
    !article.editorialRequest;
  const canRun =
    !archived &&
    (role === "writer" || role === "owner") &&
    !busy &&
    article.status !== "published" &&
    (!live || aiConfigured) &&
    connected;
  const canResumeEditor = !archived && live && article.status === 'failed' && article.stageIndex === 2 &&
    article.lastFailure?.stage === 'editor' && !!article.writerContractVersion &&
    !!article.content.length && !!article.evidenceSources?.length;
  const unresolved = article.claims.filter((claim) => !isClaimResolved(claim));
  const activeClaim =
    article.claims.find((claim) => claim.id === selectedClaimId) ||
    unresolved[0] ||
    article.claims[0];
  useEffect(() => {
    if (!followAgent || !activity || activeTab !== "document" || toolsOpenRef.current) return;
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
      onDirtyChange(dirty || outlineDirty.current || proposalDirty.current);
    },
    [onDirtyChange],
  );
  const markProposalDirty = useCallback((dirty: boolean) => {
    proposalDirty.current = dirty;
    onDirtyChange(dirty || editorDirty.current || outlineDirty.current);
  }, [onDirtyChange]);
  const switchTab = useCallback(
    (next: "document" | "publication") => {
      if (next === tab) return true;
      if (
        (editorDirty.current || proposalDirty.current) &&
        !window.confirm("Bỏ những thay đổi chưa lưu?")
      ) {
        return false;
      }
      markEditorDirty(false);
      setTab(next);
      setToolsOpen(false);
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
    setSideTab("review");
    if (mobile) setToolsOpen(true);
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
    notify("Đã gửi yêu cầu chỉnh bài. Theo dõi trong tab Trao đổi.");
    void refresh()
      .catch(() => {})
      .finally(() => setRequestQueued(false));
  }
  function showSource(source: Source | null) {
    setEvidenceSource(source);
    if (source) {
      setEvidenceOpen(true);
      setSideTab("review");
      if (mobile) setToolsOpen(true);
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
    setSideTab("review");
  }
  function locateClaim(id = activeClaim?.id) {
    if (!id) return;
    selectClaim(id);
    if (!editorOpen) setTab("document");
    requestAnimationFrame(() => {
      const path = article.claims.find(claim => claim.id === id)?.location?.path.replace(/\.sentence\.\d+$/, "");
      const block = path === "title"
        ? document.querySelector<HTMLElement>(".article-heading h1")
        : path ? documentRef.current?.querySelector<HTMLElement>(`[data-location="${CSS.escape(path)}"]`) : null;
      const mark = block
        ? block.querySelector<HTMLElement>("[data-active-claim]")
        : documentRef.current?.querySelector<HTMLElement>("[data-active-claim]");
      const target = mark || block;
      const details = target?.closest("details");
      if (details) details.open = true;
      setLocationMessage(mark ? "" : target
        ? "Đã mở đoạn chứa khẳng định. Câu có thể đã thay đổi."
        : "Không tìm thấy câu trong bản thảo hiện tại. Hãy đối chiếu nội dung câu và nguồn.");
      if (target) {
        closeTools();
        target.tabIndex = -1;
        target.scrollIntoView({ block: "center" });
        target.focus({ preventScroll: true });
      }
    });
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
      closeTools();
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
        closeTools();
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
      const runOptions = resumeWriting ? { resumeWriting: true } : { researchMode: "web", ...payload };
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
      if (name === "unarchive") notify("Đã bỏ lưu trữ bài viết. Bạn có thể chỉnh sửa hoặc tiếp tục tạo bài.");
      if (name === "editor" || name === "recheck") {
        setEditorOpen(false);
        setEvidenceOpen(false);
        setTab("document");
      }
      await refresh();
    } catch (err) {
      setError((err as Error).message);
      if (payload.researchDecision) {
        // Reconcile expired consent without repeating a rejected decision.
        try { await refresh(); } catch { /* Keep the original action error visible. */ }
      }
    } finally {
      setPending("");
    }
  }
  const articleHeading = (
    <>
    <header className="article-heading article-desk-heading">
      <div className="article-heading-actions">
        <button type="button" className="text-link article-back" onClick={onBack}>
          <ArrowLeft size={14} aria-hidden="true" /> Về danh sách bài viết
        </button>
        {mobile && showActivity && (
          <button type="button" className="button article-tools-trigger"
            aria-label="Tiến độ và trao đổi" aria-haspopup="dialog"
            aria-expanded={toolsOpen} aria-controls="article-tools-drawer" onClick={() => setToolsOpen(true)}>
            <span>Tiến độ</span>
            <PanelRightOpen size={16} aria-hidden="true" />
          </button>
        )}
      </div>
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
    </header>
    {archived && (
      <div className="article-archived-banner" role="status">
        <div className="article-archived-banner-copy">
          <Archive size={16} aria-hidden="true" />
          <div>
            <strong>Bài viết đang trong kho lưu trữ</strong>
            <p>Đang ở chế độ chỉ xem. Bỏ lưu trữ để chỉnh sửa, gọi AI viết tiếp hoặc gửi duyệt.</p>
          </div>
        </div>
        {(role === "writer" || role === "owner") && (
          <button
            type="button"
            className="button button-primary article-unarchive-btn"
            disabled={!connected || !!pending}
            onClick={() => void action("unarchive")}
          >
            {pending === "unarchive" ? (
              <Loader2 size={14} className="spin" aria-hidden="true" />
            ) : (
              <ArchiveRestore size={14} aria-hidden="true" />
            )}
            <span>{pending === "unarchive" ? "Đang khôi phục…" : "Bỏ lưu trữ"}</span>
          </button>
        )}
      </div>
    )}
    {!!article.sourceWarnings?.length && !archived && dismissedSourceWarning !== sourceWarningKey && <p className="warning-banner source-dismissible"><span>Nguồn đã thay đổi, cần cập nhật nghiên cứu/kiểm chứng.</span><button className="icon-button" aria-label="Đóng thông báo nguồn" onClick={() => setDismissedSourceWarning(sourceWarningKey)}><X size={14} /></button></p>}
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
  const showEditControl = !archived && isAuthorRole && live && article.status !== "published";
  const editDisabled = running || !canEdit;
  const showRecheckControl = !archived && isAuthorRole && live && article.status !== "published";
  const recheckLabel =
    article.status === "failed" &&
    article.stageIndex === 1 &&
    article.lastFailure?.code !== "stale_verification" &&
    (article.lastFailure?.stage === "claim-extraction" ||
      article.lastFailure?.stage === "fact-check")
      ? "Tiếp tục kiểm chứng"
      : "Kiểm chứng lại";
  const recheckDisabled =
    running || !article.content.length || !canEdit || !!pending || editorOpen;
  const showRefreshControl = canRefresh;
  const refreshDisabled = running || !!pending || editorOpen;

  const isUserStopped =
    live && article.status === "failed" && article.lastFailure?.code === "user_stopped";
  const isPausedRun =
    !running &&
    (isUserStopped ||
      ["paused_by_budget", "failed_budget"].includes(article.status) ||
      (live && (article.stageIndex ?? -1) < 0 && article.status === "failed"));
  const isStopPending = running && (!!article.activeActivity?.stopRequested || pending === "stop");
  const isResumingOrRestarting = pending === "resume" || pending === "restart";
  const showRunningActions = running || isResumingOrRestarting;
  const showPausedActions = !showRunningActions && isPausedRun;
  const showFinishedActions =
    !showRunningActions && !showPausedActions && article.content.length > 0 && article.status !== "published";

  const outlineTargets = (() => {
    const items: { id: string; code: string; label: string; level?: number; kind?: string }[] = [];
    if (article.excerpt) {
      items.push({ id: "excerpt", code: "MB", label: "Mở bài", kind: "Mở bài" });
    }
    const sections = visibleOutline?.sections?.length
      ? visibleOutline.sections.map((section) => ({
          id: section.id,
          heading: section.heading,
          level: section.level,
        }))
      : article.content
          .filter((section) => !section.id?.startsWith("faq-"))
          .map((section, idx) => ({
            id: section.id || `sec-${idx}`,
            heading: section.heading,
            level: section.level ?? 2,
          }));
    sections.forEach((section, index) => {
      items.push({
        id: section.id,
        code: String(index + 1).padStart(2, "0"),
        label: section.heading,
        level: section.level,
      });
    });
    if (visibleOutline?.faq?.length || article.content.some((section) => section.id?.startsWith("faq-"))) {
      items.push({ id: "faq", code: "FAQ", label: "Câu hỏi thường gặp", kind: "FAQ" });
    }
    items.push({ id: "all", code: "ALL", label: "Toàn bộ cấu trúc bài viết", kind: "Tổng thể" });
    return items;
  })();

  function handleToggleEdit() {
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
    closeTools();
  }

  async function handleStop() {
    if (!connected || pending || !running) return;
    setPending("stop");
    setError("");
    try {
      await post(`/articles/${article.id}/run`, { stop: true });
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending("");
    }
  }

  async function handleResume() {
    if (!connected || pending || !canRun) return;
    setPending("resume");
    setError("");
    try {
      await post(`/articles/${article.id}/run`, { resumeStage: true });
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending("");
    }
  }

  async function handleRestart() {
    if (!connected || pending || !canRun) return;
    setPending("restart");
    setError("");
    try {
      await post(`/articles/${article.id}/run`, { researchMode: "web" });
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending("");
    }
  }

  function openRewriteModal() {
    const firstSection = outlineTargets.find((item) => item.id !== "excerpt" && item.id !== "all") ?? outlineTargets[0];
    setRewriteTargetId(firstSection?.id ?? "all");
    setRewriteRecipient("writer");
    setRewriteNote("");
    setRewriteModalOpen(true);
  }

  function submitRewriteDraft() {
    const chosen = outlineTargets.find((item) => item.id === rewriteTargetId);
    const label = chosen?.label || "bài viết";
    const trimmed = rewriteNote.trim();
    const message =
      chosen?.id === "all"
        ? trimmed
          ? `Nhờ viết lại toàn bộ bài viết theo yêu cầu: ${trimmed}`
          : "Nhờ viết lại toàn bộ bài viết cho mạch lạc, tự nhiên và bám sát nguồn đã chọn."
        : trimmed
          ? `Nhờ viết lại mục "${label}": ${trimmed}`
          : `Nhờ viết lại mục "${label}" cho rõ ý, tự nhiên và bám sát nguồn đã chọn.`;
    setRewriteModalOpen(false);
    setEvidenceOpen(false);
    setSideTab("activity");
    if (mobile) setToolsOpen(true);
    setComposerDraft({
      id: Date.now(),
      recipient: rewriteRecipient,
      note: message,
    });
  }

  const actionHint = (showEditControl && editDisabled) || (showRecheckControl && recheckDisabled)
    ? !connected ? "Cần kết nối máy chủ."
      : busy || pending ? "Bài đang được xử lý."
        : !aiConfigured ? "AI chưa được cấu hình."
          : !article.content.length ? "Cần có bản thảo."
            : editorOpen ? "Đóng trình sửa để kiểm tra lại." : ""
    : "";

  if (sidebarActionsRef) {
    sidebarActionsRef.current = {
      restored: async () => {
        notify("Đã khôi phục phiên bản; bài đang chờ kiểm tra và duyệt lại.");
        await refresh();
      },
      selectDocument: () => {
        switchTab("document");
      },
      selectPublish: () => {
        if (showPublication) switchTab("publication");
      },
      toggleEdit: handleToggleEdit,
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
      articleId: article.id,
      newsroomId,
      revisionKey: `${article.contentVersion}:${article.contentHash}:${running}:${archived}`,
      canRestore: !archived && connected && !busy && !editing && !pending && (role === "writer" || role === "owner"),
      actionHint,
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
    article.id,
    newsroomId,
    article.contentVersion,
    article.contentHash,
    connected,
    busy,
    pending,
    role,
    actionHint,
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
    archived,
  ]);

  useEffect(() => {
    return () => {
      onSidebarStateChange?.(null);
      if (sidebarActionsRef) sidebarActionsRef.current = null;
    };
  }, [onSidebarStateChange, sidebarActionsRef]);

  const workflowToc = showWorkflow && !editing && draft.content.length > 0 && (
    <ArticleToc
      sections={draft.content}
      documentRef={documentRef}
      onNavigate={mobile ? closeTools : undefined}
      onOutline={visibleOutline ? () => setOutlineOpen(true) : undefined}
    />
  );
  const workflowRail = showWorkflow ? (
    <aside className="article-workbench-rail" aria-label="Tạo bản thảo">
      <ArticleWorkflow
        article={article}
        onOutline={visibleOutline ? () => setOutlineOpen(true) : undefined}
        followControl={running && live && (
          <button type="button" className="follow-agent" aria-pressed={followAgent}
            onClick={() => setFollowAgent(!followAgent)}>
            <MousePointer2 size={13} aria-hidden="true" />
            <span>Theo dõi con trỏ</span>
            <span className="follow-agent-indicator" aria-hidden="true" />
          </button>
        )}
      />
      {!mobile && workflowToc}
    </aside>
  ) : null;
  return (
    <>
      {article.researchConsent?.status === 'pending' && canEdit && dismissedResearchConsent === researchConsentKey && (
        <p role="status" className="warning-banner">
          Bài đang chờ bạn chọn cách bổ sung bằng chứng.
          <button className="button button-secondary" onClick={() => setDismissedResearchConsent('')}>Xem yêu cầu</button>
        </p>
      )}
      <Modal open={article.researchConsent?.status === 'pending' && canEdit && dismissedResearchConsent !== researchConsentKey} onOpenChange={(open) => {
        if (!open) setDismissedResearchConsent(researchConsentKey);
      }} title="Tìm thêm bằng chứng?" description="Chọn tìm thêm trên web hoặc sửa với nguồn hiện có. Bạn có thể đóng và quyết định sau.">
        <p>Chưa tìm đủ bằng chứng trong nguồn đã duyệt. Tìm thêm trên web cần thêm thời gian và lượt xử lý. Bé Bắp sẽ xem xét nguồn trước khi Bé Đậu kiểm lại.</p>
        <details><summary>Các ý cần kiểm tra</summary>{article.researchConsent?.requests.map((request, index) => <p key={index}>{request.text}</p>)}</details>
        <div className="research-consent-options">
          <section><h3>Tìm thêm bằng chứng</h3><p>Bé Tiêu tìm trên web, Bé Bắp duyệt nguồn rồi Bé Đậu kiểm chứng. Có thể tốn thêm lượt xử lý.</p>
            <button className="button button-primary" disabled={!!pending} onClick={() => void action('run', false, { researchDecision: 'accept', consentId: article.researchConsent?.id })}>Đồng ý tìm thêm trên web</button>
          </section>
          <section><h3>Sửa với nguồn hiện có</h3><p>Bé Gạo dùng nguồn đã có để sửa, bỏ hoặc giới hạn ý chưa đủ căn cứ, rồi gửi kiểm tra lại.</p>
            <button className="button button-secondary" disabled={!!pending} onClick={() => void action('run', false, { researchDecision: 'decline', consentId: article.researchConsent?.id })}>Tiếp tục sửa</button>
          </section>
        </div>
        {error && <p role="alert">{error}</p>}
      </Modal>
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
      <Modal
        open={rewriteModalOpen}
        onOpenChange={setRewriteModalOpen}
        title="Chọn phần cần viết lại"
        description="Chọn mục trong dàn ý và ghi chú nếu muốn, Folia sẽ điền sẵn yêu cầu vào khung Trao đổi."
      >
        <div className="rewrite-outline-dialog">
          <div className="rewrite-outline-list" role="radiogroup" aria-label="Danh sách dàn ý">
            {outlineTargets.map((item) => {
              const selected = rewriteTargetId === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  className={`rewrite-outline-item${selected ? " is-selected" : ""}${item.level === 3 ? " is-child" : ""}`}
                  onClick={() => {
                    setRewriteTargetId(item.id);
                    if (item.id === "all" && rewriteRecipient === "writer") {
                      setRewriteRecipient("writer");
                    }
                  }}
                >
                  <span className="rewrite-outline-code">{item.code}</span>
                  <span className="rewrite-outline-label">{item.label}</span>
                </button>
              );
            })}
          </div>
          <label className="rewrite-outline-field">
            <span>Gửi đến</span>
            <select
              value={rewriteRecipient}
              onChange={(event) => setRewriteRecipient(event.target.value as ArticleAgent)}
            >
              {Object.entries(articleAgents).map(([id, agent]) => (
                <option key={id} value={id}>{agent.name} ({agent.role})</option>
              ))}
            </select>
          </label>
          <label className="rewrite-outline-field">
            <span>Ghi chú thêm (tùy chọn)</span>
            <textarea
              rows={2}
              maxLength={400}
              value={rewriteNote}
              placeholder="Ví dụ: Viết gọn hơn, thêm so sánh cụ thể, giữ giọng chuyên sâu…"
              onChange={(event) => setRewriteNote(event.target.value)}
            />
          </label>
          <div className="rewrite-outline-actions">
            <button type="button" className="button button-secondary" onClick={() => setRewriteModalOpen(false)}>
              Hủy
            </button>
            <button
              type="button"
              className="button button-primary"
              disabled={!rewriteTargetId}
              onClick={submitRewriteDraft}
            >
              Điền vào khung trao đổi
            </button>
          </div>
        </div>
      </Modal>
      {activeTab === "document" && showPublication && article.status === "review" && (
        <div className="publication-actions">
          <p className="muted">
            {article.n5SubmissionId
              ? "Bài đã gửi duyệt. Người duyệt xem báo cáo và quyết định trước khi xuất bản."
              : "Kiểm chứng không tự duyệt bài. Mở bước duyệt để xem điều kiện và gửi bản thảo."}
          </p>
          <button type="button" className="button button-secondary" onClick={() => switchTab("publication")}>
            {article.n5SubmissionId ? "Xem duyệt nội dung" : "Mở bước duyệt nội dung"}
          </button>
        </div>
      )}
      <div className={`article-desk-grid${showWorkflow && !mobile ? "" : " article-desk-no-rail"}`}>
        {!mobile && showWorkflow && <div className="article-desk-rail">{workflowRail}</div>}
        <div className="article-desk-main">
          {error && (!mobile || !toolsOpen) && (
            <p className="error-inline" role="alert">
              {error}
            </p>
          )}
          {activeTab === "publication" ? (
            <div
              id="article-tab-panel"
              role="tabpanel"
              aria-label="Duyệt và xuất bản"
              className="article-publication-view"
            >
              <PublicationPanel
                key={article.id}
                article={article}
                newsroomId={newsroomId}
                brandName={brandName}
                role={role}
                canPublish={canPublish}
                connected={connected}
                refresh={refresh}
                notify={notify}
                onOpenSettings={onOpenSettings}
                onOpenReview={openPublicationReview}
                onBackToArticle={() => switchTab("document")}
                onStartRefresh={canRefresh ? () => {
                  if (switchTab("document")) setRefreshOpen(true);
                } : undefined}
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
                {showWorkflow && showRunSettings && isAuthorRole && (
                  <div className="article-run-actions">
                    {live && !aiConfigured ? (
                      <p className="workflow-note">Tạo bài bằng AI đang không khả dụng.</p>
                    ) : !sourceReady && !canResumeWriting && !canResumeEditor ? (
                      <p className="workflow-note">Tìm kiếm web chưa khả dụng. Kiểm tra cấu hình tìm kiếm rồi thử lại.</p>
                    ) : null}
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
                        <Loader2 size={15} className="spin" aria-hidden="true" />
                      ) : article.status === "draft" ? (
                        <Play size={15} aria-hidden="true" />
                      ) : (
                        <RotateCcw size={15} aria-hidden="true" />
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
                  </div>
                )}
                {activeTab === 'document' && article.refreshProposal?.status === 'pending' && (
                  <RefreshProposalPanel key={article.refreshProposal.id} article={article}
                    onSubmitRewrite={canRefresh ? (edits, reason) => void action('refresh', false, { edits, reason }) : undefined}
                    proposal={article.refreshProposal} canApprove={canApproveRefresh} pending={pending}
                    onDirtyChange={markProposalDirty}
                    onApprove={() => void action('refresh-approve')}
                    onReject={(reason) => void action('refresh-reject', false, { reason })} />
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
                    onSaved={(updated) => {
                      setSavedArticle(updated);
                      notify("Đã lưu bài.");
                      void refresh().catch((cause: Error) =>
                        notify(`Bài đã lưu nhưng chưa tải lại được: ${cause.message}`));
                    }}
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
                            newsroomId={newsroomId}
                            calendarRelatedArticles={article.calendarRelatedArticles}
                            status={article.status}
                            approvalCurrent={article.approvalCurrent}
                            readyToReview={readyToReview(article)}
                            waitingForReview={waitingForReview(article)}
                            running={running && live}
                            activity={activity}
                            preview={showDraftPreview}
                            pendingSections={pendingSections}
                            reviewItems={
                              showDraftPreview && partial ? [] : reviewItems
                            }
                            sources={sources}
                            activeClaim={activeClaim}
                            claims={activity?.verificationSnapshot || article.verification?.contentHash === article.contentHash ? article.claims : []}
                            onClaim={id => { selectClaim(id); if (mobile) setToolsOpen(true); }}
                            highlight={evidenceOpen || running || sideTab === "review"}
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
                                  notify("Đã lưu ghi chú trong tab Trao đổi.");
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
                          canRun={!archived && (role === "writer" || role === "owner")}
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
                <ArticleToolsDrawer mobile={mobile} open={toolsOpen} onClose={closeTools} trailing={workflowToc} leading={<>
                  {error && toolsOpen && <p className="error-inline" role="alert">{error}</p>}
                  {workflowRail}
                </>}>
                <div className="article-side-column">
                  {!archived && (live || showRefreshControl) && isAuthorRole && (showRunningActions || showPausedActions || showFinishedActions || showRefreshControl) && (
                    <div className="article-quick-actions" role="toolbar" aria-label="Thao tác bản thảo">
                      {showRunningActions && (
                        <div key="running" className="article-quick-group is-pop">
                          <button
                            type="button"
                            className="article-qa-btn is-stop"
                            disabled={isStopPending || !connected || isResumingOrRestarting}
                            onClick={() => void handleStop()}
                          >
                            {isStopPending ? <Loader2 size={13} className="spin" aria-hidden="true" /> : <Square size={12} aria-hidden="true" />}
                            <span>{isStopPending ? "Đang dừng…" : "Dừng"}</span>
                          </button>
                          <button
                            type="button"
                            className="article-qa-btn"
                            disabled
                            title="Chờ hoàn tất bản thảo để chỉnh sửa"
                          >
                            <PencilLine size={14} aria-hidden="true" />
                            <span>Chỉnh sửa</span>
                          </button>
                        </div>
                      )}
                      {showPausedActions && (
                        <div key="paused" className="article-quick-group is-pop">
                          <button
                            type="button"
                            className="article-qa-btn is-primary"
                            disabled={!canRun || !!pending}
                            onClick={() => void handleResume()}
                          >
                            <Play size={13} aria-hidden="true" />
                            <span>Viết tiếp</span>
                          </button>
                          <button
                            type="button"
                            className="article-qa-btn"
                            disabled={!canRun || !sourceReady || !!pending}
                            onClick={() => void handleRestart()}
                          >
                            <RotateCcw size={13} aria-hidden="true" />
                            <span>Viết lại</span>
                          </button>
                          <button
                            type="button"
                            className="article-qa-btn"
                            disabled
                            title="Chờ hoàn tất bản thảo để chỉnh sửa"
                          >
                            <PencilLine size={14} aria-hidden="true" />
                            <span>Chỉnh sửa</span>
                          </button>
                        </div>
                      )}
                      {showFinishedActions && (
                        <div key="finished" className="article-quick-group is-pop">
                          <button
                            type="button"
                            className={`article-qa-btn${editing ? " is-active" : ""}`}
                            disabled={editDisabled}
                            onClick={handleToggleEdit}
                          >
                            <PencilLine size={14} aria-hidden="true" />
                            <span>{editing ? "Thoát sửa" : "Chỉnh sửa"}</span>
                          </button>
                          {showRecheckControl && <button
                            type="button"
                            className="article-qa-btn"
                            disabled={recheckDisabled}
                            onClick={() => {
                              if (switchTab("document")) void action("recheck");
                            }}
                          >
                            <ShieldCheck size={14} aria-hidden="true" />
                            <span>{recheckLabel}</span>
                          </button>}
                          <button
                            type="button"
                            className="article-qa-btn"
                            disabled={!canRevise || editing || !!pending}
                            onClick={openRewriteModal}
                          >
                            <RotateCcw size={13} aria-hidden="true" />
                            <span>Viết lại</span>
                          </button>
                        </div>
                      )}
                      {!showRunningActions && !showPausedActions && !showFinishedActions && showRefreshControl && (
                        <div key="published" className="article-quick-group is-pop">
                          <button
                            type="button"
                            className="article-qa-btn"
                            disabled={refreshDisabled}
                            onClick={() => {
                              if (!switchTab("document")) return;
                              setError("");
                              setRefreshOpen(true);
                            }}
                          >
                            <RefreshCw size={13} aria-hidden="true" />
                            <span>Làm mới bài</span>
                          </button>
                        </div>
                      )}
                    </div>
                  )}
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
                    <button type="button" id="article-activity-tab" role="tab" aria-selected={sideTab === "activity"}
                      aria-controls="article-activity-panel" tabIndex={sideTab === "activity" ? 0 : -1}
                      onClick={() => { setEvidenceOpen(false); setSideTab("activity"); setLocationMessage(""); }}>
                      Trao đổi
                    </button>
                    <button type="button" id="article-review-tab" role="tab" aria-selected={sideTab === "review"}
                      aria-controls="article-review-panel" tabIndex={sideTab === "review" ? 0 : -1}
                      disabled={!article.content.length} onClick={() => setSideTab("review")}>
                      Kiểm tra {article.claims.length > 0 && <span className="article-tab-count" aria-hidden="true">{article.claims.length}</span>}
                    </button>
                    <button type="button" id="article-sources-tab" role="tab" aria-selected={sideTab === "sources"}
                      aria-controls="article-sources-panel" tabIndex={sideTab === "sources" ? 0 : -1}
                      onClick={() => { setEvidenceOpen(false); setSideTab("sources"); }}>
                      Nguồn {activeSourceCount > 0 && <span className="article-tab-count" aria-hidden="true">{activeSourceCount}</span>}
                    </button>
                  </div>
                  <div id="article-activity-panel" role="tabpanel" aria-labelledby="article-activity-tab" hidden={sideTab !== "activity"}>
                    <ArticleActivity
                      onUpdated={refresh}
                      onSources={() => { setEvidenceOpen(false); setSideTab("sources"); }}
                      article={article}
                      onLocate={locateIssue}
                      onOutline={visibleOutline ? () => setOutlineOpen(true) : undefined}
                      draftMessage={composerDraft}
                      onSend={!archived && live && !!visibleOutline && !!article.content.length && article.status !== "published" &&
                        (role === "owner" || role === "writer")
                        ? (note, recipient) => requestRevision({ kind: "chat", note, recipient })
                        : undefined}
                    />
                  </div>
                  <div id="article-review-panel" role="tabpanel" aria-labelledby="article-review-tab" hidden={sideTab !== "review"}>
                    {locationMessage && <p className="source-security-note">{locationMessage}</p>}
                    <div id="article-evidence-panel">
                      {article.verification?.complete && (article.verification.round || 0) >= 2 &&
                        article.claims.some(claim => claim.verdict === 'contradicted') && <div className="human-decision-notice" role="status">
                          <strong>Còn khẳng định mâu thuẫn với bằng chứng</strong>
                          <p>Vẫn còn khẳng định mâu thuẫn. Chọn từng câu để nhờ Bé Gạo viết lại theo nguồn, bỏ số liệu, chuyển thành câu định tính hoặc tự sửa. Bài chưa đủ điều kiện duyệt.</p>
                        </div>}
                      <EvidenceInspector
                        article={article}
                        sources={sources}
                        source={evidenceSource}
                        onSource={showSource}
                        selectedId={selectedClaimId}
                        onSelect={selectClaim}
                        onLocate={(id) => locateClaim(id)}
                        onSave={canEdit ? async (id, text, citations) => {
                          const updated = await post<Article>(`/articles/${article.id}/claim-save`, { claimId: id, text, citations, contentHash: article.contentHash });
                          setSavedArticle(updated);
                          const index = article.claims.findIndex(item => item.id === id);
                          const next = article.claims.slice(index + 1).find(item => updated.claims.some(c => c.id === item.id)) || updated.claims[0];
                          if (next) setSelectedClaimId(next.id);
                          void refresh().catch((error: Error) => notify(error.message));
                        } : undefined}
                        onRepair={canEdit ? async (id, mode) => {
                          return await post<{ text: string; citations: { sourceId: string; chunkId: string }[] }>(
                            `/articles/${article.id}/claim-preview`, { claimId: id, mode, contentHash: article.contentHash });
                        } : undefined}
                      />
                      {activeClaim && (() => {
                        const rounds = new Set(article.trace.filter(event => event.supplementalRound && event.points?.some(point => point === activeClaim.text.slice(0, 300))).map(event => event.supplementalRound));
                        const entries = article.trace.filter(event => event.supplementalRound && rounds.has(event.supplementalRound));
                        return entries.some(event => event.researchEvent) ? <details className="claim-search-history">
                          <summary>Lượt tìm cho khẳng định này</summary>
                          <ResearchDisclosure entries={entries} sources={article.evidenceSources || []} />
                        </details> : null;
                      })()}
                    </div>
                  </div>
                  <div id="article-sources-panel" role="tabpanel" aria-labelledby="article-sources-tab" hidden={sideTab !== "sources"}>
                    <div className="panel-section-heading">
                      <h2 className="sr-only">Nguồn đã dùng</h2>
                      {!live && article.sourceIds.length > 0 && <p>Nguồn giả lập</p>}
                    </div>
                    {currentSourceIds.length > 0 && (
                      <details className="article-saved-sources">
                        <summary>Nguồn hiện có của bài</summary>
                          {currentSourceIds.map((id, index) => {
                            const source = sources.find((item) => item.id === id);
                            const citations = article.claims.filter((claim) =>
                              claim.sourceId === id || claim.evidence?.some((item) => item.sourceId === id),
                            ).length;
                            return source ? (
                              <button key={id} type="button" className="article-source-row" onClick={() => setSourceOpen(source)}>
                                <span className="source-index">[{index + 1}]</span>
                                <span className="article-source-copy">
                                  <strong>{source.title}</strong>
                                  <span className="article-source-meta">
                                    <span>{source.origin === "self-authored-fixture"
                                      ? "Nguồn mẫu tự biên soạn"
                                      : source.domain || source.collection || "Nguồn nội bộ"}</span>
                                    {(source.effectiveTrustTier || source.trustTier) && <span className="article-source-tier">Tier {source.effectiveTrustTier || source.trustTier}</span>}
                                  </span>
                                  {removedSourceIds.has(id)
                                    ? <small>Đã gỡ, giữ để đối chiếu</small>
                                    : citations > 0 && <small>Được trích ở {citations} câu</small>}
                                </span>
                                <ChevronRight size={16} aria-hidden="true" />
                              </button>
                            ) : (
                              <p key={id} className="source-security-note">Không tải được nguồn [{index + 1}]. Trích dẫn này chưa được xác minh.</p>
                            );
                          })}
                      </details>
                    )}
                    {sideTab === "sources" && <SourceManager articleId={article.id} researchVersion={(article.evidenceSources || []).map(s => `${s.id}:${s.snapshotId}:${s.chunks?.map(c => c.id).join(',')}`).join('|')} readOnly={!canManageKnowledge} canEditPolicy={role === 'owner'} refresh={refresh} onRecheck={canEdit && !pending ? () => void action('recheck') : undefined} />}
                  </div>
                </div>
                </div>
                </ArticleToolsDrawer>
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
              onDirtyChange(editorDirty.current || proposalDirty.current);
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
              onDirtyChange(dirty || editorDirty.current || proposalDirty.current);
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
        description=""
        className="article-source-dialog"
      >
        {sourceOpen && <SourceDetails source={sourceOpen} hideTitle />}
      </Modal>
    </>
  );
}
