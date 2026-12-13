import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Building2,
  CalendarDays,
  Globe2,
  PanelRightClose,
  History,
  Users,
  X,
} from "lucide-react";
import NewsroomOnboarding from "./NewsroomOnboarding";
import Activity from "./Activity";
import { useDrawerContent, useMobileDrawerFocus, useMobileViewport } from "./useMobileDrawer";
import { ManageNewsroomMembers, NewsroomMembers } from "../newsrooms/members/NewsroomMembers";
import ArticleComposer from "../articles/ArticleComposer";
import { ContentCalendar } from "../articles/ContentCalendar";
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
}) {
  const room =
    rooms?.find((item) => item.id === activeRoomId) ??
    rooms?.[0];
  const [overview, setOverview] = useState<{ id: string; data?: Overview }>();
  const [drawer, setDrawer] = useState<"profile" | "activity" | null>(null);
  const [membersRevision, setMembersRevision] = useState(0);
  const shownDrawer = useDrawerContent(drawer);
  const mobile = useMobileViewport();
  const closeDrawer = () => setDrawer(null);
  const mobileFocus = useMobileDrawerFocus(mobile && drawer !== null, closeDrawer);
  const profileOpen = drawer === "profile";
  const activityOpen = drawer === "activity";
  const brand = overview?.id === room?.id ? overview?.data : undefined;
  const title = room && newsroomDisplayName(room.name, brand?.name);
  const website = newsroomWebsite(brand?.website || room?.name || "");
  const canCreateInSelected = !!room && room.role !== "reviewer";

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
                aria-controls="workspace-home-activity"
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

          <div className={`workspace-home-stage${profileOpen || activityOpen ? " is-drawer-open" : ""}`}>
            <div className="workspace-home-composer-col">
              {canCreateInSelected ? (
                workspace ? (
                  <ArticleComposer
                    key={room.id}
                    data={workspace}
                    connected={workspaceConnected}
                    newsroomId={room.id}
                    embedded
                    onCreated={onArticleCreated}
                    onOpenSources={() => navigate(`newsrooms/${room.id}/knowledge`)}
                    onOpenQuestions={() => navigate(`newsrooms/${room.id}/prompt-dedup`)}
                    onOpenCalendar={() => setDrawer("activity")}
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

            <div className={`workspace-home-drawer-backdrop${drawer ? " is-open" : ""}`}
              aria-hidden="true" onMouseDown={event => event.preventDefault()} onClick={closeDrawer} />
            <div
              ref={element => { mobileFocus.panel.current = element; }}
              role={mobile ? "dialog" : undefined}
              aria-modal={mobile && drawer ? true : undefined}
              aria-label={mobile ? (shownDrawer === "activity" ? "Hoạt động" : "Hồ sơ tòa soạn") : undefined}
              onKeyDown={mobileFocus.onKeyDown}
              className={`workspace-home-drawer${profileOpen || activityOpen ? " is-open" : ""}`}
              inert={!profileOpen && !activityOpen}
            >
              <div className="workspace-home-drawer-toolbar">
                <strong>{shownDrawer === "activity" ? "Hoạt động" : "Hồ sơ tòa soạn"}</strong>
                <button type="button" className="icon-button" data-drawer-close
                  aria-label="Đóng bảng bên phải" onClick={closeDrawer}><X size={18} aria-hidden="true" /></button>
              </div>
              <div className="workspace-home-drawer-inner">
                {shownDrawer === "activity" ? (
                  <>
                    <div id="workspace-home-dossier" hidden />
                    <div id="workspace-home-activity" className="workspace-home-activity-stack">
                      <Activity
                        navigate={navigate}
                        showNewsroomName={(rooms?.length ?? 0) > 1}
                        selectedNewsroomId={room.id}
                        scrollable
                      />
                      {canCreateInSelected && (
                        <aside className="workspace-home-profile is-side workspace-home-calendar"
                          aria-labelledby="workspace-home-calendar-title" tabIndex={0}>
                          <div className="workspace-home-profile-top">
                            <h2 id="workspace-home-calendar-title" className="workspace-home-section-label">
                              <CalendarDays size={15} aria-hidden="true" /> Lịch nội dung
                            </h2>
                          </div>
                          {workspace ? (
                            <ContentCalendar key={room.id} newsroomId={room.id}
                              aiConfigured={workspace.mode === "ai-enabled"}
                              openPrompts={() => navigate(`newsrooms/${room.id}/prompt-dedup`)} />
                          ) : (
                            <p className="content-calendar-note" role="status">
                              {workspaceError ? "Chưa tải được dữ liệu tòa soạn." : "Đang tải dữ liệu tòa soạn…"}
                            </p>
                          )}
                        </aside>
                      )}
                    </div>
                  </>
                ) : <>
                <div id="workspace-home-activity" hidden />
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
