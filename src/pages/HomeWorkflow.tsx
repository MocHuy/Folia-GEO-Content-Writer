import { ArrowDownRight, Check, FileText, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import "./home-workflow.css";

const articleTitle = "Bảo quản trà thảo mộc tại nhà";
const sourceQuote = "Bảo quản nơi khô ráo, tránh nắng; đóng kín sau khi dùng.";
const draftSentence =
  "Đóng kín hộp sau mỗi lần dùng và để trà ở nơi khô ráo, tránh nắng.";

export default function HomeWorkflow() {
  const sectionRef = useRef<HTMLElement>(null);
  const [sourceOpen, setSourceOpen] = useState(false);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          entry.target.setAttribute("data-entered", "");
          observer.unobserve(entry.target);
        }
      },
      { threshold: 0.15 },
    );
    section
      .querySelectorAll(".workflow-block")
      .forEach((block) => observer.observe(block));
    return () => observer.disconnect();
  }, []);

  return (
    <section
      id="how-it-works"
      ref={sectionRef}
      className="workflow-story"
      aria-labelledby="story-heading"
    >
      <div className="workflow-block workflow-research">
        <div className="workflow-copy">
          <h2 id="story-heading" tabIndex={-1}>
            Tìm nguồn và lên dàn ý
          </h2>
          <p>
            Chọn chủ đề và giọng thương hiệu. Folia tìm đoạn liên quan trong các
            tài liệu bạn dùng, rồi đưa nguồn vào dàn ý.
          </p>
        </div>
        <figure className="workflow-desk">
          <figcaption>Ví dụ biên tập · Hiên Trà</figcaption>
          <h3>{articleTitle}</h3>
          <dl>
            <div>
              <dt>Nguồn tham khảo</dt>
              <dd>Hướng dẫn bảo quản Hiên Trà</dd>
            </div>
            <div>
              <dt>Trích đoạn</dt>
              <dd>
                <mark>“{sourceQuote}”</mark>
              </dd>
            </div>
            <div>
              <dt>
                <ArrowDownRight size={16} aria-hidden="true" /> Đưa vào dàn ý
              </dt>
              <dd>
                Cách bảo quản trà <span className="workflow-ref">[1]</span>
              </dd>
            </div>
          </dl>
        </figure>
      </div>

      <div className="workflow-block workflow-edit">
        <div className="workflow-copy">
          <h3>Viết và đối chiếu</h3>
          <p>
            Đọc nguồn ngay cạnh câu được trích dẫn. Với câu chưa có đủ căn cứ,
            sửa bản thảo rồi gửi người duyệt.
          </p>
        </div>
        <div className="workflow-review">
          <article>
            <header>
              <FileText size={15} aria-hidden="true" /> Bản thảo
            </header>
            <p>
              {draftSentence}{" "}
              <button
                type="button"
                className="workflow-ref"
                aria-label="Nguồn 1: Hướng dẫn bảo quản Hiên Trà"
                aria-expanded={sourceOpen}
                aria-controls="workflow-evidence"
                onClick={() => setSourceOpen((open) => !open)}
              >
                [1]
              </button>
            </p>
            <p className="workflow-flagged">
              Mọi loại trà đều giữ nguyên chất lượng trong 24 tháng.
            </p>
          </article>
          <aside id="workflow-evidence" aria-live="polite">
            <span>Đối chiếu nguồn</span>
            {sourceOpen ? (
              <>
                <strong>Hướng dẫn bảo quản Hiên Trà</strong>
                <blockquote>“{sourceQuote}”</blockquote>
              </>
            ) : (
              <>
                <strong>Cần bổ sung căn cứ</strong>
                <p>Nguồn hiện có không xác nhận mốc 24 tháng.</p>
              </>
            )}
          </aside>
        </div>
      </div>

      <div className="workflow-block workflow-final">
        <div className="workflow-copy">
          <h3>Duyệt đúng phiên bản</h3>
          <p>
            Theo dõi các lần chỉnh sửa. Người có quyền duyệt xem nội dung đã cập
            nhật và quyết định có thông qua phiên bản đó hay không.
          </p>
        </div>
        <div className="workflow-history">
          <div className="workflow-history-title">
            <span>Lịch sử bài viết</span>
            <ShieldCheck size={18} aria-hidden="true" />
          </div>
          <ol>
            <li>
              <span>Phiên bản 1</span>
              <span>Gửi duyệt</span>
            </li>
            <li>
              <span>Phiên bản 2</span>
              <span>Đã sửa theo góp ý</span>
            </li>
            <li>
              <span>Phiên bản 2</span>
              <strong>
                <Check size={15} aria-hidden="true" /> Đã duyệt
              </strong>
            </li>
          </ol>
        </div>
      </div>
    </section>
  );
}
