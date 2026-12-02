import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Users } from "lucide-react";
import { api, post } from "../../../api";
import { Modal } from "../../../components";
import type { Newsroom, NewsroomRole } from "../types";

type AssignableRole = Exclude<NewsroomRole, "owner">;
const roleOptions = {
  writer: "Người viết",
  reviewer: "Người duyệt",
  editor_in_chief: "Biên tập trưởng",
} satisfies Record<AssignableRole, string>;
const roleDescriptions: Record<AssignableRole, string> = {
  writer: "Tạo và sửa bản thảo.",
  reviewer: "Duyệt, bình luận và đăng bài.",
  editor_in_chief: "Viết, duyệt và đăng bài.",
};

type Member = {
  username: string;
  role: Newsroom["role"];
  canPublish: boolean;
};

export function ManageNewsroomMembers({
  newsroom,
  className = "button button-secondary",
  disabled = false,
}: {
  newsroom: Newsroom;
  className?: string;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return <>
    <button ref={trigger} type="button" className={className} disabled={disabled} onClick={() => setOpen(true)}>
      <Users size={15} aria-hidden="true" /> <span>Thành viên</span>
    </button>
    <Modal open={open} onOpenChange={setOpen} title="Thành viên tòa soạn" description={newsroom.name}
      onCloseAutoFocus={(event) => { event.preventDefault(); trigger.current?.focus(); }}>
      {open && <NewsroomMembers newsroomId={newsroom.id} />}
    </Modal>
  </>;
}

function NewsroomMembers({ newsroomId }: { newsroomId: string }) {
  const [accountName, setAccountName] = useState("");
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

  async function inviteMember(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const { username } = await post<{ username: string }>(`/newsrooms/${newsroomId}/invitations`, {
        username: accountName,
        role: inviteRole,
      });
      setNotice(`Đã gửi lời mời cho @${username}. Đang chờ xác nhận.`);
      setAccountName("");
      setInviteRole("writer");
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function updateMember(member: Member, role: AssignableRole) {
    if (busy) return;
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

  return (
    <section className="newsroom-members" aria-label="Quản lý thành viên">
      {error && <p className="error-inline" role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <form onSubmit={inviteMember}>
        <label htmlFor={usernameId}>Tên tài khoản</label>
        <div className="newsroom-member-handle">
          <span aria-hidden="true">@</span>
          <input id={usernameId} value={accountName} onChange={(event) => setAccountName(event.target.value.replace(/^@/, ""))}
            aria-describedby={`${usernameId}-hint`} autoComplete="off" autoCapitalize="none" spellCheck={false} required />
        </div>
        <small id={`${usernameId}-hint`}>Dùng tên tài khoản hiển thị sau dấu @ trong Hồ sơ của người được mời.</small>
        <div className="newsroom-invite-actions">
          <label>Vai trò khi tham gia
            <select value={inviteRole} disabled={busy}
              onChange={(event) => setInviteRole(event.target.value as AssignableRole)}>
              {Object.entries(roleOptions).map(([role, label]) => <option key={role} value={role}>{label}</option>)}
            </select>
          </label>
          <small>{roleDescriptions[inviteRole]}</small>
        </div>
        <button className="button button-primary newsroom-send-invitation" disabled={busy || !accountName.trim()}>
          Gửi lời mời
        </button>
      </form>
      {!accountName.trim() && <p className="muted">Nhập tài khoản người nhận để gửi lời mời.</p>}
      {!members && !error && <p role="status">Đang tải thành viên…</p>}
      {members?.map((member) => (
        <div className="newsroom-member-row" key={member.username}>
          <strong>{member.username}</strong>
          {member.role === "owner" ? <span>Chủ tòa soạn</span> : (
            <div>
              <label>Vai trò <select value={member.role} disabled={busy}
                onChange={(event) => void updateMember(member, event.target.value as AssignableRole)}>
                {Object.entries(roleOptions).map(([role, label]) => <option key={role} value={role}>{label}</option>)}
              </select></label>
              {member.canPublish && <small>Được đăng bài</small>}
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
