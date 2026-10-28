import { useState } from "react";
import {
  ArrowDownToLine,
  ArrowUpRight,
  CircleCheck,
  Filter,
} from "lucide-react";
import type { Article } from "../types";
import { PageHeading, dateLabel, timeLabel } from "../components";

export default function Activity({
  articles,
  openArticle,
}: {
  articles: Article[];
  openArticle: (id: string) => void;
}) {
  const [filter, setFilter] = useState("all");
  const events = articles
    .flatMap((article) => article.trace.map((event) => ({ ...event, article })))
    .sort((a, b) => b.at.localeCompare(a.at))
    .filter((event) => filter === "all" || event.kind === filter);
  const groups = [...new Set(events.map((event) => event.article.id))].map(
    (id) => ({
      article: articles.find((article) => article.id === id)!,
      events: events.filter((event) => event.article.id === id),
    }),
  );
  function download() {
    const blob = new Blob(
      [
        events
          .map(({ article, ...event }) =>
            JSON.stringify({
              ...event,
              articleId: article.id,
              title: article.title,
            }),
          )
          .join("\n"),
      ],
      { type: "application/x-ndjson" },
    );
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "folio-trace.jsonl";
    link.click();
    URL.revokeObjectURL(link.href);
  }
  return (
    <>
      <PageHeading title="Nhật ký hoạt động" />
      <div className="activity-summary">
        <span className="live-dot" />
        <span>{events.length} sự kiện đã lưu</span>
        <label>
          <Filter size={14} />
          <select
            aria-label="Lọc loại sự kiện"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="all">Tất cả hoạt động</option>
            <option value="approval">Quyết định duyệt</option>
            <option value="warning">Yêu cầu chỉnh sửa</option>
            <option value="info">Các bước workflow</option>
          </select>
        </label>
        <button className="button button-secondary" onClick={download}>
          <ArrowDownToLine size={15} />
          Xuất JSONL
        </button>
      </div>
      <section className="activity-feed">
        {groups.map((group, index) => (
          <details
            className="activity-group"
            key={group.article.id}
            open={index === 0 || filter !== "all"}
          >
            <summary>
              <span>
                <strong>{group.article.title}</strong>
                <small>
                  {group.events.length} sự kiện · Cập nhật{" "}
                  {dateLabel(group.events[0].at)} lúc{" "}
                  {timeLabel(group.events[0].at)}
                </small>
              </span>
              <span className="activity-expand">+</span>
            </summary>
            {group.events.map((event) => (
              <div key={event.id} className="activity-item">
                <div className="activity-time">
                  <span>{dateLabel(event.at)}</span>
                  <strong>{timeLabel(event.at)}</strong>
                </div>
                <div className={`activity-icon activity-${event.kind}`}>
                  <CircleCheck size={17} strokeWidth={1.4} />
                </div>
                <div className="activity-content">
                  <div>
                    <span className="event-node">{event.node}</span>
                    <button onClick={() => openArticle(event.article.id)}>
                      {event.article.title}
                      <ArrowUpRight size={13} />
                    </button>
                  </div>
                  <p>{event.message}</p>
                  <span className="trace-id">
                    MÃ BÀI / {event.article.id.slice(0, 8)} · SỰ KIỆN /{" "}
                    {event.id.slice(0, 8)}
                  </span>
                </div>
              </div>
            ))}
          </details>
        ))}
        {!events.length && (
          <p className="empty">Chưa có sự kiện phù hợp với bộ lọc.</p>
        )}
      </section>
    </>
  );
}
