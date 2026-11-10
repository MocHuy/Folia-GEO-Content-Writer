import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  FileText,
  Loader2,
  Settings2,
  ShieldCheck,
} from "lucide-react";
import { post } from "../../api";
import { PageHeading } from "../../components";
import type { Article, Workspace } from "../../types";

export default function CreateArticlePage({
  data,
  connected,
  onCreated,
  navigate,
  onDirtyChange,
}: {
  data: Workspace;
  connected: boolean;
  onCreated: (article: Article) => void;
  navigate: (hash: string) => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [title, setTitle] = useState("");
  const [keyword, setKeyword] = useState("");
  const [targetPrompts, setTargetPrompts] = useState("");
  const [intent, setIntent] = useState("informational");
  const [runner, setRunner] = useState("demo");
  const webSources = data.sources.filter((source) => source.origin === "web");
  const [researchMode, setResearchMode] = useState("web");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const dirty = !!(
    title ||
    keyword ||
    targetPrompts ||
    intent !== "informational" ||
    runner !== "demo"
  );
  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    const submitter = (event.nativeEvent as SubmitEvent)
      .submitter as HTMLButtonElement | null;
    try {
      const article = await post<Article>("/articles", {
        title,
        keyword: keyword || title.slice(0, 120),
        intent,
        engine: runner === "demo" ? "demo" : "ai",
        model: runner === "demo" ? undefined : runner,
        researchMode,
        ...(targetPrompts.trim()
          ? {
              targetPrompts: targetPrompts
                .split("\n")
                .map((value) => value.trim())
                .filter(Boolean)
                .map((text, index) => ({ id: `p${index + 1}`, text })),
            }
          : {}),
        run: submitter?.value !== "draft",
      });
      onDirtyChange(false);
      onCreated(article);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button className="back-link" onClick={() => navigate("articles")}>
        <ArrowLeft size={15} />
        Về bài viết
      </button>
      <PageHeading title="Tạo bài viết" />
      <form className="create-layout" onSubmit={submit}>
        <div className="create-main form-stack">
          <section className="create-section">
            <div className="create-section-title">
              <div>
                <h2>Bạn muốn viết gì?</h2>
                <p>Một chủ đề cụ thể giúp bản thảo đi đúng trọng tâm.</p>
              </div>
            </div>
            <label>
              Chủ đề bài viết <span className="required">*</span>
              <input
                autoFocus
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Ví dụ: Cách pha trà thảo mộc tại nhà"
                minLength={8}
                maxLength={180}
                required
                disabled={busy}
              />
            </label>
            <label>
              Mục đích nội dung
              <select
                value={intent}
                onChange={(e) => setIntent(e.target.value)}
                disabled={busy}
              >
                <option value="informational">Chia sẻ kiến thức</option>
                <option value="commercial">So sánh và cân nhắc</option>
                <option value="navigational">Tìm hiểu thương hiệu</option>
                <option value="transactional">Tìm sản phẩm</option>
              </select>
            </label>
            <label>
              Từ khóa chính <small>Không bắt buộc</small>
              <input
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                placeholder="Ví dụ: trà thảo mộc"
                maxLength={120}
                disabled={busy}
              />
              <small>
                Để trống để dùng tối đa 120 ký tự đầu của chủ đề làm từ khóa.
              </small>
            </label>
            <label>
              Câu hỏi mục tiêu <small>Mỗi dòng một câu hỏi</small>
              <textarea
                value={targetPrompts}
                rows={4}
                maxLength={10000}
                disabled={busy}
                onChange={(event) => setTargetPrompts(event.target.value)}
                placeholder="Bài viết cần trả lời những câu hỏi nào?"
              />
              <small>Để trống để dùng chủ đề bài làm câu hỏi mục tiêu.</small>
            </label>
          </section>
          <section className="create-section">
            <div className="create-section-title">
              <div>
                <h2>Chọn cách tạo</h2>
                <p>Chế độ mẫu giúp thử toàn bộ luồng mà không gọi AI.</p>
              </div>
            </div>
            <fieldset className="creation-modes">
              <legend className="sr-only">Chế độ tạo bài</legend>
              <label className={runner === "demo" ? "selected" : ""}>
                <input
                  type="radio"
                  name="engine"
                  checked={runner === "demo"}
                  onChange={() => setRunner("demo")}
                  disabled={busy}
                />
                <span>
                  <strong>Dữ liệu mẫu</strong>
                  <small>
                    Bài và báo cáo dựng sẵn cho chủ đề trà. Không gọi API.
                  </small>
                </span>
              </label>
              <label className={runner !== "demo" ? "selected" : ""}>
                <input
                  type="radio"
                  name="engine"
                  checked={runner !== "demo"}
                  onChange={() =>
                    setRunner(data.ai?.models[0] || data.ai?.model || "")
                  }
                  disabled={
                    !data.ai?.configured || !data.ai.models.length || busy
                  }
                />
                <span>
                  <strong>AI qua {data.ai?.provider || "provider"}</strong>
                  <small>
                    {data.ai?.configured
                      ? "Lập dàn ý, viết và đối chiếu với nguồn web."
                      : "Chưa cấu hình AI ở backend. Bạn vẫn có thể thử dữ liệu mẫu."}
                  </small>
                </span>
              </label>
            </fieldset>
            {runner !== "demo" && (
              <div className="form-stack">
                <label>
                  Nguồn nghiên cứu
                  <select
                    aria-label="Nguồn nghiên cứu"
                    value={researchMode}
                    onChange={(event) => setResearchMode(event.target.value)}
                    disabled={busy}
                  >
                    <option value="web">
                      Tìm nguồn mới trên web bằng Tavily
                    </option>
                    <option value="library">
                      Dùng kho nguồn web đã lưu ({webSources.length})
                    </option>
                  </select>
                  <small>
                    {researchMode === "web"
                      ? data.research?.configured
                        ? "Tìm tối đa 5 trang trong danh sách domain cho phép, đọc và lưu trước khi viết."
                        : "Chưa có khóa Tavily. Thêm khóa trong .env hoặc nhập URL ở Nguồn tài liệu rồi chọn kho đã lưu."
                      : "Chỉ dùng tài liệu đã thu thập từ web; không dùng nguồn mẫu tự biên soạn."}
                  </small>
                </label>
                <button
                  type="button"
                  className="text-link"
                  onClick={() => navigate("knowledge")}
                >
                  Mở nguồn tài liệu <ArrowRight size={14} />
                </button>
              </div>
            )}
            <details className="create-options">
              <summary>
                <Settings2 size={16} />
                Tùy chọn nâng cao
              </summary>
              {runner !== "demo" ? (
                <label>
                  Model xử lý
                  <select
                    value={runner}
                    onChange={(e) => setRunner(e.target.value)}
                    disabled={busy}
                  >
                    {data.ai?.models.map((model) => (
                      <option key={model} value={model}>
                        {model}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <p>
                  Chọn chế độ AI để chọn model backend hỗ trợ. Dữ liệu mẫu không
                  dùng model.
                </p>
              )}
              <p>
                Độ dài theo yêu cầu bài Việt 800–2.000 từ. Trang nguồn không tải
                được hoặc thiếu bằng chứng sẽ được báo để bạn xem; không tự
                chuyển sang dữ liệu mẫu.
              </p>
            </details>
          </section>
          {error && (
            <div className="error-inline" role="alert">
              Chưa tạo được bài. {error} Dữ liệu bạn nhập vẫn được giữ.
            </div>
          )}
          <div className="create-submit">
            <button
              className="button button-secondary"
              type="submit"
              name="action"
              value="draft"
              disabled={busy || !connected}
            >
              Lưu bản nháp
            </button>
            <button
              className="button button-primary"
              type="submit"
              name="action"
              value="run"
              disabled={
                busy ||
                !connected ||
                (runner !== "demo" &&
                  (!data.ai?.configured ||
                    (researchMode === "web"
                      ? !data.research?.configured
                      : !webSources.length)))
              }
            >
              {busy ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <ArrowRight size={16} />
              )}{" "}
              {runner === "demo" ? "Tạo bài mẫu" : "Tạo bản thảo bằng AI"}
            </button>
          </div>
        </div>
        <aside className="create-summary">
          <span className="create-summary-label">Ngữ cảnh bản thảo</span>
          <h2>Thông tin dùng cho bài</h2>
          <dl>
            <div>
              <dt>Thương hiệu</dt>
              <dd>
                {data.brand.name}
                <small>Thương hiệu hư cấu trong demo</small>
              </dd>
            </div>
            <div>
              <dt>Người đọc</dt>
              <dd>{data.brand.audience}</dd>
            </div>
            <div>
              <dt>Giọng văn</dt>
              <dd>{data.brand.voice}</dd>
            </div>
            <div>
              <dt>Chế độ</dt>
              <dd>
                {runner === "demo"
                  ? "Dữ liệu mẫu · Không gọi AI"
                  : `${runner} · Gọi provider`}
              </dd>
            </div>
            <div>
              <dt>Nguồn</dt>
              <dd>
                {runner === "demo"
                  ? `${data.sources.filter((s) => s.origin === "self-authored-fixture").length} tài liệu mẫu`
                  : researchMode === "web"
                    ? "Tìm và đọc nguồn web trước khi viết"
                    : `${webSources.length} nguồn web đã lưu`}
              </dd>
            </div>
          </dl>
          <button
            type="button"
            className="text-link"
            onClick={() => navigate("brand")}
          >
            Xem hồ sơ thương hiệu <ArrowRight size={14} />
          </button>
          <div className="create-promise">
            <ShieldCheck size={19} />
            <p>
              {runner === "demo"
                ? "Báo cáo mẫu minh họa quy trình, không phải fact-check thật."
                : `Khi nhấn tạo bằng AI, chủ đề${researchMode === "web" ? " được gửi tới Tavily;" : ";"} hồ sơ và nguồn liên quan được gửi tới ${data.ai?.provider || "provider đã cấu hình"}.`}
            </p>
          </div>
          <div className="create-promise">
            <FileText size={19} />
            <p>Bài mới dừng ở bước chờ bạn xem. Không tự động đăng bài.</p>
          </div>
          {dirty && <p className="unsaved-label">Có thông tin chưa lưu</p>}
        </aside>
      </form>
    </>
  );
}
