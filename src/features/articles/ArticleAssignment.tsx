import { useState } from "react";
import { Users } from "lucide-react";
import { api } from "../../api";
import { isRunning, Modal } from "../../components";
import type { Article, ArticleAssignment as Assignment } from "../../types";
import { articleRole, type NewsroomRole } from "../newsrooms/types";

type Member = { username: string; role: NewsroomRole };
const fields = [
  { key: "writer", label: "Người viết" },
  { key: "reviewer", label: "Người duyệt" },
] as const;
const empty: Assignment = { writer: null, reviewer: null };

export default function ArticleAssignment({
  article,
  newsroomId,
  owner,
  connected,
  refresh,
}: {
  article: Article;
  newsroomId: string;
  owner: boolean;
  connected: boolean;
  refresh: () => Promise<void>;
}) {
  const [draft, setDraft] = useState<Assignment | null>(null);
  const [members, setMembers] = useState<Member[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const base = `/newsrooms/${newsroomId}`;
  const assignment = article.assignment ?? empty;
  const canAssign =
    owner &&
    connected &&
    !isRunning(article.status) &&
    article.status !== "published";

  async function open() {
    setDraft({ ...assignment });
    setError("");
    setMembers(null);
    try {
      setMembers(await api<Member[]>(`${base}/members`));
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  if (!owner && !assignment.writer && !assignment.reviewer) return null;
  return (
    <div className="article-assignment">
      {fields.map(
        ({ key, label }) =>
          assignment[key] && (
            <span key={key}>
              {label} <strong>{assignment[key]}</strong>
            </span>
          ),
      )}
      {owner && (
        <button
          className="button button-secondary"
          disabled={!canAssign}
          onClick={() => void open()}
        >
          <Users size={15} />{" "}
          {assignment.writer || assignment.reviewer
            ? "Đổi phân công"
            : "Giao bài"}
        </button>
      )}
      <Modal
        title="Giao bài"
        open={!!draft}
        onOpenChange={(value) => {
          if (!value && !busy) setDraft(null);
        }}
        description="Chọn người phụ trách viết và duyệt bản thảo."
      >
        {draft && (
          <form
            className="form-stack"
            onSubmit={async (event) => {
              event.preventDefault();
              if (busy || !canAssign || !members) return;
              setBusy(true);
              setError("");
              try {
                await api(
                  `${base}/articles/${encodeURIComponent(article.id)}/assignment`,
                  { method: "PUT", body: JSON.stringify(draft) },
                );
                setDraft(null);
                void refresh().catch(() => {});
              } catch (cause) {
                setError((cause as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            {!members && !error && <p role="status">Đang tải thành viên…</p>}
            {members &&
              fields.map(({ key, label }) => {
                const choices = members.filter(
                  (member) => member.role === key || articleRole(member.role) === "owner",
                );
                const previous = draft[key];
                return (
                  <label key={key}>
                    {label}
                    <select
                      value={previous ?? ""}
                      disabled={busy}
                      onChange={(event) =>
                        setDraft({
                          ...draft,
                          [key]: event.target.value || null,
                        })
                      }
                    >
                      <option value="">Chưa phân công</option>
                      {previous &&
                        !choices.some(
                          (member) => member.username === previous,
                        ) && (
                          <option value={previous} disabled>
                            {previous} · Đã đổi vai trò
                          </option>
                        )}
                      {choices.map((member) => (
                        <option
                          key={member.username}
                          value={member.username}
                          disabled={
                            member.username ===
                            draft[key === "writer" ? "reviewer" : "writer"]
                          }
                        >
                          {member.username}
                        </option>
                      ))}
                    </select>
                  </label>
                );
              })}
            {error && (
              <p role="alert" className="error-inline">
                {error}
              </p>
            )}
            {members && (
              <button
                className="button button-primary"
                disabled={
                  busy ||
                  !canAssign ||
                  fields.every(({ key }) => draft[key] === assignment[key])
                }
              >
                Lưu phân công
              </button>
            )}
          </form>
        )}
      </Modal>
    </div>
  );
}
