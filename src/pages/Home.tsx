import {
  ArrowRight,
  BookOpen,
  FileCheck2,
  FileText,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import BrandMark from "../BrandMark";

export default function Home({
  sample,
  navigate,
}: {
  sample: boolean;
  navigate: (hash: string) => void;
}) {
  const [showIssue, setShowIssue] = useState(false);
  const previewRef = useRef<HTMLDivElement>(null);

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
        <button className="public-wordmark" onClick={() => navigate("home")}>
          <BrandMark />
          <span className="public-brand-copy">
            <strong>Folio</strong>
            <small>Không gian biên tập</small>
          </span>
        </button>
        <nav aria-label="Điều hướng giới thiệu">
          <button
            className="public-nav-link"
            onClick={() => {
              navigate("home");
              setTimeout(
                () =>
                  document.getElementById("how-it-works")?.scrollIntoView({
                    behavior: window.matchMedia(
                      "(prefers-reduced-motion: reduce)",
                    ).matches
                      ? "auto"
                      : "smooth",
                  }),
                50,
              );
            }}
          >
            Cách hoạt động
          </button>
          <button
            className="public-nav-link"
            onClick={() => navigate("sample")}
          >
            Xem bài mẫu
          </button>
          <button
            className="button button-primary"
            onClick={() => navigate("articles")}
          >
            Bắt đầu <ArrowRight size={16} />
          </button>
        </nav>
      </header>
      <main id="main-content" tabIndex={-1}>
        {sample ? (
          <section className="sample-page">
            <button className="back-link" onClick={() => navigate("home")}>
              ← Giới thiệu Folio
            </button>
            <div className="sample-disclosure">
              <FileText size={16} />
              <span>
                Bản minh họa chỉ đọc · Không phải kết quả gọi AI hoặc kiểm chứng
                thật
              </span>
            </div>
            <h1>Cách bảo quản trà thảo mộc tại nhà</h1>
            <p className="sample-lede">
              Ví dụ dưới đây minh họa cách đọc một bài có trích dẫn và nhận biết
              thông tin cần xem lại.
            </p>
            <div className="sample-reading">
              <article>
                <h2>Giữ trà trong hộp kín, nơi khô ráo</h2>
                <p>
                  Đóng kín hộp sau mỗi lần sử dụng, tránh ánh nắng trực tiếp và
                  những nơi có độ ẩm cao. <sup>[1]</sup>
                </p>
                <h2>Không suy ra hạn dùng từ mùi trà</h2>
                <p>
                  “Mọi loại trà thảo mộc đều dùng tốt trong 24 tháng” là một câu
                  cần kiểm tra thêm, vì ví dụ này chưa cung cấp bằng chứng cho
                  mọi loại trà.
                </p>
              </article>
              <aside>
                <span className="outlined-label">VÍ DỤ ĐỐI CHIẾU</span>
                <h3>Chưa đủ bằng chứng</h3>
                <p>Chưa có tài liệu hỗ trợ mốc 24 tháng cho mọi loại trà.</p>
                <hr />
                <h3>Nguồn [1]</h3>
                <p>
                  Hướng dẫn bảo quản Hiên Trà — tài liệu mẫu tự biên soạn, không
                  có URL gốc.
                </p>
                <blockquote>
                  “Bảo quản nơi khô ráo, tránh nắng; đóng kín sau khi dùng.”
                </blockquote>
              </aside>
            </div>
            <div className="sample-end">
              <p>
                Muốn thử luồng tạo bài và duyệt? Vào workspace dùng dữ liệu mẫu,
                không cần API key.
              </p>
              <button
                className="button button-primary"
                onClick={() => navigate("articles")}
              >
                Vào bài viết <ArrowRight size={16} />
              </button>
            </div>
          </section>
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
                  bản cuối — trong một không gian biên tập.
                </p>
                <div className="home-actions">
                  <button
                    className="button button-primary"
                    onClick={() => navigate("articles")}
                  >
                    Bắt đầu <ArrowRight size={17} />
                  </button>
                  <button
                    className="button button-secondary"
                    onClick={() => navigate("sample")}
                  >
                    Xem bài mẫu <BookOpen size={16} />
                  </button>
                </div>
                <small>
                  Demo đồ án SE373 · Thương hiệu hư cấu · Có chế độ không gọi AI
                </small>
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
                    <span className="preview-label">Bản mẫu</span>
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
                    aria-label="Thử xem bằng chứng mẫu"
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
                          : "Nguồn mẫu Hiên Trà: “Bảo quản nơi khô ráo, tránh nắng; đóng kín sau khi dùng.”"}
                      </p>
                    </div>
                  </div>
                  <div className="preview-bottom">
                    <span>Minh họa chỉ đọc · Không gọi AI</span>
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
            <section id="how-it-works" className="home-workflow">
              <div className="home-section-title">
                <h2>Từ ý tưởng đến bài được duyệt.</h2>
              </div>
              <ol>
                <li>
                  <h3>Nêu chủ đề</h3>
                  <p>
                    Chọn mục đích, thương hiệu và chế độ mẫu hoặc AI trước khi
                    bắt đầu.
                  </p>
                </li>
                <li>
                  <h3>Đọc và đối chiếu</h3>
                  <p>
                    Xem bản thảo, câu cần xử lý và nguồn đã dùng. Thông tin kỹ
                    thuật mở khi cần.
                  </p>
                </li>
                <li>
                  <h3>Sửa và duyệt</h3>
                  <p>
                    Kiểm tra lại bản đã sửa. Bạn quyết định duyệt để đăng lên
                    trang thử nghiệm local.
                  </p>
                </li>
              </ol>
            </section>
            <section className="home-faq">
              <div className="home-section-title">
                <h2>Một vài điều cần biết.</h2>
              </div>
              <div>
                <details>
                  <summary>Có cần tài khoản hoặc API key không?</summary>
                  <p>
                    Demo trên máy này chưa cần đăng nhập. Chế độ dữ liệu mẫu
                    không cần API key. AI chỉ dùng được khi provider đã được cấu
                    hình ở backend và bạn chủ động chọn chạy.
                  </p>
                </details>
                <details>
                  <summary>Dữ liệu mẫu khác AI như thế nào?</summary>
                  <p>
                    Mẫu dựng bài và báo cáo từ fixture để thử luồng thao tác,
                    không phải LLM viết hoặc kiểm chứng thật. Chế độ AI gọi
                    provider nhưng kho nguồn hiện vẫn là tài liệu mẫu.
                  </p>
                </details>
                <details>
                  <summary>Bài được đăng ở đâu?</summary>
                  <p>
                    Sau khi đủ điều kiện và được bạn duyệt, bài có preview local
                    với noindex. Có thể kết nối tài khoản WordPress.com trong
                    mục Thương hiệu; chức năng đăng bài lên WordPress chưa được
                    bật.
                  </p>
                </details>
                <details>
                  <summary>
                    Folio đã đo được khả năng AI trích dẫn chưa?
                  </summary>
                  <p>
                    Chưa. Công cụ hiện có là thử nghiệm so khớp từ khóa tất
                    định; không đại diện kết quả ChatGPT, Google hoặc các answer
                    engine ngoài hệ thống.
                  </p>
                </details>
              </div>
            </section>
            <section className="home-start">
              <h2>Bắt đầu bằng một bài viết.</h2>
              <button
                className="button button-primary"
                onClick={() => navigate("articles")}
              >
                Vào không gian biên tập <ArrowRight size={17} />
              </button>
            </section>
          </>
        )}
      </main>
      <footer className="public-footer">
        <strong>Folio</strong>
        <span>Đồ án SE373 · Hiên Trà là thương hiệu hư cấu</span>
        <button className="text-link" onClick={() => navigate("articles")}>
          Vào bài viết <ArrowRight size={14} />
        </button>
      </footer>
    </div>
  );
}
