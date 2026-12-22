import { useEffect, useId, useMemo, useRef, useState, type CSSProperties } from "react";
import {
  ArrowUpRight,
  Bell,
  CheckCircle2,
  MailOpen,
  RefreshCw,
  WifiOff,
  X,
} from "lucide-react";
import { api, post } from "../../../api";
import { roleLabels, type Role } from "../../../auth";
import { timeLabel } from "../../../components";
import {
  clearSystemNotices,
  subscribeSystemNotices,
  type SystemNotice,
} from "../../../components/ToastHost";
import { useSlidingIndicator } from "../../../components/useSlidingIndicator";
import type { Article } from "../../../types";
import { actionableArticles } from "../../articles/state";
import "./newsroom-members.css";
import type { Newsroom } from "../types";

type Invitation = Pick<Newsroom, "canPublish"> & {
  id: string;
  newsroomName: string;
  invitedBy: string;
  role: Exclude<Newsroom["role"], "owner">;
};

type PrimaryTab = "newsroom" | "system";
type NewsroomSubTab = "current" | "general";

export function InvitationNotifications({
  onAccept,
  prominent = false,
  articles,
  role,
  newsroomName,
  onOpenArticle,
  onOpenArticles,
  connected = true,
  lastSyncedAt,
  onRetryConnection,
}: {
  onAccept: (room: Newsroom) => void;
  prominent?: boolean;
  articles?: Article[];
  role?: Role;
  newsroomName?: string;
  onOpenArticle?: (articleId: string) => void;
  onOpenArticles?: () => void;
  connected?: boolean;
  lastSyncedAt?: string;
  onRetryConnection?: () => void;
}) {
  const [invitations, setInvitations] = useState<Invitation[]>();
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [primaryTab, setPrimaryTab] = useState<PrimaryTab>("newsroom");
  const [newsroomSubTab, setNewsroomSubTab] = useState<NewsroomSubTab>(
    newsroomName ? "current" : "general",
  );
  const [systemNotices, setSystemNotices] = useState<SystemNotice[]>([]);
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);

  const articleAlerts = useMemo(
    () => actionableArticles(articles ?? [], role),
    [articles, role],
  );

  useEffect(() => subscribeSystemNotices(setSystemNotices), []);

  useEffect(() => {
    if (!newsroomName && newsroomSubTab === "current") {
      setNewsroomSubTab("general");
    }
  }, [newsroomName, newsroomSubTab]);

  const primaryIndicator = useSlidingIndicator<HTMLDivElement>(
    "button.is-active",
    [primaryTab, open],
  );
  const subIndicator = useSlidingIndicator<HTMLDivElement>(
    "button.is-active",
    [newsroomSubTab, primaryTab, open, newsroomName],
  );

  function positionPopover() {
    const node = panel.current;
    const box = trigger.current?.getBoundingClientRect();
    if (!node || !box) return;
    const edge = 12, gap = 10;
    const width = Math.min(360, window.innerWidth - 2 * edge);
    const below = window.innerHeight - box.bottom - gap - edge;
    const above = box.top - gap - edge;
    const opensAbove = below < 260 && above > below;
    const left = Math.max(edge, Math.min(box.right - width, window.innerWidth - width - edge));
    const caretX = Math.max(20, Math.min(width - 20, box.left + box.width / 2 - left));
    node.dataset.placement = opensAbove ? "above" : "below";
    node.style.width = `${width}px`;
    node.style.left = `${left}px`;
    node.style.top = opensAbove ? "auto" : `${box.bottom + gap}px`;
    node.style.bottom = opensAbove ? `${window.innerHeight - box.top + gap}px` : "auto";
    node.style.setProperty("--notif-caret-x", `${caretX}px`);
    node.style.transformOrigin = `${caretX}px ${opensAbove ? "100%" : "0%"}`;
    node.style.setProperty(
      "--notif-max-h",
      `${Math.min(460, Math.max(120, opensAbove ? above : below))}px`,
    );
  }

  useEffect(() => {
    if (!open) return;
    window.addEventListener("resize", positionPopover);
    window.addEventListener("scroll", positionPopover, true);
    return () => {
      window.removeEventListener("resize", positionPopover);
      window.removeEventListener("scroll", positionPopover, true);
    };
  }, [open]);

  useEffect(() => {
    if (busy) return;
    let active = true;
    let loading = false;
    async function load() {
      if (loading || document.hidden) return;
      loading = true;
      try {
        const pending = await api<Invitation[]>("/newsrooms/invitations");
        if (active) {
          setInvitations(pending);
          setLoadError("");
        }
      } catch (error) {
        if (active) setLoadError((error as Error).message);
      } finally {
        loading = false;
      }
    }
    void load();
    const timer = window.setInterval(load, 15000);
    window.addEventListener("focus", load);
    return () => {
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", load);
    };
  }, [busy, open]);

  async function respond(inviteId: string, decision: "accept" | "decline") {
    if (busy) return;
    setBusy(true);
    setActionError("");
    try {
      const { newsroom } = await post<{ newsroom: Newsroom | null }>(
        `/newsrooms/invitations/${inviteId}/respond`,
        { decision },
      );
      setInvitations((items) => items?.filter((item) => item.id !== inviteId));
      if (newsroom) {
        panel.current?.hidePopover();
        onAccept(newsroom);
      }
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const invitationCount = invitations?.length ?? 0;
  const articleCount = articleAlerts.length;
  const newsroomTotalCount = invitationCount + articleCount;
  const systemBadgeCount = (connected ? 0 : 1) + (loadError ? 1 : 0);
  const totalCount = newsroomTotalCount + systemBadgeCount;

  if (prominent) {
    if (loadError) return <p role="alert" className="error-inline">{loadError}</p>;
    if (!invitationCount) return null;
    return <section className="invitation-welcome" aria-label="Lời mời cộng tác">
      <h2><MailOpen size={22} aria-hidden="true" /> Bạn có {invitationCount} lời mời cộng tác</h2>
      {invitations?.map(item => <div className="invitation-offer" key={item.id}>
        <h3>{item.newsroomName}</h3>
        <p>@{item.invitedBy} mời bạn tham gia với vai trò <strong>{roleLabels[item.role]}</strong>.</p>
        <div className="newsroom-invite-actions">
          <button type="button" className="button button-primary" disabled={busy}
            onClick={() => void respond(item.id, "accept")}>Chấp nhận và vào tòa soạn</button>
          <button type="button" className="button button-secondary" disabled={busy}
            onClick={() => void respond(item.id, "decline")}>Từ chối</button>
        </div>
      </div>)}
      {actionError && <p className="error-inline" role="alert">{actionError}</p>}
    </section>;
  }

  const labelParts: string[] = [];
  if (invitationCount > 0) labelParts.push(`${invitationCount} lời mời mới`);
  if (articleCount > 0) labelParts.push(`${articleCount} bài cần xử lý`);
  if (!connected) labelParts.push("mất kết nối máy chủ");
  const triggerLabel = labelParts.length ? `Thông báo, ${labelParts.join(", ")}` : "Thông báo";
  const badgeText = totalCount > 99 ? "99+" : String(totalCount);

  function selectDefaultTabs() {
    if (!connected && newsroomTotalCount === 0) {
      setPrimaryTab("system");
      return;
    }
    setPrimaryTab("newsroom");
    if (invitationCount > 0 && (!newsroomName || articleCount === 0)) {
      setNewsroomSubTab("general");
    } else if (newsroomName) {
      setNewsroomSubTab("current");
    } else {
      setNewsroomSubTab("general");
    }
  }

  const effectiveSubTab: NewsroomSubTab = newsroomName ? newsroomSubTab : "general";

  return <>
    <button
      ref={trigger}
      type="button"
      className={`icon-button newsroom-notification${!connected ? " is-offline" : ""}`}
      title="Thông báo"
      aria-label={triggerLabel}
      popoverTarget={id}
      aria-haspopup="dialog"
      aria-expanded={open}
      onClick={() => {
        setActionError("");
        if (!open) selectDefaultTabs();
      }}
    >
      <Bell size={17} aria-hidden="true" />
      {totalCount > 0 && <span className="newsroom-notification-badge" aria-hidden="true">{badgeText}</span>}
    </button>
    <div
      ref={panel}
      id={id}
      className="newsroom-notification-popover"
      popover="auto"
      role="dialog"
      aria-label="Thông báo"
      onBeforeToggle={(event) => {
        if (event.newState === "open") positionPopover();
      }}
      onToggle={(event) => setOpen(event.newState === "open")}
    >
      <div className="newsroom-notification-surface">
        <div className="newsroom-notification-scroll">
          {primaryTab === "newsroom" ? (
            effectiveSubTab === "current" ? (
              articleCount > 0 ? (
                <div className="notif-section">
                  <div className="notif-section-head">
                    <span>
                      {role === "reviewer"
                        ? `Hàng chờ duyệt (${articleCount})`
                        : `Bài cần xử lý (${articleCount})`}
                    </span>
                    {onOpenArticles && (
                      <button
                        type="button"
                        className="notif-section-link"
                        onClick={() => {
                          panel.current?.hidePopover();
                          onOpenArticles();
                        }}
                      >
                        Xem tất cả
                      </button>
                    )}
                  </div>
                  <ul className="notif-article-list">
                    {articleAlerts.map((item, index) => (
                      <li
                        key={item.article.id}
                        className="notif-stagger"
                        style={{ "--i": Math.min(index, 7) } as CSSProperties}
                      >
                        <button
                          type="button"
                          className="notif-article-item"
                          onClick={() => {
                            panel.current?.hidePopover();
                            onOpenArticle?.(item.article.id);
                          }}
                        >
                          <span className="notif-article-copy">
                            <span className={`notif-article-badge is-${item.tone}`}>
                              <span className="notif-article-dot" aria-hidden="true" />
                              {item.label}
                            </span>
                            <strong className="notif-article-title">{item.article.title}</strong>
                            <small className="notif-article-reason">{item.reason}</small>
                          </span>
                          <ArrowUpRight size={14} className="notif-article-arrow" aria-hidden="true" />
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <div className="invitation-empty">
                  <CheckCircle2 size={24} aria-hidden="true" />
                  <h3>Không có bài cần xử lý.</h3>
                  <p>Mọi bài viết trong {newsroomName} đang ở trạng thái ổn định.</p>
                </div>
              )
            ) : (
              <>
                {loadError && <p className="error-inline notif-error" role="alert">{loadError}</p>}
                {actionError && <p className="error-inline notif-error" role="alert">{actionError}</p>}
                {!invitations && !loadError && (
                  <p className="notif-loading" role="status">Đang tải lời mời…</p>
                )}
                {!!invitations?.length ? (
                  <div className="notif-section">
                    <div className="notif-section-head">
                      <span>Lời mời tham gia ({invitationCount})</span>
                    </div>
                    <ul className="newsroom-invitations">
                      {invitations.map((invitation, index) => (
                        <li
                          key={invitation.id}
                          className="notif-stagger"
                          style={{ "--i": Math.min(index, 6) } as CSSProperties}
                        >
                          <p>
                            <strong>{invitation.invitedBy}</strong> mời bạn vào{" "}
                            <strong>{invitation.newsroomName}</strong>.
                          </p>
                          <p>
                            {roleLabels[invitation.role]}
                            {invitation.role === "reviewer" && invitation.canPublish && ", được đăng bài"}
                          </p>
                          <div className="newsroom-invite-actions">
                            <button
                              type="button"
                              className="button button-primary"
                              disabled={busy}
                              onClick={() => void respond(invitation.id, "accept")}
                            >
                              Chấp nhận
                            </button>
                            <button
                              type="button"
                              className="button button-secondary"
                              disabled={busy}
                              onClick={() => void respond(invitation.id, "decline")}
                            >
                              Từ chối
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : invitations && !loadError ? (
                  <div className="invitation-empty">
                    <MailOpen size={24} aria-hidden="true" />
                    <h3>Chưa có thông báo chung.</h3>
                    <p>Lời mời tham gia tòa soạn khác sẽ hiển thị tại đây.</p>
                  </div>
                ) : null}
              </>
            )
          ) : (
            <div className="notif-system-pane">
              {!connected ? (
                <div className="notif-system-card is-warn" role="alert">
                  <div className="notif-system-card-head">
                    <WifiOff size={15} aria-hidden="true" />
                    <strong>Mất kết nối máy chủ</strong>
                  </div>
                  <p>
                    Dữ liệu lần tải gần nhất
                    {lastSyncedAt ? ` lúc ${timeLabel(lastSyncedAt)}` : ""}; các thao tác ghi cần kết nối.
                  </p>
                  {onRetryConnection && (
                    <button
                      type="button"
                      className="button button-secondary notif-system-retry"
                      onClick={() => onRetryConnection()}
                    >
                      <RefreshCw size={13} aria-hidden="true" />
                      <span>Thử kết nối lại</span>
                    </button>
                  )}
                </div>
              ) : (
                <div className="notif-system-card is-ok">
                  <div className="notif-system-card-head">
                    <CheckCircle2 size={15} aria-hidden="true" />
                    <strong>Kết nối máy chủ ổn định</strong>
                  </div>
                  {lastSyncedAt && (
                    <p>Đồng bộ gần nhất lúc {timeLabel(lastSyncedAt)}.</p>
                  )}
                </div>
              )}

              {systemNotices.length > 0 && (
                <div className="notif-section is-divided">
                  <div className="notif-section-head">
                    <span>Nhật ký gần đây ({systemNotices.length})</span>
                    <button
                      type="button"
                      className="notif-section-link"
                      onClick={() => clearSystemNotices()}
                    >
                      Xóa
                    </button>
                  </div>
                  <ul className="notif-system-list">
                    {systemNotices.map((notice) => (
                      <li key={notice.id} className={`notif-system-item is-${notice.tone}`}>
                        <span className="notif-article-dot" aria-hidden="true" />
                        <div className="notif-system-item-copy">
                          <p>{notice.message}</p>
                          <time dateTime={notice.at}>{timeLabel(notice.at)}</time>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="newsroom-notification-dock">
          {primaryTab === "newsroom" && newsroomName && (
            <div className="notif-subbar">
              <div
                ref={subIndicator.containerRef}
                className={`notif-subtabs${subIndicator.visible ? " has-sliding-indicator" : ""}`}
                role="tablist"
                aria-label="Phạm vi tòa soạn"
              >
                {subIndicator.visible && (
                  <span
                    className="notif-sub-indicator"
                    data-animated={subIndicator.animated ? "true" : "false"}
                    style={subIndicator.style}
                    aria-hidden="true"
                  />
                )}
                <button
                  type="button"
                  role="tab"
                  aria-selected={effectiveSubTab === "current"}
                  className={effectiveSubTab === "current" ? "is-active" : undefined}
                  onClick={() => setNewsroomSubTab("current")}
                >
                  <span className="notif-subtab-label">{newsroomName}</span>
                  {articleCount > 0 && (
                    <span className="notif-tab-count">{articleCount}</span>
                  )}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={effectiveSubTab === "general"}
                  className={effectiveSubTab === "general" ? "is-active" : undefined}
                  onClick={() => setNewsroomSubTab("general")}
                >
                  <span>Chung</span>
                  {invitationCount > 0 && (
                    <span className="notif-tab-count">{invitationCount}</span>
                  )}
                </button>
              </div>
            </div>
          )}

          <div className="newsroom-notification-head">
            <div
              ref={primaryIndicator.containerRef}
              className={`home-activity-scope notif-primary-tabs${primaryIndicator.visible ? " has-sliding-indicator" : ""}`}
              role="tablist"
              aria-label="Phân loại thông báo"
            >
              {primaryIndicator.visible && (
                <span
                  className="sliding-indicator"
                  data-animated={primaryIndicator.animated ? "true" : "false"}
                  style={primaryIndicator.style}
                  aria-hidden="true"
                />
              )}
              <button
                type="button"
                role="tab"
                aria-selected={primaryTab === "newsroom"}
                className={primaryTab === "newsroom" ? "is-active" : undefined}
                onClick={() => setPrimaryTab("newsroom")}
              >
                <span>Tòa soạn</span>
                {newsroomTotalCount > 0 && (
                  <span className="notif-tab-count">{newsroomTotalCount}</span>
                )}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={primaryTab === "system"}
                className={primaryTab === "system" ? "is-active" : undefined}
                onClick={() => setPrimaryTab("system")}
              >
                <span>Hệ thống</span>
                {systemBadgeCount > 0 && (
                  <span className="notif-tab-count is-warn">{systemBadgeCount}</span>
                )}
              </button>
            </div>
            <button
              type="button"
              className="icon-button newsroom-notification-close"
              aria-label="Đóng thông báo"
              popoverTarget={id}
              popoverTargetAction="hide"
              autoFocus
              onClick={() => trigger.current?.focus({ preventScroll: true })}
            >
              <X size={15} aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </div>
  </>;
}
