import { useEffect, useRef } from "react";
import { Check, CircleAlert, FileText, Library, Loader2, MessageSquareText } from "lucide-react";
import { articleAgents } from "../articles/articleAgents";
import { useBackgroundPromptJob } from "../prompt-generation/backgroundPromptJob";
import type { Newsroom } from "../newsrooms/types";
import "./onboarding.css";

const WELCOME_MS = 5000;
const welcomeAgents = ["research", "outline", "writer", "check", "editor"] as const;

export default function NewsroomWelcome({ room, displayName, onContinue }: {
  room: Newsroom;
  displayName?: string;
  onContinue: () => void;
}) {
  const job = useBackgroundPromptJob(room.id);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const onContinueRef = useRef(onContinue);
  useEffect(() => { onContinueRef.current = onContinue; }, [onContinue]);
  useEffect(() => {
    headingRef.current?.focus({ preventScroll: true });
    const timer = window.setTimeout(() => onContinueRef.current(), WELCOME_MS);
    return () => window.clearTimeout(timer);
  }, []);

  const done = job?.phase === "done";
  const needsAttention = job?.phase === "error" || job?.phase === "needs_review";
  const title = done
    ? job.promptCount ? `Đã lưu ${job.promptCount} câu hỏi khách hàng` : "Bộ câu hỏi khách hàng đã sẵn sàng"
    : job?.phase === "error" ? "Bộ câu hỏi cần được thử lại"
      : job?.phase === "needs_review" ? "Bộ câu hỏi đang chờ rà soát"
        : job?.phase === "deduping" ? "Đang rà soát và lọc câu hỏi trùng lặp"
          : job?.phase === "activating" ? "Đang chuẩn bị bộ 30 câu hỏi khách hàng"
            : "Đang xây dựng 30 câu hỏi khách hàng";
  const description = needsAttention
    ? "Bạn có thể tiếp tục làm việc và xử lý tại mục Câu hỏi khách hàng."
    : done ? "Khám phá những gợi ý này để bắt đầu bài viết đầu tiên."
      : "";

  return (
    <section className="onboarding-welcome-splash" aria-labelledby="onboarding-welcome-title">
      <div className="onboarding-welcome-inner">
        <div className="onboarding-welcome-mascots" aria-hidden="true">
          {welcomeAgents.map((agent) => (
            <img key={agent} src={articleAgents[agent].avatar} alt="" width={56} height={56} />
          ))}
        </div>
        <header className="onboarding-welcome-heading">
          <h2 id="onboarding-welcome-title" className="onboarding-welcome-title" ref={headingRef} tabIndex={-1}>
            {displayName?.trim() ? `Chào ${displayName.trim()}!` : "Chào mừng bạn!"}
          </h2>
          <p className="onboarding-welcome-room"><strong>{room.name}</strong> đã sẵn sàng.</p>
        </header>
        <div className="onboarding-welcome-job" data-phase={job?.phase} role="status" aria-live="polite" aria-atomic="true">
          <span className="onboarding-welcome-job-icon" aria-hidden="true">
            {done ? <Check size={18} />
              : needsAttention ? <CircleAlert size={18} />
                : <Loader2 size={18} className="onboarding-spin" />}
          </span>
          <strong>{title}</strong>
          {description && <p>{description}</p>}
        </div>
        <ul className="onboarding-welcome-guide" aria-label="Bắt đầu với tòa soạn">
          <li><MessageSquareText size={16} aria-hidden="true" /><span><strong>Câu hỏi khách hàng</strong>Khám phá ý tưởng nội dung.</span></li>
          <li><Library size={16} aria-hidden="true" /><span><strong>Kho tri thức</strong>Bổ sung nguồn tham khảo.</span></li>
          <li><FileText size={16} aria-hidden="true" /><span><strong>Bài viết</strong>Tạo bản thảo đầu tiên.</span></li>
        </ul>
      </div>
    </section>
  );
}
