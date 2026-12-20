import { useEffect, useState, type ReactNode } from "react";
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

function ActivityList({ items, navigate, showNewsroomName, label }: {
  items: RecentActivity[];
  navigate: (hash: string) => void;
  showNewsroomName: boolean;
  label: string;
}) {
  return <ul aria-label={label}>
    {items.map((item) => {
      const detail = item.sample ? "Dữ liệu mẫu" : item.message;
      const tone = activityTone(detail);
      return <li key={`${item.newsroomId}/${item.articleId}`}>
        <button type="button" onClick={() => navigate(`newsrooms/${item.newsroomId}/articles/${item.articleId}`)}>
          <span className="home-activity-copy">
            <strong>{item.title}</strong>
            <span className="home-activity-detail">
              <span className={`home-activity-dot is-${tone}`} aria-hidden="true" />
              <span>{showNewsroomName ? `${item.newsroomName}: ${detail}` : detail}</span>
            </span>
          </span>
          <time dateTime={item.at}>{dateLabel(item.at)}, {timeLabel(item.at)}</time>
          <ArrowUpRight size={15} aria-hidden="true" />
        </button>
      </li>;
    })}
  </ul>;
}

export default function Activity({
  navigate,
  showNewsroomName = true,
  selectedNewsroomId,
  scrollable = false,
  controls,
}: {
  navigate: (hash: string) => void;
  showNewsroomName?: boolean;
  selectedNewsroomId?: string;
  scrollable?: boolean;
  controls?: ReactNode;
}) {
  const [events, setEvents] = useState<RecentActivity[] | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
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

  const currentEvents = events?.filter(item => item.newsroomId === selectedNewsroomId) ?? [];

  return (
    <section className="home-activity home-activity-split" aria-labelledby="home-activity-title" tabIndex={scrollable ? 0 : undefined}>
      <div className="home-activity-card">
        <div className="home-activity-head">
          <h2 id="home-activity-title">Hoạt động gần đây</h2>
          {controls}
        </div>
        {error ? (
          <div className="home-activity-empty">
            <p>Chưa tải được hoạt động gần đây.</p>
            <button type="button" className="text-link" onClick={() => {
              setError(false);
              setAttempt(attempt + 1);
            }}>Thử lại</button>
          </div>
        ) : !events?.length ? (
          <div className="home-activity-empty home-activity-empty-card">
            <span className="home-activity-empty-icon" aria-hidden="true"><Clock3 size={16} /></span>
            <div>
              <strong>{!events ? "Đang tải hoạt động…" : "Chưa có hoạt động gần đây"}</strong>
              {events && <p>Nhật ký tạo bản thảo, kiểm chứng và duyệt bài sẽ xuất hiện tại đây.</p>}
            </div>
          </div>
        ) : (
          <ActivityList items={events} navigate={navigate} showNewsroomName={showNewsroomName} label="Tất cả hoạt động" />
        )}
      </div>
      {selectedNewsroomId && events && !error && <section className="home-activity-card home-activity-current" aria-labelledby="home-activity-current-title">
        <h3 id="home-activity-current-title">Hoạt động của tòa soạn này</h3>
        {currentEvents.length
          ? <ActivityList items={currentEvents} navigate={navigate} showNewsroomName={false} label="Hoạt động của tòa soạn này" />
          : <p>Chưa có hoạt động ở tòa soạn này.</p>}
      </section>}
    </section>
  );
}
