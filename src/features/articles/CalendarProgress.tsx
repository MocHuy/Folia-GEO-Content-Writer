import { useId, type ReactNode } from "react";
import type { Calendar } from "./ContentCalendar";
import "./calendar-topics.css";

export const calendarItemLabels: Record<string, string> = {
  todo: "Đang chờ", researching: "Đang tìm nguồn", drafting: "Đang soạn",
  review: "Chờ duyệt", approved: "Đã duyệt", failed: "Cần xử lý", deleted: "Đã xóa bài", cancelled: "Đã dừng",
};

const calendarLabels = {
  planned: "Chưa bắt đầu tạo bài",
  running: "Đang tạo bài",
  completed: "Đã hoàn tất",
  completed_with_errors: "Hoàn tất, có bài cần xử lý",
  cancelled: "Đã dừng tạo bài",
};
const progressDate = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC",
});

export function CalendarProgress({ plan, compact, children }: { plan: Calendar; compact?: boolean; children?: ReactNode }) {
  const id = useId();
  const items = plan.items.filter(item => item.status !== "deleted");
  const processed = items.filter(item => ["review", "approved", "failed"].includes(item.status)).length;
  const positions = items.map((item, index) => ({ item, index }));
  const active = positions.filter(({item}) => ["researching", "drafting"].includes(item.status));
  const next = positions.find(({item}) => item.status === "todo");
  const visible = plan.status === "running" ? (active.length ? active : next ? [next] : []) : [];

  return <aside className="calendar-topic-progress" aria-labelledby={id}>
    <div className="calendar-topic-progress-head">
      {compact ? <h3 id={id}>Tiến độ tạo bài</h3> : <h2 id={id}>Tiến độ tạo bài</h2>}
      {plan.status !== "planned" && (
        <span className="calendar-topic-progress-ratio" role="status">
          {processed}/{items.length}
        </span>
      )}
    </div>
    {plan.status !== "running" && (
      <p className="calendar-topic-progress-state" role="status">{calendarLabels[plan.status]}</p>
    )}
    {plan.status === "planned" ? (!compact && <p>Lịch vẫn là nháp. Bấm Tạo {items.length} bài để Folia bắt đầu viết.</p>) : <>
      <div className="calendar-topic-progress-meter">
        <progress
          value={processed}
          max={items.length || 1}
          aria-label={`Tiến độ tạo bài ${processed}/${items.length}`}
        />
      </div>
      {active.length > 1 && <p role="status">Đang xử lý song song {active.length} bài</p>}
      {visible.map(({item, index}) => <div className="calendar-topic-current" key={item.articleId}>
        <strong>Bài {index + 1}/{items.length}, ngày <time dateTime={item.plannedFor}>
          {progressDate.format(new Date(`${item.plannedFor}T00:00:00Z`))}
        </time> lúc {item.plannedTime || "00:00"}</strong>
        <p><strong>{active.length ? calendarItemLabels[item.status] : "Tiếp theo"}:</strong> {item.title}</p>
      </div>)}
      <p>Bài hoàn thành được đưa sang chờ duyệt, chỉ đăng theo lịch sau khi bạn duyệt.</p>
    </>}
    {children}
  </aside>;
}
