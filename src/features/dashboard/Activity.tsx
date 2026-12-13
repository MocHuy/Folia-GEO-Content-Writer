import { useEffect, useState } from "react";
import { ArrowUpRight, Clock3 } from "lucide-react";
import { api } from "../../api";
import { dateLabel, timeLabel } from "../../components";

interface RecentActivity {
  newsroomId: string;
  newsroomName: string;
  articleId: string;
  title: string;
  at: string;
  message: string;
  sample: boolean;
}

function activityTone(message: string): "ok" | "warn" | "error" | "neutral" {
  const lower = message.toLocaleLowerCase("vi-VN");
  if (lower.includes("lỗi") || lower.includes("thất bại") || lower.includes("từ chối")) return "error";
  if (lower.includes("revise") || lower.includes("cần sửa") || lower.includes("chờ duyệt") || lower.includes("chưa đạt")) return "warn";
  if (lower.includes("đã duyệt") || lower.includes("xuất bản") || lower.includes("đối chiếu") || lower.includes("pass")) return "ok";
  return "neutral";
}

export default function Activity({
  navigate,
  showNewsroomName = true,
  selectedNewsroomId,
  scrollable = false,
}: {
  navigate: (hash: string) => void;
  showNewsroomName?: boolean;
  selectedNewsroomId?: string;
  scrollable?: boolean;
}) {
  const [events, setEvents] = useState<RecentActivity[] | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [scope, setScope] = useState<"all" | "current">("all");
  useEffect(() => {
    const controller = new AbortController();
    api<RecentActivity[]>("/newsrooms/activity", { signal: controller.signal })
      .then((items) => {
        if (!controller.signal.aborted) setEvents(items);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [attempt]);

  const canFilter = showNewsroomName && !!selectedNewsroomId;
  const visibleEvents =
    canFilter && scope === "current" && events
      ? events.filter((item) => item.newsroomId === selectedNewsroomId)
      : events;

  return (
    <section className="home-activity" aria-labelledby="home-activity-title" tabIndex={scrollable ? 0 : undefined}>
      <div className="home-activity-head">
        <h2 id="home-activity-title">Hoạt động gần đây</h2>
        {canFilter && (
          <div className="home-activity-scope" role="group" aria-label="Lọc hoạt động theo tòa soạn">
            <button
              type="button"
              className={scope === "all" ? "is-active" : undefined}
              aria-pressed={scope === "all"}
              onClick={() => setScope("all")}
            >
              Tất cả
            </button>
            <button
              type="button"
              className={scope === "current" ? "is-active" : undefined}
              aria-pressed={scope === "current"}
              onClick={() => setScope("current")}
            >
              Tòa soạn này
            </button>
          </div>
        )}
      </div>
      {error ? (
        <div className="home-activity-empty">
          <p>Chưa tải được hoạt động gần đây.</p>
          <button
            className="text-link"
            onClick={() => {
              setError(false);
              setAttempt(attempt + 1);
            }}
          >
            Thử lại
          </button>
        </div>
      ) : !visibleEvents?.length ? (
        <div className="home-activity-empty home-activity-empty-card">
          <span className="home-activity-empty-icon" aria-hidden="true">
            <Clock3 size={16} />
          </span>
          <div>
            <strong>
              {!events
                ? "Đang tải hoạt động…"
                : canFilter && scope === "current" && events.length > 0
                  ? "Chưa có hoạt động ở tòa soạn này"
                  : "Chưa có hoạt động gần đây"}
            </strong>
            {events && (
              <p>
                Nhật ký tạo bản thảo, kiểm chứng và duyệt bài sẽ xuất hiện tại đây.
              </p>
            )}
            {canFilter && scope === "current" && !!events?.length && (
              <button type="button" className="text-link" onClick={() => setScope("all")}>
                Xem tất cả tòa soạn
              </button>
            )}
          </div>
        </div>
      ) : (
        <ul>
          {visibleEvents.map((item) => {
            const detail = item.sample ? "Dữ liệu mẫu" : item.message;
            const tone = activityTone(detail);
            const includeRoom = showNewsroomName && scope === "all";
            return (
              <li key={`${item.newsroomId}/${item.articleId}`}>
                <button
                  onClick={() =>
                    navigate(
                      `newsrooms/${item.newsroomId}/articles/${item.articleId}`,
                    )
                  }
                >
                  <span className="home-activity-copy">
                    <strong>{item.title}</strong>
                    <span className="home-activity-detail">
                      <span className={`home-activity-dot is-${tone}`} aria-hidden="true" />
                      <span>
                        {includeRoom ? `${item.newsroomName}: ${detail}` : detail}
                      </span>
                    </span>
                  </span>
                  <time dateTime={item.at}>
                    {dateLabel(item.at)}, {timeLabel(item.at)}
                  </time>
                  <ArrowUpRight size={15} aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
