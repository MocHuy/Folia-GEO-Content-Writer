import {
  ArrowRight,
  FileCheck2,
  FileText,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import BrandMark, { BrandName } from "../../BrandMark";
import HomeWorkflow from "./HomeWorkflow";
import SampleArticle from "./SampleArticle";

function scrollToWorkflow() {
  const workflow = document.getElementById("how-it-works");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.getElementById("story-heading")?.focus({ preventScroll: true });
  workflow?.scrollIntoView({ behavior: reducedMotion ? "instant" : "smooth" });
}

export default function Home({
  sample,
  navigate,
}: {
  sample: boolean;
  navigate: (hash: string) => void;
}) {
  const [showIssue, setShowIssue] = useState(false);
  const [workflowVisible, setWorkflowVisible] = useState(false);
  const previewRef = useRef<HTMLDivElement>(null);
  const pendingWorkflow = useRef(false);

  useEffect(() => {
    if (sample) return;
    const workflow = document.getElementById("how-it-works");
    if (!workflow) return;
    const observer = new IntersectionObserver(
      ([entry]) => setWorkflowVisible(entry.isIntersecting),
      { rootMargin: "-80px 0px -96px" },
    );
    observer.observe(workflow);
    const frame = requestAnimationFrame(() => {
      if (!pendingWorkflow.current) return;
      pendingWorkflow.current = false;
      scrollToWorkflow();
    });
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [sample]);

  function openWorkflow() {
    if (sample) {
      pendingWorkflow.current = true;
      navigate("home");
      return;
    }
    scrollToWorkflow();
  }

  // Lucian UX/UI Prompt #216 · MIT License (c) 2026 Seokwoooo · https://lucianlabs.dev/uxui-prompt/#216
  // The paper stack and pointer tilt are reauthored for the article preview.
  useEffect(() => {
    const preview = previewRef.current;
    if (!preview) return;

    const hover = window.matchMedia(
      "(min-width: 901px) and (hover: hover) and (pointer: fine)",
    );
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let bounds: DOMRect | null = null;
    let frame = 0;
    let pointerX = 0;
    let pointerY = 0;

    const canTilt = () => hover.matches && !reducedMotion.matches;
    const cancelFrame = () => {
      if (frame) window.cancelAnimationFrame(frame);
      frame = 0;
    };
    const resetTilt = () => {
      cancelFrame();
      delete preview.dataset.tilting;
      preview.style.setProperty("--home-tilt-x", "0deg");
      preview.style.setProperty("--home-tilt-y", "0deg");
    };
    const onPointerEnter = () => {
      if (canTilt()) {
        bounds = preview.getBoundingClientRect();
        preview.dataset.tilting = "true";
      }
    };
    const onPointerMove = (event: PointerEvent) => {
      if (!canTilt() || !bounds || event.pointerType === "touch") return;
      pointerX = Math.max(
        -1,
        Math.min(1, ((event.clientX - bounds.left) / bounds.width) * 2 - 1),
      );
      pointerY = Math.max(
        -1,
        Math.min(1, ((event.clientY - bounds.top) / bounds.height) * 2 - 1),
      );
      if (frame) return;
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        if (!canTilt()) {
          resetTilt();
          return;
        }
        preview.style.setProperty(
          "--home-tilt-x",
          `${(-pointerY * 6).toFixed(2)}deg`,
        );
        preview.style.setProperty(
          "--home-tilt-y",
          `${(pointerX * 6).toFixed(2)}deg`,
        );
      });
    };
    const onPointerLeave = () => {
      bounds = null;
      resetTilt();
    };
    const onPreferenceChange = () => {
      if (!canTilt()) onPointerLeave();
    };

    preview.addEventListener("pointerenter", onPointerEnter);
    preview.addEventListener("pointermove", onPointerMove);
    preview.addEventListener("pointerleave", onPointerLeave);
    window.addEventListener("resize", onPointerLeave);
    hover.addEventListener("change", onPreferenceChange);
    reducedMotion.addEventListener("change", onPreferenceChange);

    return () => {
      preview.removeEventListener("pointerenter", onPointerEnter);
      preview.removeEventListener("pointermove", onPointerMove);
      preview.removeEventListener("pointerleave", onPointerLeave);
      window.removeEventListener("resize", onPointerLeave);
      hover.removeEventListener("change", onPreferenceChange);
      reducedMotion.removeEventListener("change", onPreferenceChange);
      bounds = null;
      cancelFrame();
    };
  }, [sample]);

  return (
    <div className="public-site">
      <header className="public-header">
        <button className="public-wordmark" onClick={() => navigate("")}>
          <BrandMark />
          <BrandName />
        </button>
        <nav aria-label="Điều hướng giới thiệu">
          <button
            className="public-nav-link"
            onClick={openWorkflow}
          >
            Cách hoạt động
          </button>
          <button
            className="public-nav-link"
            onClick={() => navigate("sample")}
          >
            Xem bài minh họa
          </button>
          <button
            className="button button-primary"
            onClick={() => navigate("login")}
          >
            Đăng nhập <ArrowRight size={16} />
          </button>
        </nav>
      </header>
      <main id="main-content" tabIndex={-1}>
        {sample ? (
          <SampleArticle navigate={navigate} />
        ) : (
          <>
            <section className="home-hero">
              <div className="home-hero-copy">
                <h1>
                  Bài viết tốt.
                  <br />
                  Có căn cứ.
                </h1>
                <p>
                  Viết theo giọng thương hiệu, đối chiếu từng thông tin và duyệt
                  bản cuối , trong một không gian biên tập.
                </p>
                <div className="home-actions">
                  <button
                    className="button button-primary"
                    onClick={() => navigate("login")}
                  >
                    Mở tòa soạn <ArrowRight size={17} />
                  </button>
                </div>
              </div>
              <div className="home-preview-scene" ref={previewRef}>
                <div
                  className="home-preview"
                  role="group"
                  aria-label="Minh họa giao diện đọc bài và đối chiếu"
                >
                  <div className="preview-top">
                    <span>
                      <FileText size={16} />
                      Bản thảo
                    </span>
                    <span className="preview-label">Ví dụ biên tập</span>
                  </div>
                  <h2>Trà thảo mộc, từ chọn đến pha</h2>
                  <p>
                    {showIssue
                      ? "“Mọi loại trà đều giữ nguyên chất lượng trong 24 tháng.”"
                      : "“Đóng kín hộp sau mỗi lần dùng, tránh nắng trực tiếp.”"}
                  </p>
                  <div
                    className="preview-case-switch"
                    role="group"
                    aria-label="Các trạng thái đối chiếu"
                  >
                    <button
                      onClick={() => setShowIssue(false)}
                      aria-pressed={!showIssue}
                    >
                      Có nguồn hỗ trợ
                    </button>
                    <button
                      onClick={() => setShowIssue(true)}
                      aria-pressed={showIssue}
                    >
                      Cần kiểm tra lại
                    </button>
                  </div>
                  <div className="preview-rule" />
                  <div className="preview-evidence">
                    <ShieldCheck size={18} />
                    <div
                      className="preview-evidence-copy"
                      key={showIssue ? "issue" : "supported"}
                    >
                      <strong>
                        {showIssue
                          ? "Chưa đủ bằng chứng"
                          : "Có bằng chứng hỗ trợ"}
                      </strong>
                      <p>
                        {showIssue
                          ? "Không có nguồn trong ví dụ này hỗ trợ mốc 24 tháng cho mọi loại trà. Cần sửa trước khi duyệt."
                          : "Hướng dẫn bảo quản Hiên Trà: “Bảo quản nơi khô ráo, tránh nắng; đóng kín sau khi dùng.”"}
                      </p>
                    </div>
                  </div>
                  <div className="preview-bottom">
                    <button className="text-link" type="button" onClick={() => navigate("sample")}>
                      Đọc bài minh họa <ArrowRight size={14} aria-hidden="true" />
                    </button>
                    <FileCheck2 size={18} />
                  </div>
                </div>
                <div
                  className="home-preview-sheet home-preview-sheet-front"
                  aria-hidden="true"
                />
                <div
                  className="home-preview-sheet home-preview-sheet-back"
                  aria-hidden="true"
                />
              </div>
            </section>
            <HomeWorkflow />
            <section className="home-faq">
              <div className="home-section-title">
                <h2>Câu hỏi thường gặp</h2>
              </div>
              <div>
                <details>
                  <summary>Làm sao để bắt đầu?</summary>
                  <p>
                    Tạo tài khoản để mở tòa soạn của bạn. Nếu đã được mời vào
                    một tòa soạn, bạn có thể vào làm việc cùng nhóm sau khi đăng nhập.
                  </p>
                </details>
                <details>
                  <summary>Nhóm phân công viết và duyệt bài thế nào?</summary>
                  <p>
                    Chủ tòa soạn thêm thành viên và phân vai người viết hoặc
                    người duyệt. Người viết gửi bản thảo, còn người duyệt có
                    thể yêu cầu sửa hoặc duyệt phiên bản đã nộp.
                  </p>
                </details>
                <details>
                  <summary>Bài có tự đăng sau khi được duyệt không?</summary>
                  <p>
                    Bạn có thể duyệt bản cuối trước khi quyết định xuất bản.
                    Người có quyền đăng sẽ xác nhận đích và thời điểm đăng.
                  </p>
                </details>
              </div>
            </section>
            <section className="home-start">
              <h2>Bắt đầu bằng một bài viết.</h2>
              <button
                className="button button-primary"
                onClick={() => navigate("login")}
              >
                Mở tòa soạn <ArrowRight size={17} />
              </button>
            </section>
          </>
        )}
      </main>
      <footer className="public-footer">
        <BrandName />
      </footer>
      <nav className="public-dock" aria-label="Điều hướng nhanh Folia">
        <button
          type="button"
          aria-current={!sample && workflowVisible ? "location" : undefined}
          onClick={openWorkflow}
        >
          Quy trình
        </button>
        <button
          type="button"
          aria-current={sample ? "page" : undefined}
          onClick={() => { if (!sample) navigate("sample"); }}
        >
          Bài minh họa
        </button>
        <button className="public-dock-cta" type="button" onClick={() => navigate("login")}>
          Mở tòa soạn <ArrowRight size={14} aria-hidden="true" />
        </button>
      </nav>
    </div>
  );
}
