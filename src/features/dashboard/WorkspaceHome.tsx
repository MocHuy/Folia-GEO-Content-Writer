import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Building2,
  CalendarDays,
  Globe2,
  History,
  PanelRightClose,
  Users,
  X,
} from "lucide-react";
import NewsroomOnboarding from "./NewsroomOnboarding";
import Activity from "./Activity";
import { useDrawerContent, useMobileDrawerFocus, useMobileViewport } from "./useMobileDrawer";
import { useSlidingIndicator } from "../../components/useSlidingIndicator";
import { ManageNewsroomMembers, NewsroomMembers } from "../newsrooms/members/NewsroomMembers";
import ArticleComposer from "../articles/ArticleComposer";
import { ContentCalendar } from "../articles/ContentCalendar";
import CalendarTopicPage from "../articles/CalendarTopicPage";
import type { Newsroom } from "../newsrooms/types";
import type { Article, Brand, Workspace } from "../../types";
import { api } from "../../api";
import { newsroomDisplayName, newsroomWebsite } from "../../app/newsroomIdentity";

type Overview = Pick<
  Brand,
  "name" | "description" | "tagline" | "audience" | "voice" | "forbidden" | "products"
> & {
  website?: string;
  articleCount?: number;
  sourceCount?: number;
};

function greetingForHour(hour: number) {
  if (hour < 12) return "Chào buổi sáng";
  if (hour < 18) return "Chào buổi chiều";
  return "Chào buổi tối";
}

function vietnameseTodayLabel(now: Date) {
  const days = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];
  return `${days[now.getDay()]}, ${now.getDate()} tháng ${now.getMonth() + 1}, ${now.getFullYear()}`;
}

export default function WorkspaceHome({
  username,
  accountName,
  rooms,
  activeRoomId,
  workspace,
  workspaceError,
  workspaceConnected,
  onArticleCreated,
  loadError,
  creating = false,
  onCreatingChange,
  onChoose,
  onRetry,
  navigate,
  initialCalendarId,
  onProfileOpenChange,
  calendarCount = 0,
  runningCalendarCount = 0,
  onOpenCalendarList,
}: {
  username?: string;
  accountName?: string;
  rooms?: Newsroom[];
  activeRoomId?: string | null;
  workspace: Workspace | null;
  workspaceError?: string;
  workspaceConnected: boolean;
  onArticleCreated: (article: Article) => void;
  loadError?: string;
  creating?: boolean;
  onCreatingChange?: (creating: boolean) => void;
  onChoose?: (room: Newsroom) => void;
  onRetry: () => void;
  navigate: (hash: string) => void;
  initialCalendarId?: string;
  onProfileOpenChange?: (open: boolean) => void;
  calendarCount?: number;
  runningCalendarCount?: number;
  onOpenCalendarList?: () => void;
}) {
  const room =
    rooms?.find((item) => item.id === activeRoomId) ??
    rooms?.[0];
  const [overview, setOverview] = useState<{ id: string; data?: Overview }>();
  const [drawer, setDrawer] = useState<"suggestions" | "profile" | "activity" | "calendar" | null>(() => initialCalendarId ? "calendar" : null);
  const [leftDrawerInner, setLeftDrawerInner] = useState<HTMLDivElement | null>(null);
  const [calendarView, setCalendarView] = useState<{ roomId: string; planId: string; reviewing: boolean }>();
  const activeCalendar = calendarView?.roomId === room?.id ? calendarView : undefined;
  const returnToCalendar = () => setCalendarView(view => view && { ...view, reviewing: false });
  const [membersRevision, setMembersRevision] = useState(0);
  const rightDrawer = drawer === "suggestions" ? null : drawer;
  const shownDrawer = useDrawerContent(rightDrawer);
  const mobile = useMobileViewport();
  const closeDrawer = () => { returnToCalendar(); setDrawer(null); };
  const rightMobileFocus = useMobileDrawerFocus(mobile && rightDrawer !== null, closeDrawer);
  const leftMobileFocus = useMobileDrawerFocus(mobile && drawer === "suggestions", closeDrawer);
  const suggestionsOpen = drawer === "suggestions";
  const profileOpen = drawer === "profile";
  const activityOpen = drawer === "activity" || drawer === "calendar";
  const anyDrawerOpen = suggestionsOpen || profileOpen || activityOpen;
  const activityTabIndicator = useSlidingIndicator<HTMLDivElement>(
    "button.is-active",
    [shownDrawer, activityOpen, room?.id],
  );
  const activityControls = (!!room && room.role !== "reviewer") && (
    <div
      ref={activityTabIndicator.containerRef}
      className={`home-activity-scope${activityTabIndicator.visible ? " has-sliding-indicator" : ""}`}
      role="group"
      aria-label="Nội dung bảng bên phải"
    >
      {activityTabIndicator.visible && (
        <span
          className="sliding-indicator"
          data-animated={activityTabIndicator.animated ? "true" : "false"}
          style={activityTabIndicator.style}
          aria-hidden="true"
        />
      )}
      <button type="button" className={shownDrawer === "activity" ? "is-active" : undefined}
        aria-pressed={shownDrawer === "activity"} onClick={() => { returnToCalendar(); setDrawer("activity"); }}>Tất cả</button>
      <button type="button" className={shownDrawer === "calendar" ? "is-active" : undefined}
        aria-pressed={shownDrawer === "calendar"} onClick={() => setDrawer("calendar")}>Lịch nội dung</button>
    </div>
  );
  const brand = overview?.id === room?.id ? overview?.data : undefined;
  const title = room && newsroomDisplayName(room.name, brand?.name);
  const website = newsroomWebsite(brand?.website || room?.name || "");
  const canCreateInSelected = !!room && room.role !== "reviewer";

  useEffect(() => {
    onProfileOpenChange?.(profileOpen);
  }, [profileOpen, onProfileOpenChange]);

  useEffect(() => {
    if (!room) return;
    const controller = new AbortController();
    const id = room.id;
    api<Overview>(`/newsrooms/${id}/overview`, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setOverview({ id, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setOverview({ id });
      });
    return () => controller.abort();
  }, [room?.id]);

  const stopCreating = () => {
    if (onCreatingChange) onCreatingChange(false);
    else navigate("home");
  };

  const openRoom = (target: Newsroom) => {
    if (onChoose) onChoose(target);
    else navigate(`newsrooms/${target.id}`);
  };

  const now = new Date();
  const displayName = accountName || (username
    ? username.charAt(0).toUpperCase() + username.slice(1)
    : "");

  return (
    <div className="workspace-home">
      <h1 className="sr-only">Trang chủ</h1>
      {creating && rooms && !loadError ? (
        <NewsroomOnboarding
          displayName={displayName}
          isFirstTime={rooms.length === 0}
          onCancel={rooms.length > 0 ? stopCreating : undefined}
          onCreated={openRoom}
          navigate={navigate}
        />
      ) : room ? (
        <>
          <header className="workspace-home-greeting is-compact">
            <div className="workspace-home-greeting-left">
              <p className="workspace-home-hello">
                {greetingForHour(now.getHours())}
                {displayName ? `, ${displayName}` : ""}
              </p>
              <p className="workspace-home-date">{vietnameseTodayLabel(now)}</p>
            </div>
            <div className="workspace-home-header-actions">
              <button
                type="button"
                className={`workspace-home-header-action${activityOpen ? " is-open" : ""}`}
                aria-expanded={activityOpen}
                aria-controls="workspace-home-updates"
                onClick={() => setDrawer(activityOpen ? null : "activity")}
              >
                {activityOpen ? <PanelRightClose size={14} aria-hidden="true" /> : <History size={14} aria-hidden="true" />}
                <span>Hoạt động</span>
              </button>
              <button
                type="button"
                className={`workspace-home-header-action${profileOpen ? " is-open" : ""}`}
                aria-expanded={profileOpen}
                aria-controls="workspace-home-dossier"
                onClick={() => setDrawer(profileOpen ? null : "profile")}
              >
                {profileOpen ? (
                  <PanelRightClose size={14} aria-hidden="true" />
                ) : (
                  <Building2 size={14} aria-hidden="true" />
                )}
                <span>{profileOpen ? "Thu gọn hồ sơ" : "Hồ sơ tòa soạn"}</span>
              </button>
            </div>
          </header>

          <div className={`workspace-home-stage${anyDrawerOpen ? " is-drawer-open" : ""}`}>
            <div
              ref={(element) => { leftMobileFocus.panel.current = element; }}
              role={mobile ? "dialog" : undefined}
              aria-modal={mobile && suggestionsOpen ? true : undefined}
              aria-label={mobile ? "Gợi ý chủ đề" : undefined}
              onKeyDown={leftMobileFocus.onKeyDown}
              className={`workspace-home-drawer is-left${suggestionsOpen ? " is-open" : ""}`}
              inert={!suggestionsOpen}
            >
              <div className="workspace-home-drawer-toolbar">
                <strong>Gợi ý chủ đề</strong>
                <button
                  type="button"
                  className="icon-button"
                  data-drawer-close
                  aria-label="Đóng gợi ý chủ đề"
                  onClick={closeDrawer}
                >
                  <X size={18} aria-hidden="true" />
                </button>
              </div>
              <div ref={setLeftDrawerInner} className="workspace-home-drawer-inner" />
            </div>

            <div className="workspace-home-composer-col">
              <div className="workspace-home-writing">
              {canCreateInSelected ? (
                workspace ? (
                  <ArticleComposer
                    key={room.id}
                    data={workspace}
                    connected={workspaceConnected}
                    newsroomId={room.id}
                    embedded
                    displayName={displayName}
                    role={room.role}
                    activeDrawer={drawer}
                    brandVoice={brand?.voice}
                    brandAudience={brand?.audience}
                    sourceCount={brand?.sourceCount ?? workspace.sourceMembershipCount ?? workspace.sources.length}
                    calendarCount={calendarCount}
                    runningCalendarCount={runningCalendarCount}
                    suggestionsOpen={suggestionsOpen}
                    suggestionsPortal={leftDrawerInner}
                    onToggleSuggestions={() => setDrawer(suggestionsOpen ? null : "suggestions")}
                    onCloseSuggestions={closeDrawer}
                    mobileViewport={mobile}
                    onCreated={onArticleCreated}
                    onOpenArticle={(articleId) => navigate(`newsrooms/${room.id}/articles/${articleId}`)}
                    onOpenCalendarList={onOpenCalendarList}
                    onOpenSources={() => navigate(`newsrooms/${room.id}/knowledge`)}
                    onOpenQuestions={() => navigate(`newsrooms/${room.id}/prompt-dedup`)}
                    onOpenCalendar={() => setDrawer("calendar")}
                  />
                ) : (
                  <div className="workspace-home-composer-loading" role="status">
                    {workspaceError ? `Chưa tải được tòa soạn. ${workspaceError}` : `Đang tải khung tạo bài viết cho ${title}…`}
                  </div>
                )
              ) : (
                <section className="workspace-home-reviewer-card">
                  <h3>Chế độ duyệt bài</h3>
                  <p>
                    {workspace?.articles.length
                      ? `Mở danh sách bài viết để xem và duyệt bản thảo trong ${title}.`
                      : `Khi có bản thảo trong ${title}, bạn có thể mở danh sách để xem và duyệt bài.`}
                  </p>
                  {!!workspace?.articles.length && <button
                    type="button"
                    className="button button-primary"
                    onClick={() => navigate(`newsrooms/${room.id}`)}
                  >
                    Mở danh sách bài viết <ArrowRight size={15} aria-hidden="true" />
                  </button>}
                </section>
              )}
              </div>
            </div>

            <div className={`workspace-home-drawer-backdrop${drawer ? " is-open" : ""}`}
              aria-hidden="true" onMouseDown={event => event.preventDefault()} onClick={closeDrawer} />
            <div
              ref={element => { rightMobileFocus.panel.current = element; }}
              role={mobile ? "dialog" : undefined}
              aria-modal={mobile && rightDrawer ? true : undefined}
              aria-label={mobile ? (shownDrawer === "profile" ? "Hồ sơ tòa soạn" : "Hoạt động") : undefined}
              onKeyDown={rightMobileFocus.onKeyDown}
              className={`workspace-home-drawer${profileOpen || activityOpen ? " is-open" : ""}${shownDrawer === "calendar" ? " is-calendar" : ""}`}
              inert={!profileOpen && !activityOpen}
            >
              <div className="workspace-home-drawer-toolbar">
                <strong>{shownDrawer === "profile" ? "Hồ sơ tòa soạn" : "Hoạt động"}</strong>
                <button type="button" className="icon-button" data-drawer-close
                  aria-label="Đóng bảng bên phải" onClick={closeDrawer}><X size={18} aria-hidden="true" /></button>
              </div>
              <div className="workspace-home-drawer-inner">
                {shownDrawer === "activity" || shownDrawer === "calendar" ? (
                  <>
                    <div id="workspace-home-dossier" hidden />
                    <div id="workspace-home-updates" className="workspace-home-updates">
                    {shownDrawer === "activity" ? (
                      <Activity navigate={navigate} showNewsroomName={(rooms?.length ?? 0) > 1}
                        selectedNewsroomId={room.id} scrollable controls={activityControls} />
                    ) : <aside id="workspace-home-calendar" className="workspace-home-profile is-side workspace-home-calendar"
                      aria-labelledby="workspace-home-calendar-title">
                      <div className="workspace-home-profile-top">
                        <h2 id="workspace-home-calendar-title" className="workspace-home-section-label">
                          <CalendarDays size={15} aria-hidden="true" /> Lịch nội dung
                        </h2>
                        {activityControls}
                      </div>
                      {workspace ? (activeCalendar?.reviewing ? (
                        <CalendarTopicPage key={`${room.id}:${activeCalendar.planId}`} compact
                          planId={activeCalendar.planId} newsroomId={room.id} canEdit={canCreateInSelected}
                          aiConfigured={workspace.mode === "ai-enabled"} connected={workspaceConnected}
                          onCancel={returnToCalendar} onOpenArticle={id => navigate(`newsrooms/${room.id}/articles/${id}`)}
                          onStarted={onOpenCalendarList} />
                      ) : (
                        <ContentCalendar key={room.id} newsroomId={room.id} initialPlanId={activeCalendar?.planId ?? initialCalendarId}
                          aiConfigured={workspace.mode === "ai-enabled"}
                          onCancel={closeDrawer}
                          onReview={id => setCalendarView({ roomId: room.id, planId: id, reviewing: true })}
                          openPrompts={() => navigate(`newsrooms/${room.id}/prompt-dedup`)} />
                      )) : (
                        <p className="content-calendar-note" role="status">
                          {workspaceError ? "Chưa tải được dữ liệu tòa soạn." : "Đang tải dữ liệu tòa soạn…"}
                        </p>
                      )}
                    </aside>}
                    </div>
                  </>
                ) : <>
                <div id="workspace-home-updates" hidden />
                <aside
                  id="workspace-home-dossier"
                  className="workspace-home-profile is-side"
                  aria-labelledby="workspace-home-profile-title"
                  tabIndex={profileOpen ? 0 : -1}
                >
                  <div className="workspace-home-masthead">
                    <h2 id="workspace-home-profile-title">{title}</h2>
                    {((brand?.name && brand.name !== title) || website || brand) && (
                      <div className="workspace-home-brand">
                        {brand?.name && brand.name !== title && !newsroomWebsite(brand.name) && (
                          <span>{brand.name}</span>
                        )}
                        {website && (
                          <a
                            href={website.href}
                            target="_blank"
                            rel="noreferrer"
                            tabIndex={profileOpen ? 0 : -1}
                          >
                            <Globe2 size={13} aria-hidden="true" /> {website.hostname}{" "}
                            <ArrowUpRight size={12} aria-hidden="true" />
                          </a>
                        )}
                        {brand && (
                          <span className="workspace-home-counts">
                            {brand.articleCount ?? 0} bài viết, {brand.sourceCount ?? 0} nguồn
                          </span>
                        )}
                      </div>
                    )}
                    {brand?.tagline && (
                      <p className="workspace-home-tagline">{brand.tagline}</p>
                    )}
                    {brand?.description && (
                      <p className="workspace-home-description">{brand.description}</p>
                    )}
                    {(brand?.audience?.trim() || brand?.voice?.trim()) && (
                      <dl className="newsroom-profile-meta">
                        {brand.audience?.trim() && (
                          <div>
                            <dt>Khách hàng mục tiêu</dt>
                            <dd>{brand.audience}</dd>
                          </div>
                        )}
                        {brand.voice?.trim() && (
                          <div>
                            <dt>Giọng văn</dt>
                            <dd>{brand.voice}</dd>
                          </div>
                        )}
                      </dl>
                    )}
                    {!brand && overview?.id === room.id && (
                      <p className="workspace-home-description">
                        Chưa tải được hồ sơ thương hiệu.
                      </p>
                    )}
                  </div>
                </aside>
                {shownDrawer === "profile" && room.role === "owner" && (
                  <aside className="workspace-home-profile is-side workspace-home-members"
                    aria-labelledby="workspace-home-members-title" tabIndex={0}>
                    <div className="workspace-home-profile-top">
                      <h2 className="workspace-home-section-label" id="workspace-home-members-title">
                        <Users size={15} aria-hidden="true" /> Thành viên
                      </h2>
                      <ManageNewsroomMembers key={room.id} newsroom={room} label="Mời thành viên"
                        className="workspace-home-manage-btn workspace-home-invite"
                        onClosed={() => setMembersRevision((version) => version + 1)} />
                    </div>
                    <NewsroomMembers key={`${room.id}:${membersRevision}`} newsroomId={room.id} inline />
                  </aside>
                )}
                </>}
              </div>
            </div>
          </div>
        </>
      ) : loadError ? (
        <section className="workspace-welcome" role="alert">
          <p>{loadError}</p>
          <button className="button button-secondary" onClick={onRetry}>
            Thử lại
          </button>
        </section>
      ) : !rooms ? (
        <p className="workspace-welcome-copy" role="status">
          Đang tải tòa soạn của bạn…
        </p>
      ) : (
        <NewsroomOnboarding
          displayName={displayName}
          isFirstTime
          onCreated={openRoom}
          navigate={navigate}
        />
      )}
    </div>
  );
}
