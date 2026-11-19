import { useEffect, useState } from "react";
import { ArrowUpRight, FileText } from "lucide-react";
import { api } from "../api";
import { dateLabel, isRunning, PageHeading, StatusTag } from "../components";
import type { Article } from "../types";
import { articleRole, type Newsroom } from "../features/newsrooms/types";

type SharedArticle = Pick<
  Article,
  | "id"
  | "title"
  | "status"
  | "updatedAt"
  | "author"
  | "createdBy"
  | "lastEditedBy"
  | "n5SubmissionId"
  | "n5ApprovalId"
>;
type SharedRoom = Newsroom & { articles: SharedArticle[] };

function nextTask(article: SharedArticle, room: Newsroom, username: string) {
  const role = articleRole(room.role);
  const { canPublish } = room;
  const canWrite = role === "writer" || role === "owner";
  const canReview = role === "owner" || (role === "reviewer" && article.createdBy !== username);
  if (isRunning(article.status)) return { label: "Đang xử lý", available: false };
  if (article.status === "review" && article.n5SubmissionId) {
    if (article.n5ApprovalId)
      return { label: "Chuẩn bị xuất bản", available: canPublish };
    return { label: "Duyệt nội dung", available: canReview };
  }
  const label =
    article.status === "rejected"
      ? "Sửa theo góp ý"
      : article.status === "failed"
        ? "Xử lý lỗi"
        : article.status === "review"
          ? "Xem bản thảo và gửi duyệt"
          : "Viết bản thảo";
  return { label, available: canWrite };
}

export default function Collaboration({
  username,
  onChoose,
}: {
  username: string;
  onChoose: (room: Newsroom, articleId?: string) => void;
}) {
  const [rooms, setRooms] = useState<SharedRoom[] | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [onlyMine, setOnlyMine] = useState(false);

  useEffect(() => {
    let active = true;
    void api<SharedRoom[]>("/newsrooms/collaboration")
      .then((result) => {
        if (active) setRooms(result);
      })
      .catch((cause: Error) => {
        if (active) setError(cause.message);
      });
    return () => {
      active = false;
    };
  }, [attempt, username]);

  const allCount =
    rooms?.reduce((count, room) => count + room.articles.length, 0) ?? 0;
  const myCount =
    rooms?.reduce(
      (count, room) =>
        count +
        room.articles.filter((article) => nextTask(article, room, username).available)
          .length,
      0,
    ) ?? 0;
  const visibleRooms = onlyMine
    ? rooms
        ?.map((room) => ({
          ...room,
          articles: room.articles.filter(
            (article) => nextTask(article, room, username).available,
          ),
        }))
        .filter((room) => room.articles.length)
    : rooms;

  return (
    <section className="newsrooms-panel collaboration-panel">
      <PageHeading title="Cộng tác" />
      {rooms && rooms.length > 0 && (
        <div
          className="collaboration-filters"
          role="group"
          aria-label="Lọc bài cộng tác"
        >
          <button
            type="button"
            className="button button-secondary"
            aria-pressed={!onlyMine}
            onClick={() => setOnlyMine(false)}
          >
            Tất cả <span>{allCount}</span>
          </button>
          <button
            type="button"
            className="button button-secondary"
            aria-pressed={onlyMine}
            onClick={() => setOnlyMine(true)}
          >
            Việc của tôi <span>{myCount}</span>
          </button>
        </div>
      )}
      {error ? (
        <div role="alert">
          <p className="error-inline">{error}</p>
          <button
            className="button button-secondary"
            onClick={() => {
              setError("");
              setAttempt(attempt + 1);
            }}
          >
            Thử lại
          </button>
        </div>
      ) : rooms === null ? (
        <p role="status">Đang tải bài viết…</p>
      ) : rooms.length === 0 ? (
        <p className="collaboration-empty">
          Khi bạn được mời vào tòa soạn hoặc thêm thành viên vào tòa soạn của
          mình, bài đang làm sẽ xuất hiện ở đây.
        </p>
      ) : !visibleRooms?.length ? (
        <p className="collaboration-empty">Chưa có bài đang chờ bạn.</p>
      ) : (
        visibleRooms.map((room) => (
          <section
            key={room.id}
            className="collaboration-room"
            aria-label={room.name}
          >
            <div className="newsrooms-heading">
              <h2>
                {room.name} <small>{room.articles.length} bài</small>
              </h2>
              <button className="text-link" onClick={() => onChoose(room)}>
                Mở tòa soạn <ArrowUpRight size={15} />
              </button>
            </div>
            {room.articles.length === 0 ? (
              <p className="collaboration-empty">
                Chưa có bài đang phát triển.
              </p>
            ) : (
              <ul className="collaboration-list">
                {room.articles.map((article) => {
                  const task = nextTask(article, room, username);
                  return (
                    <li key={article.id}>
                      <button
                        className="collaboration-article"
                        onClick={() => onChoose(room, article.id)}
                      >
                        <FileText size={18} aria-hidden="true" />
                        <span className="collaboration-article-name">
                          <strong>{article.title}</strong>
                          <small>
                            {[
                              article.lastEditedBy ? `Chỉnh sửa bởi ${article.lastEditedBy}` :
                                article.createdBy ? `Tạo bởi ${article.createdBy}` : article.author,
                              article.updatedAt &&
                                `Cập nhật ${dateLabel(article.updatedAt)}`,
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </small>
                        </span>
                        <span className="collaboration-task">
                          <strong>{task.label}</strong>
                        </span>
                        <StatusTag status={article.status} />
                        <ArrowUpRight size={15} aria-hidden="true" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        ))
      )}
    </section>
  );
}
