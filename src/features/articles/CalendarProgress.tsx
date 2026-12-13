import { useId, type ReactNode } from "react";
import type { Calendar } from "./ContentCalendar";
import "./calendar-topics.css";

export const calendarItemLabels: Record<string, string> = {
  todo: "Đang chờ", researching: "Đang tìm nguồn", drafting: "Đang soạn",
  review: "Chờ duyệt", approved: "Đã duyệt", failed: "Cần xử lý", deleted: "Đã xóa bài",
};

const calendarLabels = {
  planned: "Chưa bắt đầu tạo bài",
  running: "Đang tạo bài",
  completed: "Đã hoàn tất",
  completed_with_errors: "Hoàn tất, có bài cần xử lý",
};
const progressDate = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC",
});

export function CalendarProgress({ plan, compact, children }: { plan: Calendar; compact?: boolean; children?: ReactNode }) {
  const id = useId();
  const { items } = plan;
  const processed = items.filter(item => ["review", "approved", "failed", "deleted"].includes(item.status)).length;
  const activeIndex = items.findIndex(item => ["researching", "drafting"].includes(item.status));
  const currentIndex = activeIndex >= 0 ? activeIndex : items.findIndex(item => item.status === "todo");
  const current = plan.status === "running" ? items[currentIndex] : undefined;

  return <aside className="calendar-topic-progress" aria-labelledby={id}>
    {compact ? <h3 id={id}>Tiến độ tạo bài</h3> : <h2 id={id}>Tiến độ tạo bài</h2>}
    <p className="calendar-topic-progress-state" role="status">{calendarLabels[plan.status]}</p>
    {plan.status === "planned" ? (!compact && <p>Lịch vẫn là nháp. Bấm Tạo {items.length} bài để Folia bắt đầu viết.</p>) : <>
      <label className="calendar-topic-progress-meter">
        <span>{processed}/{items.length} bài đã xử lý</span>
        <progress value={processed} max={items.length || 1} />
      </label>
      {current && <div className="calendar-topic-current" role="status">
        <strong>Bài {currentIndex + 1}/{items.length}, ngày <time dateTime={current.plannedFor}>
          {progressDate.format(new Date(`${current.plannedFor}T00:00:00Z`))}
        </time></strong>
        <p><strong>{activeIndex >= 0 ? calendarItemLabels[current.status] : "Tiếp theo"}:</strong> {current.title}</p>
      </div>}
      <p>Bài hoàn thành được đưa sang chờ duyệt, không tự xuất bản.</p>
    </>}
    {children}
  </aside>;
}
