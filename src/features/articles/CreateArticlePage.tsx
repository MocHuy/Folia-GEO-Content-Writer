import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ArrowLeft, ArrowRight, Loader2, Play } from "lucide-react";
import { post } from "../../api";
import { PageHeading } from "../../components";
import type { Article, Workspace } from "../../types";
import ArticleWorkflow, { ArticleDraftPlaceholder } from "./ArticleWorkflow";

export default function CreateArticlePage({
  data,
  connected,
  onCreated,
  onOpenSources,
  navigate,
  onDirtyChange,
}: {
  data: Workspace;
  connected: boolean;
  onCreated: (article: Article) => void;
  onOpenSources: () => void;
  navigate: (hash: string) => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [title, setTitle] = useState("");
  const [intent, setIntent] = useState("informational");
  const [researchMode, setResearchMode] = useState<"web" | "library">(
    data.research?.configured ? "web" : "library",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const webSources = data.sources.filter((source) => source.origin === "web");
  const sourceReady =
    researchMode === "web"
      ? !!data.research?.configured
      : webSources.length > 0;
  const aiReady = !!data.ai?.configured;
  const dirty = !!title || intent !== "informational";
  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !connected) return;
    const submitter = (event.nativeEvent as SubmitEvent)
      .submitter as HTMLButtonElement | null;
    const run = submitter?.value !== "draft";
    if (run && (!aiReady || !sourceReady)) return;
    setBusy(true);
    setError("");
    try {
      const article = await post<Article>("/articles", {
        title: title.trim(),
        intent,
        engine: "ai",
        researchMode,
        run,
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
        <ArrowLeft size={15} /> Về bài viết
      </button>
      <PageHeading title="Tạo bài viết" />
      <div className="article-workbench">
        <aside
          className="article-workbench-rail"
          aria-label="Thiết lập tạo bài"
        >
          <form className="workflow-card form-stack" onSubmit={submit}>
            <h2>Thông tin bài viết</h2>
            <label>
              Chủ đề bài viết
              <input
                autoFocus
                value={title}
                onChange={(event) => setTitle(event.target.value)}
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
                onChange={(event) => setIntent(event.target.value)}
                disabled={busy}
              >
                <option value="informational">Chia sẻ kiến thức</option>
                <option value="commercial">So sánh và cân nhắc</option>
                <option value="navigational">Tìm hiểu thương hiệu</option>
                <option value="transactional">Tìm sản phẩm</option>
              </select>
            </label>
            <label>
              Nguồn nghiên cứu
              <select
                value={researchMode}
                onChange={(event) =>
                  setResearchMode(
                    event.target.value === "web" ? "web" : "library",
                  )
                }
                disabled={busy}
              >
                <option value="web" disabled={!data.research?.configured}>
                  Tìm nguồn mới trên web
                </option>
                <option value="library">
                  Kho nguồn đã lưu ({webSources.length})
                </option>
              </select>
            </label>
            {!sourceReady && (
              <div className="workflow-note">
                <p>
                  {researchMode === "web"
                    ? "Tìm kiếm web chưa sẵn sàng. Bạn có thể chọn kho nguồn đã lưu."
                    : "Thêm nguồn web để bắt đầu tạo bài."}
                </p>
                <button
                  type="button"
                  className="text-link"
                  onClick={onOpenSources}
                >
                  Mở nguồn tài liệu <ArrowRight size={14} />
                </button>
              </div>
            )}
            <details className="workflow-options">
              <summary>Hồ sơ dùng cho bài</summary>
              <dl className="workflow-context">
                <div>
                  <dt>Thương hiệu</dt>
                  <dd>{data.brand.name}</dd>
                </div>
                <div>
                  <dt>Người đọc</dt>
                  <dd>{data.brand.audience || "Chưa thiết lập"}</dd>
                </div>
                <div>
                  <dt>Giọng văn</dt>
                  <dd>{data.brand.voice || "Chưa thiết lập"}</dd>
                </div>
              </dl>
            </details>
            <p className="workflow-note">
              Folia dùng chủ đề, hồ sơ thương hiệu và nguồn liên quan để tạo bản
              thảo chờ duyệt.
            </p>
            {!aiReady && (
              <p className="workflow-note">
                Tạo bài bằng AI đang không khả dụng. Bạn có thể lưu thông tin để
                chạy sau.
              </p>
            )}
            {error && (
              <p className="error-inline" role="alert">
                {error}
              </p>
            )}
            <div className="workflow-actions">
              <button
                className="button button-primary"
                type="submit"
                name="action"
                value="run"
                disabled={busy || !connected || !aiReady || !sourceReady}
              >
                {busy ? (
                  <Loader2 size={15} className="spin" />
                ) : (
                  <Play size={15} />
                )}
                Tạo bản thảo
              </button>
              <button
                className="button button-secondary"
                type="submit"
                name="action"
                value="draft"
                disabled={busy || !connected}
              >
                Lưu bản nháp
              </button>
            </div>
          </form>
          <ArticleWorkflow />
        </aside>
        <section className="workflow-draft" aria-label="Bản thảo">
          <ArticleDraftPlaceholder running={busy} />
        </section>
      </div>
    </>
  );
}
