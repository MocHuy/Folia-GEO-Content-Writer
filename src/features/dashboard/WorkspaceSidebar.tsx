import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  ChartNoAxesColumnIncreasing,
  Check,
  ChevronDown,
  CircleAlert,
  CircleDot,
  FileText,
  Globe2,
  House,
  Loader2,
  Menu,
  MessageSquareText,
  Plus,
  Pin,
  PinOff,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import BrandMark, { BrandName } from "../../BrandMark";
import { roleLabels, type Role } from "../../auth";
import { newsroomDisplayName } from "../../app/newsroomIdentity";
import type { Newsroom } from "../newsrooms/types";
import ArticleRevisions from "../articles/ArticleRevisions";
import type { ArticleSidebarState } from "../articles/ArticleDetail";
import { InvitationNotifications } from "../newsrooms/members/InvitationNotifications";
import {
  isBackgroundPromptRunning,
  useBackgroundPromptJob,
} from "../prompt-generation/backgroundPromptJob";
import AccountMenu from "./AccountMenu";
import { readSidebarMode, sidebarIsPinned, sidebarPreferenceKey, type SidebarMode } from "./sidebarMode";
import { useDrawerContent, useMobileDrawerFocus, useMobileViewport } from "./useMobileDrawer";
import "./sidebar.css";

interface WorkspaceSidebarProps {
  username: string;
  accountName?: string;
  userRole: Role;
  rooms: Newsroom[];
  activeRoom?: Newsroom;
  activeBrandName?: string;
  activePage: string;
  sourceCount?: number;
  reviewBadge?: number;
  setupCompleted?: number;
  setupTotal?: number;
  hasWorkspace?: boolean;
  showArticles?: boolean;
  canCreateArticle: boolean;
  canManageBrand?: boolean;
  articleControls?: ArticleSidebarState | null;
  onSelectHome: () => void;
  onSelectRoom: (room: Newsroom) => void;
  onCreateNewsroom: () => void;
  onSelectArticles: () => void;
  onSelectBrand?: () => void;
  onArticleDocument?: () => void;
  onArticlePublish?: () => void;
  onArticleRestored?: () => Promise<void>;
  onSelectQuestions: () => void;
  onSelectVisibility?: () => void;
  onOpenSources: () => void;
  onOpenBrand: () => void;
  onOpenSetupGuide?: () => void;
  onOpenProfile: () => void;
  onOpenHelp: () => void;
  onLogout: () => void;
  onAcceptInvitation: (room: Newsroom) => void;
}

export default function WorkspaceSidebar({
  username,
  accountName,
  userRole,
  rooms,
  activeRoom,
  activeBrandName,
  activePage,
  sourceCount,
  reviewBadge,
  setupCompleted,
  setupTotal = 3,
  hasWorkspace,
  showArticles = true,
  canCreateArticle,
  canManageBrand,
  articleControls,
  onSelectHome,
  onSelectRoom,
  onCreateNewsroom,
  onSelectArticles,
  onSelectBrand,
  onArticleDocument,
  onArticlePublish,
  onArticleRestored,
  onSelectQuestions,
  onSelectVisibility,
  onOpenSources,
  onOpenBrand,
  onOpenSetupGuide,
  onOpenProfile,
  onOpenHelp,
  onLogout,
  onAcceptInvitation,
}: WorkspaceSidebarProps) {
  const [switcherOpen, setSwitcherOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarMode, setSidebarMode] = useState<SidebarMode>(() => readSidebarMode(username));
  const [hovered, setHovered] = useState(false);
  const [keyboardFocus, setKeyboardFocus] = useState(false);
  const pinned = sidebarIsPinned(sidebarMode, !!articleControls);
  const compact = !pinned;
  const expanded = !compact || hovered || keyboardFocus || switcherOpen;
  const switcherRef = useRef<HTMLDivElement>(null);
  const articleKey = articleControls
    ? `${articleControls.newsroomId ?? "default"}:${articleControls.articleId}`
    : null;

  useEffect(() => {
    setSidebarMode(readSidebarMode(username));
  }, [username]);

  useEffect(() => {
    setHovered(false);
    setKeyboardFocus(false);
    setSwitcherOpen(false);
  }, [articleKey]);

  const currentRoom = activeRoom ?? rooms[0];
  const promptJob = useBackgroundPromptJob(activeRoom?.id);
  const promptJobRunning = isBackgroundPromptRunning(promptJob);
  const promptStatus = promptJob?.phase === "activating" ? "Đang chuẩn bị"
    : promptJob?.phase === "generating" ? "Đang sinh câu hỏi"
    : promptJob?.phase === "deduping" ? "Đang lọc trùng"
    : promptJob?.phase === "needs_review" ? "Cần rà soát"
    : promptJob?.label;
  const PromptStatusIcon = promptJobRunning ? CircleDot : promptJob?.phase === "done" ? Check : CircleAlert;
  const switcherTitle = currentRoom
    ? newsroomDisplayName(
        currentRoom.name,
        activeRoom && currentRoom.id === activeRoom.id ? activeBrandName : undefined,
      )
    : "Tòa soạn";

  useEffect(() => {
    if (!switcherOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (switcherRef.current && !switcherRef.current.contains(event.target as Node)) {
        setSwitcherOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSwitcherOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [switcherOpen]);

  const closeMobile = () => setMobileOpen(false);
  const mobile = useMobileViewport();
  const renderMobile = useDrawerContent(mobileOpen ? true : null);
  const mobileFocus = useMobileDrawerFocus(mobile && mobileOpen, closeMobile);
  const navAction = (fn: () => void) => () => {
    closeMobile();
    fn();
  };

  const inNewsroom = !!activeRoom;
  const inWorkspace = hasWorkspace ?? inNewsroom;
  const effectiveRoleLabel = roleLabels[activeRoom?.role ?? userRole];
  const accountSubtitle = activeRoom ? switcherTitle : effectiveRoleLabel;
  const articleLabel = userRole === "reviewer" ? "Hàng chờ duyệt" : "Bài viết";
  const articlesActive = activePage === "articles" && !articleControls;

  const sidebarContent = (
    <div className="ws-sidebar-inner">
      <div className="ws-sidebar-top">
        <div className="ws-switcher" ref={switcherRef}>
          <button
            type="button"
            className={`ws-switcher-trigger${switcherOpen ? " is-open" : ""}`}
            aria-haspopup="menu"
            aria-expanded={switcherOpen}
            onClick={() => setSwitcherOpen((open) => !open)}
            title={switcherTitle}
          >
            <span className="ws-switcher-icon" aria-hidden="true">
              <Globe2 size={14} />
            </span>
            <span className="ws-switcher-name">{switcherTitle}</span>
            <ChevronDown size={14} className="ws-switcher-caret" aria-hidden="true" />
          </button>

          {switcherOpen && (
            <div className="ws-switcher-menu" role="menu" aria-label="Chuyển tòa soạn">
              {rooms.map((item) => {
                const isCurrent = item.id === activeRoom?.id;
                const label = newsroomDisplayName(
                  item.name,
                  isCurrent ? activeBrandName : undefined,
                );
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="menuitem"
                    className={`ws-switcher-option${isCurrent ? " is-current" : ""}`}
                    onClick={() => {
                      setSwitcherOpen(false);
                      closeMobile();
                      onSelectRoom(item);
                    }}
                  >
                    <span className="ws-switcher-copy">
                      <strong>{label}</strong>
                      <small>{roleLabels[item.role]}</small>
                    </span>
                    {isCurrent && <Check size={14} aria-hidden="true" />}
                  </button>
                );
              })}
              <div className="ws-switcher-sep" role="separator" />
              <button
                type="button"
                role="menuitem"
                className="ws-switcher-option is-create"
                onClick={() => {
                  setSwitcherOpen(false);
                  closeMobile();
                  onCreateNewsroom();
                }}
              >
                <Plus size={14} aria-hidden="true" />
                <span>Tạo tòa soạn mới</span>
              </button>
            </div>
          )}
        </div>
        <div className="ws-sidebar-pinbar">
          <button type="button" className="ws-sidebar-pin" aria-pressed={pinned}
            aria-label={pinned ? "Bỏ ghim thanh điều hướng" : "Ghim thanh điều hướng"}
            title={pinned ? "Bỏ ghim để tự thu gọn khi không dùng" : "Ghim để luôn mở thanh điều hướng"}
            onClick={(event) => {
              const next = pinned ? "collapsed" : "pinned";
              setSidebarMode(next);
              try { localStorage.setItem(sidebarPreferenceKey(username), next); } catch { /* Keep the current session usable if storage is unavailable. */ }
              setHovered(false);
              setSwitcherOpen(false);
              setKeyboardFocus(event.detail === 0);
            }}>
            {pinned ? <PinOff size={15} aria-hidden="true" /> : <Pin size={15} aria-hidden="true" />}
          </button>
        </div>
      </div>

      <nav className="ws-sidebar-nav" aria-label="Điều hướng tòa soạn">
        <button
          type="button"
          className={`ws-nav-item${activePage === "home" || activePage === "newsrooms" ? " is-active" : ""}`}
          aria-current={activePage === "home" || activePage === "newsrooms" ? "page" : undefined}
          onClick={navAction(onSelectHome)}
        >
          <House size={15} aria-hidden="true" />
          <span>Trang chủ</span>
        </button>

        {inWorkspace && (
          <>
            <div className="ws-nav-section">
              <span className="ws-nav-label">Biên tập</span>
              {showArticles && <button
                type="button"
                className={`ws-nav-item${articlesActive ? " is-active" : articleControls ? " is-parent" : ""}`}
                aria-current={articlesActive ? "page" : undefined}
                onClick={navAction(onSelectArticles)}
              >
                <FileText size={15} aria-hidden="true" />
                <span>{articleLabel}</span>
                {!!reviewBadge && reviewBadge > 0 && (
                  <span className="ws-nav-badge">{reviewBadge}</span>
                )}
              </button>}

              <button
                type="button"
                className={`ws-nav-item${activePage === "knowledge" ? " is-active" : ""}`}
                aria-current={activePage === "knowledge" ? "page" : undefined}
                onClick={navAction(onOpenSources)}
              >
                <BookOpen size={15} aria-hidden="true" />
                <span>Kho tri thức</span>
                {sourceCount !== undefined && (
                  <span className="ws-nav-count">{sourceCount}</span>
                )}
              </button>

              {canManageBrand && onSelectBrand && (
                <button
                  type="button"
                  className={`ws-nav-item${activePage === "brand-workflow" ? " is-active" : ""}`}
                  aria-current={activePage === "brand-workflow" ? "page" : undefined}
                  onClick={navAction(onSelectBrand)}
                >
                  <Sparkles size={15} aria-hidden="true" />
                  <span>Thương hiệu</span>
                </button>
              )}

              <button
                type="button"
                className={`ws-nav-item${promptJob ? " ws-nav-questions" : ""}${activePage === "prompt-dedup" ? " is-active" : ""}`}
                aria-current={activePage === "prompt-dedup" ? "page" : undefined}
                aria-label="Câu hỏi khách hàng"
                aria-description={promptJob && (promptJobRunning ? `${promptJob.label} ${promptJob.progress}%` : promptJob.label)}
                onClick={navAction(onSelectQuestions)}
              >
                <MessageSquareText size={15} aria-hidden="true" />
                {promptJob ? (
                  <>
                    <span className="ws-nav-questions-copy">
                      <span className="ws-nav-questions-title">Câu hỏi khách hàng</span>
                      <span className={`ws-nav-job-row is-${promptJob.phase}`}>
                        <span className="ws-nav-job-label">
                          {!promptJobRunning && <PromptStatusIcon size={12} aria-hidden="true" />}
                          {promptStatus}
                        </span>
                        {promptJobRunning && <span className="ws-nav-job-pct">{promptJob.progress}%</span>}
                      </span>
                      {promptJobRunning && (
                        <span className="ws-nav-job-bar" aria-hidden="true">
                          <span style={{ width: `${promptJob.progress}%` }} />
                        </span>
                      )}
                    </span>
                    <PromptStatusIcon size={10} className={`ws-nav-job-indicator is-${promptJob.phase}`} aria-hidden="true" />
                  </>
                ) : <span>Câu hỏi khách hàng</span>}
              </button>

              {canManageBrand && onSelectVisibility && (
                <button
                  type="button"
                  className={`ws-nav-item${activePage === "brand-visibility" ? " is-active" : ""}`}
                  aria-current={activePage === "brand-visibility" ? "page" : undefined}
                  onClick={navAction(onSelectVisibility)}
                >
                  <ChartNoAxesColumnIncreasing size={15} aria-hidden="true" />
                  <span>Đo độ hiện diện</span>
                </button>
              )}
            </div>

            {articleControls && (
              <div className="ws-nav-section ws-nav-section-divided">
                <div className="ws-nav-label-row">
                  <span className="ws-nav-label">Bài đang mở</span>
                  {articleControls.running && (
                    <span className="ws-nav-status" role="status">
                      <Loader2 size={11} className="spin" aria-hidden="true" />
                      Đang viết…
                    </span>
                  )}
                </div>

                {onArticleDocument && (
                  <button
                    type="button"
                    className={`ws-nav-item${articleControls.tab === "document" && !articleControls.editing ? " is-active" : ""}`}
                    aria-current={articleControls.tab === "document" && !articleControls.editing ? "page" : undefined}
                    onClick={navAction(onArticleDocument)}
                  >
                    <FileText size={15} aria-hidden="true" />
                    <span>Nội dung</span>
                  </button>
                )}

                {onArticlePublish && (
                  <button
                    type="button"
                    className={`ws-nav-item${articleControls.tab === "publication" ? " is-active" : ""}`}
                    aria-current={articleControls.tab === "publication" ? "page" : undefined}
                    disabled={!articleControls.canPublishTab}
                    onClick={navAction(onArticlePublish)}
                  >
                    <Send size={15} aria-hidden="true" />
                    <span>Đăng WordPress</span>
                  </button>
                )}
                <ArticleRevisions
                  key={`${articleControls.newsroomId ?? "default"}:${articleControls.articleId}`}
                  articleId={articleControls.articleId}
                  revisionKey={articleControls.revisionKey}
                  canRestore={articleControls.canRestore}
                  onRestored={onArticleRestored}
                />
              </div>
            )}
          </>
        )}
      </nav>

      <div className="ws-sidebar-foot">
        {inNewsroom && canCreateArticle && onOpenSetupGuide && setupCompleted !== undefined && setupCompleted < setupTotal && (
          <button
            type="button"
            className="ws-getting-started"
            title="Mở hướng dẫn khởi đầu"
            onClick={navAction(onOpenSetupGuide)}
          >
            <Sparkles className="ws-gs-icon" size={17} aria-hidden="true" />
            <span className="ws-gs-row">
              <strong>Khởi đầu</strong>
              <span>{setupCompleted}/{setupTotal}</span>
            </span>
            <span className="ws-gs-bar" aria-hidden="true">
              <span style={{ width: `${Math.round((setupCompleted / setupTotal) * 100)}%` }} />
            </span>
          </button>
        )}

        <div className="ws-sidebar-brandbar">
          <button
            type="button"
            className="ws-brand-btn"
            onClick={navAction(onSelectHome)}
            aria-label="Folia, về trang chủ"
          >
            <BrandMark />
            <BrandName />
          </button>
          <div className="ws-sidebar-foot-actions">
            {!mobile && <InvitationNotifications key={username} onAccept={onAcceptInvitation} />}
            <AccountMenu
              username={username}
              accountName={accountName}
              subtitle={accountSubtitle}
              roleLabel={effectiveRoleLabel}
              variant="avatar"
              direction="up"
              showSettings={inNewsroom && activeRoom.role !== "reviewer"}
              onProfile={navAction(onOpenProfile)}
              onSettings={inNewsroom ? navAction(onOpenBrand) : undefined}
              onHelp={navAction(onOpenHelp)}
              onLogout={onLogout}
            />
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <div className="ws-mobile-bar">
        <button
          type="button"
          className="icon-button"
          aria-label="Mở thanh điều hướng"
          aria-expanded={mobileOpen}
          aria-controls="workspace-mobile-navigation"
          onClick={() => setMobileOpen(true)}
        >
          <Menu size={18} aria-hidden="true" />
        </button>
        <button
          type="button"
          className="ws-brand-btn"
          onClick={onSelectHome}
          aria-label="Folia, về trang chủ"
        >
          <BrandMark />
          <BrandName />
        </button>
        {mobile && <InvitationNotifications key={`mobile-${username}`} onAccept={onAcceptInvitation} />}
      </div>

      <aside className="ws-sidebar" aria-label="Thanh điều hướng chính"
        data-compact={compact} data-expanded={expanded}
        onPointerEnter={(event) => { if (event.pointerType !== "touch") setHovered(true); }}
        onPointerLeave={() => setHovered(false)}
        onFocusCapture={(event) => { if (event.target.matches(":focus-visible")) setKeyboardFocus(true); }}
        onBlurCapture={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setKeyboardFocus(false); }}>
        {sidebarContent}
      </aside>

      <div className={`ws-mobile-overlay${mobileOpen ? " is-open" : ""}`} onClick={closeMobile} onMouseDown={event => { if (event.target === event.currentTarget) event.preventDefault(); }} inert={!mobileOpen}>
        <aside
          ref={mobileFocus.panel}
          id="workspace-mobile-navigation"
          className="ws-sidebar ws-sidebar-drawer"
          role="dialog"
          aria-label="Thanh điều hướng di động"
          aria-modal={mobileOpen || undefined}
          onKeyDown={mobileFocus.onKeyDown}
          onClick={(event) => event.stopPropagation()}
        >
          <button
            type="button"
            className="icon-button ws-drawer-close"
            data-drawer-close
            aria-label="Đóng thanh điều hướng"
            onClick={closeMobile}
          >
            <X size={16} aria-hidden="true" />
          </button>
          {renderMobile && sidebarContent}
        </aside>
      </div>
    </>
  );
}
