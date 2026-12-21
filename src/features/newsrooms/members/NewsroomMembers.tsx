import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Check, ChevronDown, CircleAlert, Clock3, Loader2, Users, X } from "lucide-react";
import { api, post } from "../../../api";
import { notifyToast } from "../../../components/ToastHost";
import { Modal } from "../../../components";
import type { Newsroom, NewsroomRole } from "../types";

type AssignableRole = Exclude<NewsroomRole, "owner">;
const roleOptions = {
  writer: "Người viết",
  reviewer: "Người duyệt",
  editor_in_chief: "Biên tập trưởng",
} satisfies Record<AssignableRole, string>;

function MemberPermissions({ role, disabled, onChange, memberName }: {
  role: AssignableRole;
  disabled: boolean;
  onChange: (role: AssignableRole) => void;
  memberName?: string;
}) {
  const canWrite = role !== "reviewer";
  const canReview = role !== "writer";
  const hintId = useId();

  return <fieldset className="member-permissions" disabled={disabled} aria-describedby={hintId}>
    <legend className={memberName ? "sr-only" : undefined}>
      {memberName ? `Quyền của @${memberName}` : "Quyền khi tham gia"}
    </legend>
    <div className="member-permission-options">
      <label className="member-permission-option" data-selected={canWrite || undefined}>
        <input type="checkbox" checked={canWrite} disabled={!canReview}
          onChange={event => onChange(event.target.checked ? "editor_in_chief" : "reviewer")} />
        <span><strong>Viết bài</strong><small>Tạo và sửa bản thảo</small></span>
      </label>
      <label className="member-permission-option" data-selected={canReview || undefined}>
        <input type="checkbox" checked={canReview} disabled={!canWrite}
          onChange={event => onChange(event.target.checked ? "editor_in_chief" : "writer")} />
        <span><strong>Duyệt bài</strong><small>Duyệt, bình luận và đăng bài</small></span>
      </label>
    </div>
    <p id={hintId} className="member-permission-summary" aria-live="polite">
      Vai trò <strong>{roleOptions[role]}</strong>. {role === "editor_in_chief"
        ? "Có cả quyền viết và duyệt bài." : "Chọn thêm quyền còn lại để thành biên tập trưởng."}
    </p>
  </fieldset>;
}

type Recipient = {
  username: string;
  email: string;
  status: "unchecked" | "checking" | "found" | "missing" | "invalid" | "error";
  error: string;
};
const recipientStatus: Record<Recipient["status"], string> = {
  unchecked: "Chưa kiểm tra", checking: "Đang kiểm tra…", found: "Đã có tài khoản",
  missing: "Chưa có tài khoản", invalid: "Mã không hợp lệ", error: "Lỗi kiểm tra",
};

type Member = {
  username: string;
  displayName?: string;
  accountCode?: string;
  role: Newsroom["role"];
  canPublish: boolean;
};

export function ManageNewsroomMembers({
  newsroom,
  className = "button button-secondary",
  disabled = false,
  label = "Thành viên",
  onClosed,
}: {
  newsroom: Newsroom;
  className?: string;
  disabled?: boolean;
  label?: string;
  onClosed?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return <>
    <button ref={trigger} type="button" className={className} disabled={disabled} aria-haspopup="dialog" onClick={() => setOpen(true)}>
      <Users size={15} aria-hidden="true" /> <span>{label}</span>
    </button>
    <Modal open={open} onOpenChange={(next) => {
      setOpen(next);
      if (!next && open) onClosed?.();
    }} title="Thành viên tòa soạn" description={newsroom.name}
      onCloseAutoFocus={(event) => { event.preventDefault(); trigger.current?.focus(); }}>
      {open && <NewsroomMembers newsroomId={newsroom.id} />}
    </Modal>
  </>;
}

export function NewsroomMembers({ newsroomId, inline = false }: { newsroomId: string; inline?: boolean }) {
  const [accountName, setAccountName] = useState("");
  const [recipients, setRecipients] = useState<Recipient[]>([]);
  const [checking, setChecking] = useState(false);
  const checkRequest = useRef<AbortController | null>(null);
  const [inviteRole, setInviteRole] = useState<AssignableRole>("writer");
  const [members, setMembers] = useState<Member[]>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const usernameId = useId();
  const path = `/newsrooms/${newsroomId}/members`;

  useEffect(() => {
    const request = new AbortController();
    api<Member[]>(path, { signal: request.signal }).then((items) => {
      if (!request.signal.aborted) setMembers(items);
    }).catch((cause: Error) => {
      if (!request.signal.aborted) setError(cause.message);
    });
    return () => request.abort();
  }, [path]);

  useEffect(() => () => checkRequest.current?.abort(), []);

  function addRecipients(value: string) {
    const usernames = value.split(/[\s,;]+/).filter(Boolean).map(name => name.replace(/^@/, ""));
    const combined = [...recipients];
    for (const username of usernames) {
      if (combined.some(item => item.username.toLowerCase() === username.toLowerCase())) continue;
      // Invitations also accept existing handles created under the old rules.
      const valid = /^[a-zA-Z0-9_.-]{1,32}$/.test(username);
      combined.push({ username, email: "", status: valid ? "unchecked" : "invalid",
        error: valid ? "" : "Nhập tên tài khoản không dấu, không có khoảng trắng. Tài khoản mới chỉ dùng a-z, A-Z, 0-9, . và _, tối đa 30 ký tự; không bắt đầu/kết thúc bằng . hoặc có hai dấu . liên tiếp." });
    }
    setRecipients(combined);
    setAccountName("");
    setNotice("");
    return combined;
  }

  function updateRecipient(username: string, changes: Partial<Recipient>) {
    setRecipients(current => current.map(item => item.username === username ? { ...item, ...changes } : item));
  }

  async function checkRecipients() {
    if (busy || checking) return;
    const candidates = addRecipients(accountName);
    const controller = new AbortController();
    checkRequest.current = controller;
    setChecking(true);
    setError("");
    try {
      for (const recipient of candidates) {
        if (recipient.status === "invalid") continue;
        updateRecipient(recipient.username, { status: "checking", error: "" });
        const deadline = window.setTimeout(() => controller.abort(), 10000);
        try {
          const result = await api<{ available: boolean }>("/auth/check", {
            method: "POST", body: JSON.stringify({ username: recipient.username, purpose: "invite" }), signal: controller.signal,
          });
          if (typeof result.available !== "boolean") throw new Error("Kết quả kiểm tra không hợp lệ.");
          updateRecipient(recipient.username, { status: result.available ? "missing" : "found" });
        } catch (cause) {
          updateRecipient(recipient.username, { status: "error", error: controller.signal.aborted
            ? "Máy chủ phản hồi chậm. Nhấn Kiểm tra để thử lại."
            : (cause as Error).message });
          if (controller.signal.aborted) break;
        } finally {
          window.clearTimeout(deadline);
        }
      }
    } finally {
      setChecking(false);
    }
  }

  async function inviteMembers(event: FormEvent) {
    event.preventDefault();
    if (busy || checking || !ready || accountName.trim()) return;
    setError("");
    setNotice("");
    setBusy(true);
    let sent = 0;
    try {
      for (const recipient of recipients) {
        updateRecipient(recipient.username, { error: "" });
        try {
          await post(`/newsrooms/${newsroomId}/invitations`, {
            username: recipient.username,
            email: recipient.status === "missing" ? recipient.email.trim() : undefined,
            role: inviteRole,
          });
          sent += 1;
          notifyToast({
            message: `Đã gửi lời mời cộng tác đến @${recipient.username}.`,
            tone: "ok",
          });
          setRecipients(current => current.filter(item => item.username !== recipient.username));
        } catch (cause) {
          updateRecipient(recipient.username, { error: (cause as Error).message });
        }
      }
      if (sent) setNotice(`Đã gửi ${sent} lời mời. Người nhận sẽ xuất hiện trong danh sách sau khi chấp nhận.`);
    } finally {
      setBusy(false);
    }
  }

  async function updateMember(member: Member, role: AssignableRole) {
    if (busy || checking) return;
    setError("");
    setBusy(true);
    try {
      await api(`${path}/${encodeURIComponent(member.username)}`, {
        method: "PUT",
        body: JSON.stringify({ role }),
      });
      setMembers(await api<Member[]>(path));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const locked = busy || checking;
  const ready = recipients.length > 0 && recipients.every(item => item.status === "found"
    || (item.status === "missing" && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(item.email.trim())));
  const needsEmail = recipients.some(item => item.status === "missing" && !item.email.trim());

  const inviteForm = (
      <form onSubmit={inviteMembers}>
        <label htmlFor={usernameId}>Tên tài khoản</label>
        <div className="member-add-row">
          <div className="newsroom-member-handle">
            <span aria-hidden="true">@</span>
            <input id={usernameId} value={accountName} disabled={locked} placeholder="MocHuy"
              onChange={event => {
                const value = event.target.value;
                if (/[\s,;]/.test(value)) addRecipients(value);
                else setAccountName(value.replace(/^@/, ""));
              }}
              onKeyDown={event => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  if (accountName.trim()) addRecipients(accountName);
                  else void checkRecipients();
                }
              }}
              onPaste={event => {
                const value = event.clipboardData.getData("text");
                if (/[\s,;]/.test(value.trim())) {
                  event.preventDefault();
                  addRecipients(`${accountName} ${value}`);
                }
              }}
              aria-describedby={`${usernameId}-hint`} autoComplete="off" autoCapitalize="none" spellCheck={false} />
          </div>
          <button type="button" className="button button-secondary" disabled={locked || (!accountName.trim() && !recipients.length)}
            onClick={() => void checkRecipients()}>
            {checking && <Loader2 size={15} className="spin" aria-hidden="true" />}
            {checking ? "Đang kiểm tra…" : "Kiểm tra"}
          </button>
        </div>
        <small id={`${usernameId}-hint`} className="member-add-hint">Nhấn Enter để thêm mã. Có thể dán nhiều mã cách nhau bằng dấu phẩy hoặc xuống dòng.</small>
        {!!recipients.length && <>
          <ul className="member-recipient-list" aria-label="Người nhận lời mời" aria-busy={checking}>
            {recipients.map(recipient => <li key={recipient.username}>
              <div className="member-recipient-heading">
                <strong>@{recipient.username}</strong>
                <span className={`member-recipient-status is-${recipient.status}`}>
                  {recipient.status === "found" ? <Check size={14} aria-hidden="true" />
                    : recipient.status === "checking" ? <Loader2 size={14} className="spin" aria-hidden="true" />
                    : recipient.status === "missing" || recipient.status === "unchecked" ? <Clock3 size={14} aria-hidden="true" />
                    : <CircleAlert size={14} aria-hidden="true" />}
                  {recipientStatus[recipient.status]}
                </span>
                <button type="button" className="icon-button" disabled={locked} aria-label={`Bỏ @${recipient.username}`}
                  onClick={() => setRecipients(current => current.filter(item => item.username !== recipient.username))}>
                  <X size={15} aria-hidden="true" />
                </button>
              </div>
              {recipient.status === "missing" && <div className="invitation-email">
                <label htmlFor={`${usernameId}-${recipient.username}`}>Email nhận lời mời cho @{recipient.username}</label>
                <input id={`${usernameId}-${recipient.username}`} type="email" value={recipient.email} maxLength={254}
                  required disabled={locked} autoComplete="off" placeholder="Email người nhận"
                  onChange={event => updateRecipient(recipient.username, { email: event.target.value, error: "" })} />
              </div>}
              {recipient.error && <p className="error-inline" role="alert">{recipient.error}</p>}
            </li>)}
          </ul>
          <MemberPermissions role={inviteRole} disabled={locked} onChange={setInviteRole} />
          <div className="member-send-row">
            <span className="member-add-hint" role="status">{busy ? "Đang gửi lời mời…" : accountName.trim()
              ? "Kiểm tra mã vừa nhập trước khi gửi." : ready ? `${recipients.length} người nhận đã sẵn sàng`
                : needsEmail ? "Bổ sung email cho mã chưa có tài khoản." : "Kiểm tra tất cả mã trước khi gửi."}</span>
            <button className="button button-primary newsroom-send-invitation" disabled={locked || !ready || !!accountName.trim()}>
              {busy ? "Đang gửi…" : "Gửi lời mời"}
            </button>
          </div>
        </>}
      </form>
  );
  return (
    <section className={`newsroom-members${inline ? " is-inline" : ""}`} aria-label="Quản lý thành viên">
      {error && <p className="error-inline" role="alert">{error}</p>}
      {notice && <p className="member-invite-notice" role="status"><Check size={16} aria-hidden="true" />{notice}</p>}
      {!inline && inviteForm}
      <div className="member-list-heading">
        <h3>Thành viên đã tham gia</h3>
        {members && <span>{members.length} người</span>}
      </div>
      {!members && !error && <p role="status">Đang tải thành viên…</p>}
      {members?.map(member => (
        <div className="newsroom-member-row" key={member.username}>
          <span className="member-avatar" aria-hidden="true">{(member.displayName || member.username).trim().slice(0, 1).toUpperCase()}</span>
          <div className="newsroom-member-identity">
            <strong>{member.displayName || member.username}</strong>
            <small>@{member.accountCode || member.username}</small>
          </div>
          {member.role === "owner" ? <span className="member-owner-label">Chủ tòa soạn</span> : inline ? (
            <span className="member-inline-role">{roleOptions[member.role]}</span>
          ) : (
            <details className="member-access-menu">
              <summary data-plain aria-label={`Quyền của @${member.username}`}>
                {roleOptions[member.role]}<ChevronDown size={14} aria-hidden="true" />
              </summary>
              <MemberPermissions role={member.role} disabled={locked} memberName={member.username}
                onChange={role => void updateMember(member, role)} />
            </details>
          )}
        </div>
      ))}
    </section>
  );
}
