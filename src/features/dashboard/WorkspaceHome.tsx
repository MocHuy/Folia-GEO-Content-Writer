import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Building2,
  Globe2,
  PanelRightClose,
  Settings2,
  SlidersHorizontal,
} from "lucide-react";
import NewsroomOnboarding from "./NewsroomOnboarding";
import Activity from "./Activity";
import { ManageNewsroomMembers } from "../newsrooms/members/NewsroomMembers";
import ArticleComposer from "../articles/ArticleComposer";
import type { Newsroom } from "../newsrooms/types";
import type { Brand, Workspace } from "../../types";
import { api } from "../../api";
import { roleLabels } from "../../auth";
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
  rooms,
  activeRoomId,
  loadError,
  creating = false,
  onCreatingChange,
  onChoose,
  onOpenCalendar,
  onOpenWordPress,
  onRetry,
  navigate,
}: {
  username?: string;
  rooms?: Newsroom[];
  activeRoomId?: string | null;
  loadError?: string;
  creating?: boolean;
  onCreatingChange?: (creating: boolean) => void;
  onChoose?: (room: Newsroom) => void;
  onOpenCalendar?: (room: Newsroom) => void;
  onOpenWordPress?: (room: Newsroom) => void;
  onRetry: () => void;
  navigate: (hash: string) => void;
}) {
  const room =
    rooms?.find((item) => item.id === activeRoomId) ??
    rooms?.[0];
  const [overview, setOverview] = useState<{ id: string; data?: Overview }>();
  const [roomWorkspace, setRoomWorkspace] = useState<{ id: string; data?: Workspace }>();
  const [profileOpen, setProfileOpen] = useState(false);
  const brand = overview?.id === room?.id ? overview?.data : undefined;
  const activeWorkspace = roomWorkspace?.id === room?.id ? roomWorkspace?.data : undefined;
  const title = room && newsroomDisplayName(room.name, brand?.name);
  const website = newsroomWebsite(brand?.website || room?.name || "");
  const canEditBrand = !!room && room.role !== "reviewer";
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
    api<Workspace>("/workspace", {
      signal: controller.signal,
      headers: { "X-Folio-Newsroom": id },
    })
      .then((data) => {
        if (!controller.signal.aborted) setRoomWorkspace({ id, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setRoomWorkspace({ id });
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
  const displayName = username
    ? username.charAt(0).toUpperCase() + username.slice(1)
    : "";

  return (
    <div className="workspace-home">
      <h1 className="sr-only">Trang chủ</h1>
      {creating && rooms && !loadError ? (
        <NewsroomOnboarding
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
            <button
              type="button"
              className={`workspace-home-dossier-toggle${profileOpen ? " is-open" : ""}`}
              aria-expanded={profileOpen}
              aria-controls="workspace-home-dossier"
              onClick={() => setProfileOpen((open) => !open)}
            >
              {profileOpen ? (
                <PanelRightClose size={14} aria-hidden="true" />
              ) : (
                <Building2 size={14} aria-hidden="true" />
              )}
              <span>{profileOpen ? "Thu gọn hồ sơ" : "Hồ sơ tòa soạn"}</span>
            </button>
          </header>

          <div className={`workspace-home-stage${profileOpen ? " is-drawer-open" : ""}`}>
            <div className="workspace-home-composer-col">
              {canCreateInSelected ? (
                activeWorkspace ? (
                  <ArticleComposer
                    key={room.id}
                    data={activeWorkspace}
                    connected={true}
                    newsroomId={room.id}
                    embedded
                    onCreated={(article) => navigate(`newsrooms/${room.id}/articles/${article.id}`)}
                    onOpenSources={() => navigate(`newsrooms/${room.id}/knowledge`)}
                    onOpenQuestions={() => navigate(`newsrooms/${room.id}/prompt-dedup`)}
                    onOpenCalendar={onOpenCalendar ? () => onOpenCalendar(room) : undefined}
                    onOpenWordPress={onOpenWordPress ? () => onOpenWordPress(room) : undefined}
                  />
                ) : (
                  <div className="workspace-home-composer-loading" role="status">
                    Đang tải khung tạo bài viết cho {title}…
                  </div>
                )
              ) : (
                <section className="workspace-home-reviewer-card">
                  <h3>Chế độ duyệt bài</h3>
                  <p>
                    Tài khoản của bạn đang có quyền duyệt bài trong {title}. Mở danh sách bài viết để xem và duyệt bản thảo.
                  </p>
                  <button
                    type="button"
                    className="button button-primary"
                    onClick={() => navigate(`newsrooms/${room.id}`)}
                  >
                    Mở danh sách bài viết <ArrowRight size={15} aria-hidden="true" />
                  </button>
                </section>
              )}
            </div>

            <div
              className={`workspace-home-drawer${profileOpen ? " is-open" : ""}`}
              aria-hidden={!profileOpen}
            >
              <div className="workspace-home-drawer-inner">
                <aside
                  id="workspace-home-dossier"
                  className="workspace-home-profile is-side"
                  aria-labelledby="workspace-home-profile-title"
                >
                  <div className="workspace-home-profile-top">
                    <span className="workspace-home-section-label">Hồ sơ tòa soạn</span>
                    <div className="workspace-home-profile-top-right">
                      <span className="workspace-home-role">
                        {room.role === "writer" ? "Cộng tác viên" : roleLabels[room.role]}
                      </span>
                      <button
                        type="button"
                        className="workspace-home-profile-close"
                        aria-label="Thu gọn hồ sơ tòa soạn"
                        title="Thu gọn"
                        tabIndex={profileOpen ? 0 : -1}
                        onClick={() => setProfileOpen(false)}
                      >
                        <PanelRightClose size={14} aria-hidden="true" />
                      </button>
                    </div>
                  </div>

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
                            {brand.articleCount ?? 0} bài viết · {brand.sourceCount ?? 0} nguồn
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

                  {(canEditBrand || room.role === "owner") && (
                    <div className="workspace-home-manage-bar" aria-label="Quản lý tòa soạn">
                      {canEditBrand && (
                        <button
                          type="button"
                          className="workspace-home-manage-btn"
                          tabIndex={profileOpen ? 0 : -1}
                          onClick={() => navigate(`newsrooms/${room.id}/brand`)}
                        >
                          <SlidersHorizontal size={14} aria-hidden="true" />
                          <span>Hồ sơ thương hiệu</span>
                        </button>
                      )}
                      {room.role === "owner" && (
                        <ManageNewsroomMembers
                          newsroom={room}
                          className="workspace-home-manage-btn"
                        />
                      )}
                      {canEditBrand && (
                        <button
                          type="button"
                          className="workspace-home-manage-btn"
                          tabIndex={profileOpen ? 0 : -1}
                          onClick={() => {
                            if (onOpenWordPress) onOpenWordPress(room);
                            else navigate(`newsrooms/${room.id}/brand`);
                          }}
                        >
                          <Settings2 size={14} aria-hidden="true" />
                          <span>Cài đặt xuất bản</span>
                        </button>
                      )}
                    </div>
                  )}
                </aside>

                <Activity
                  navigate={navigate}
                  showNewsroomName={(rooms?.length ?? 0) > 1}
                  selectedNewsroomId={room.id}
                />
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
          isFirstTime
          onCreated={openRoom}
          navigate={navigate}
        />
      )}
    </div>
  );
}
