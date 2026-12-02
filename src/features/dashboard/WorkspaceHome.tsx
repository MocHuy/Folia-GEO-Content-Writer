import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  FilePlus2,
  Globe2,
  MessageSquareText,
  MoreVertical,
  Pencil,
  Plus,
  Settings2,
  SlidersHorizontal,
} from "lucide-react";
import Activity from "./Activity";
import NewsroomOnboarding from "./NewsroomOnboarding";
import { ManageNewsroomMembers } from "../newsrooms/members/NewsroomMembers";
import type { Newsroom } from "../newsrooms/types";
import type { Brand } from "../../types";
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

function shortRoleBadge(role: Newsroom["role"]) {
  if (role === "owner") return "Của bạn";
  if (role === "writer") return "Cộng tác";
  return roleLabels[role];
}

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
  onOpenWordPress?: (room: Newsroom) => void;
  onRetry: () => void;
  navigate: (hash: string) => void;
}) {
  const [selectedId, setSelectedId] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const room =
    rooms?.find((item) => item.id === selectedId) ??
    rooms?.find((item) => item.id === activeRoomId) ??
    rooms?.[0];
  const [overview, setOverview] = useState<{ id: string; data?: Overview }>();
  const brand = overview?.id === room?.id ? overview?.data : undefined;
  const title = room && newsroomDisplayName(room.name, brand?.name);
  const website = newsroomWebsite(brand?.website || room?.name || "");
  const canEditBrand = !!room && room.role !== "reviewer";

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

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  const startCreating = () => {
    setMenuOpen(false);
    if (onCreatingChange) onCreatingChange(true);
    else navigate("newsrooms/new");
  };

  const stopCreating = () => {
    if (onCreatingChange) onCreatingChange(false);
    else navigate("home");
  };

  const openRoom = (target: Newsroom) => {
    if (onChoose) onChoose(target);
    else navigate(`newsrooms/${target.id}`);
  };

  const hasIdentityDetails = !!(brand?.voice?.trim() || brand?.audience?.trim() || brand?.forbidden?.trim());
  const now = new Date();
  const displayName = username
    ? username.charAt(0).toUpperCase() + username.slice(1)
    : "";
  const canCreateInSelected = !!room && room.role !== "reviewer";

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
          <header className="workspace-home-greeting">
            <p className="workspace-home-date">{vietnameseTodayLabel(now)}</p>
            <h2 className="workspace-home-hello">
              {greetingForHour(now.getHours())}
              {displayName ? `, ${displayName}` : ""}
            </h2>
          </header>

          <div className="workspace-home-grid">
            <div className="workspace-home-main-col">
              <section
                className="workspace-home-profile"
                aria-labelledby="workspace-home-profile-title"
              >
            <div className="workspace-home-dossier-bar">
              {rooms && rooms.length > 1 ? (
                <div className="workspace-home-switcher" role="tablist" aria-label="Chuyển tòa soạn">
                  {rooms.map((item) => {
                    const selected = item.id === room.id;
                    const label = newsroomDisplayName(item.name, selected ? brand?.name : undefined);
                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="tab"
                        aria-selected={selected}
                        className={`workspace-home-switch-tab${selected ? " is-active" : ""}`}
                        onClick={() => setSelectedId(item.id)}
                      >
                        <span>{label}</span>
                        <small>{shortRoleBadge(item.role)}</small>
                      </button>
                    );
                  })}
                  <button
                    type="button"
                    className="workspace-home-switch-add"
                    onClick={startCreating}
                    title="Tạo tòa soạn mới"
                  >
                    <Plus size={13} aria-hidden="true" />
                    <span>Mới</span>
                  </button>
                </div>
              ) : (
                <div className="workspace-home-dossier-meta">
                  <span className="workspace-home-role">
                    {room.role === "writer" ? "Cộng tác viên" : roleLabels[room.role]}
                  </span>
                  {brand && (
                    <span className="workspace-home-counts">
                      {brand.articleCount ?? 0} bài viết · {brand.sourceCount ?? 0} nguồn
                    </span>
                  )}
                </div>
              )}

              <div className="workspace-home-menu" ref={menuRef}>
                <button
                  type="button"
                  className="workspace-home-menu-trigger"
                  aria-label="Tùy chọn tòa soạn"
                  aria-haspopup="menu"
                  aria-expanded={menuOpen}
                  title="Tùy chọn tòa soạn"
                  onClick={() => setMenuOpen((open) => !open)}
                >
                  <MoreVertical size={17} aria-hidden="true" />
                </button>
                {menuOpen && (
                  <div className="workspace-home-menu-popover" role="menu">
                    {canEditBrand && (
                      <button
                        type="button"
                        role="menuitem"
                        className="workspace-home-menu-item"
                        onClick={() => {
                          setMenuOpen(false);
                          navigate(`newsrooms/${room.id}/brand`);
                        }}
                      >
                        <Pencil size={14} aria-hidden="true" />
                        <span>Chỉnh sửa hồ sơ thương hiệu</span>
                      </button>
                    )}
                    <button
                      type="button"
                      role="menuitem"
                      className="workspace-home-menu-item"
                      onClick={startCreating}
                    >
                      <Plus size={14} aria-hidden="true" />
                      <span>Tạo tòa soạn mới</span>
                    </button>
                  </div>
                )}
              </div>
            </div>

            <div className="workspace-home-masthead">
              <h2 id="workspace-home-profile-title">{title}</h2>
              {((brand?.name && brand.name !== title) || website || (rooms && rooms.length > 1 && brand)) && (
                <div className="workspace-home-brand">
                  {brand?.name && brand.name !== title && !newsroomWebsite(brand.name) && <span>{brand.name}</span>}
                  {website && (
                    <a href={website.href} target="_blank" rel="noreferrer">
                      <Globe2 size={14} aria-hidden="true" /> {website.hostname}{" "}
                      <ArrowUpRight size={12} aria-hidden="true" />
                    </a>
                  )}
                  {rooms && rooms.length > 1 && brand && (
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

            {hasIdentityDetails && (
              <dl className="workspace-home-identity" aria-label="Hồ sơ thương hiệu">
                {brand?.voice?.trim() && (
                  <div>
                    <dt>Giọng văn</dt>
                    <dd>{brand.voice}</dd>
                  </div>
                )}
                {brand?.audience?.trim() && (
                  <div>
                    <dt>Độc giả mục tiêu</dt>
                    <dd>{brand.audience}</dd>
                  </div>
                )}
                {brand?.forbidden?.trim() && (
                  <div className="is-wide">
                    <dt>Tránh dùng</dt>
                    <dd>{brand.forbidden}</dd>
                  </div>
                )}
              </dl>
            )}

            {!!brand?.products?.length && (
              <div className="workspace-home-products-block">
                <h3 className="workspace-home-section-label">Sản phẩm và dịch vụ</h3>
                <ul
                  className="workspace-home-products"
                  aria-label="Sản phẩm và dịch vụ"
                >
                  {brand.products.slice(0, 4).map((product, index) => (
                    <li key={`${product.name}-${index}`}>
                      <strong>{product.name}</strong>
                      {product.detail && <span>{product.detail}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {(canEditBrand || room.role === "owner") && (
              <div className="workspace-home-manage-bar" aria-label="Quản lý tòa soạn">
                {canEditBrand && (
                  <button
                    type="button"
                    className="workspace-home-manage-btn"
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
          </section>

              {canCreateInSelected && (
                <div className="workspace-home-shortcuts" aria-label="Thao tác nhanh">
                  <button
                    type="button"
                    className="workspace-home-shortcut"
                    onClick={() => navigate(`newsrooms/${room.id}/articles/new`)}
                  >
                    <span className="workspace-home-shortcut-icon" aria-hidden="true">
                      <FilePlus2 size={16} />
                    </span>
                    <span className="workspace-home-shortcut-copy">
                      <strong>Viết bài mới</strong>
                      <small>Tạo bản thảo mới cho {title}</small>
                    </span>
                    <ArrowRight size={15} className="workspace-home-shortcut-arrow" aria-hidden="true" />
                  </button>

                  <button
                    type="button"
                    className="workspace-home-shortcut"
                    onClick={() => navigate(`newsrooms/${room.id}/prompt-dedup`)}
                  >
                    <span className="workspace-home-shortcut-icon" aria-hidden="true">
                      <MessageSquareText size={16} />
                    </span>
                    <span className="workspace-home-shortcut-copy">
                      <strong>Tạo câu hỏi khách hàng</strong>
                      <small>Tìm chủ đề khách hay hỏi AI để lên ý tưởng bài</small>
                    </span>
                    <ArrowRight size={15} className="workspace-home-shortcut-arrow" aria-hidden="true" />
                  </button>
                </div>
              )}
            </div>

          <Activity
            navigate={navigate}
            showNewsroomName={(rooms?.length ?? 0) > 1}
            selectedNewsroomId={room.id}
          />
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
