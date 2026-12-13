import { useEffect, useId, useRef, useState } from "react";
import { Bell, MailOpen, X } from "lucide-react";
import { api, post } from "../../../api";
import { roleLabels } from "../../../auth";
import "./newsroom-members.css";
import type { Newsroom } from "../types";

type Invitation = Pick<Newsroom, "canPublish"> & {
  id: string;
  newsroomName: string;
  invitedBy: string;
  role: Exclude<Newsroom["role"], "owner">;
};

export function InvitationNotifications({
  onAccept,
  prominent = false,
}: {
  onAccept: (room: Newsroom) => void;
  prominent?: boolean;
}) {
  const [invitations, setInvitations] = useState<Invitation[]>();
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);

  function positionPopover() {
    const node = panel.current;
    const box = trigger.current?.getBoundingClientRect();
    if (!node || !box) return;
    const edge = 12, gap = 8;
    const width = Math.min(340, window.innerWidth - 2 * edge);
    const below = window.innerHeight - box.bottom - gap - edge;
    const above = box.top - gap - edge;
    const opensAbove = below < 250 && above > below;
    node.style.width = `${width}px`;
    node.style.left = `${Math.max(edge, Math.min(box.right - width, window.innerWidth - width - edge))}px`;
    node.style.top = opensAbove ? "auto" : `${box.bottom + gap}px`;
    node.style.bottom = opensAbove ? `${window.innerHeight - box.top + gap}px` : "auto";
    node.style.maxHeight = `${Math.min(420, Math.max(80, opensAbove ? above : below))}px`;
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

  async function respond(id: string, decision: "accept" | "decline") {
    if (busy) return;
    setBusy(true);
    setActionError("");
    try {
      const { newsroom } = await post<{ newsroom: Newsroom | null }>(`/newsrooms/invitations/${id}/respond`, { decision });
      setInvitations((items) => items?.filter((item) => item.id !== id));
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

  const count = invitations?.length ?? 0;
  if (prominent) {
    if (loadError) return <p role="alert" className="error-inline">{loadError}</p>;
    if (!count) return null;
    return <section className="invitation-welcome" aria-label="Lời mời cộng tác">
      <h2><MailOpen size={22} aria-hidden="true" /> Bạn có {count} lời mời cộng tác</h2>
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
  return <>
    <button ref={trigger} type="button" className="icon-button newsroom-notification" title="Thông báo"
      aria-label={count ? `Thông báo, ${count} lời mời mới` : "Thông báo"}
      popoverTarget={id} aria-haspopup="dialog" aria-expanded={open}
      onClick={() => setActionError("")}>
      <Bell size={17} aria-hidden="true" />
      {count > 0 && <span aria-hidden="true">{count}</span>}
    </button>
    <div ref={panel} id={id} className="newsroom-notification-popover" popover="auto" role="dialog"
      aria-labelledby={`${id}-title`} onBeforeToggle={event => { if (event.newState === "open") positionPopover(); }}
      onToggle={event => setOpen(event.newState === "open")}>
      <div className="newsroom-notification-head">
        <div><h2 id={`${id}-title`}>Thông báo</h2><p>Lời mời tham gia tòa soạn</p></div>
        <button type="button" className="icon-button" aria-label="Đóng thông báo"
          popoverTarget={id} popoverTargetAction="hide" autoFocus
          onClick={() => trigger.current?.focus({ preventScroll: true })}>
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      {loadError && <p className="error-inline" role="alert">{loadError}</p>}
      {actionError && <p className="error-inline" role="alert">{actionError}</p>}
      {!invitations && !loadError && <p role="status">Đang tải lời mời…</p>}
      {invitations?.length === 0 && !loadError && <div className="invitation-empty"><MailOpen size={28} aria-hidden="true" /><h3>Chưa có lời mời nào.</h3><p>Khi được mời vào tòa soạn, bạn có thể xem vai trò và chấp nhận tại đây.</p></div>}
      {!!invitations?.length && <ul className="newsroom-invitations">
        {invitations.map((invitation) => <li key={invitation.id}>
          <p><strong>{invitation.invitedBy}</strong> mời bạn vào <strong>{invitation.newsroomName}</strong>.</p>
          <p>{roleLabels[invitation.role]}{invitation.canPublish && ", được đăng bài"}</p>
          <div className="newsroom-invite-actions">
            <button type="button" className="button button-primary" disabled={busy}
              onClick={() => void respond(invitation.id, "accept")}>Chấp nhận</button>
            <button type="button" className="button button-secondary" disabled={busy}
              onClick={() => void respond(invitation.id, "decline")}>Từ chối</button>
          </div>
        </li>)}
      </ul>}
    </div>
  </>;
}
