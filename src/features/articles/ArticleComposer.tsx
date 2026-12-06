import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronDown,
  FileText,
  Globe2,
  Loader2,
  MessageSquareText,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { api, post } from "../../api";
import type { Article, Workspace } from "../../types";
import "./article-composer.css";

type IntentId = "informational" | "commercial" | "navigational" | "transactional";

const INTENT_OPTIONS: { id: IntentId; label: string; hint: string }[] = [
  { id: "informational", label: "Chia sẻ kiến thức", hint: "Hướng dẫn, giải đáp câu hỏi" },
  { id: "commercial", label: "So sánh và cân nhắc", hint: "Đánh giá, so sánh lựa chọn" },
  { id: "navigational", label: "Tìm hiểu thương hiệu", hint: "Giới thiệu, câu chuyện thương hiệu" },
  { id: "transactional", label: "Tìm sản phẩm", hint: "Tư vấn chọn mua sản phẩm" },
];

type SavedPrompt = {
  id: string;
  text: string;
  intent?: string;
  topic?: string;
};

type SavedPromptInput = {
  key: string;
  origin: string;
  brand?: { name?: string };
  prompt_set?: { topics?: string[]; prompts?: SavedPrompt[] };
};

function isValidIntent(value?: string): value is IntentId {
  return (
    value === "informational" ||
    value === "commercial" ||
    value === "navigational" ||
    value === "transactional"
  );
}

export default function ArticleComposer({
  data,
  connected,
  onCreated,
  onOpenSources,
  onOpenQuestions,
  onDirtyChange,
}: {
  data: Workspace;
  connected: boolean;
  onCreated: (article: Article) => void;
  onOpenSources: () => void;
  onOpenQuestions: () => void;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const [title, setTitle] = useState("");
  const [objectives, setObjectives] = useState("");
  const [intent, setIntent] = useState<IntentId>("informational");
  const [intentOpen, setIntentOpen] = useState(false);
  const [researchMode, setResearchMode] = useState<"web" | "library">(
    data.research?.configured ? "web" : "library",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [suggestions, setSuggestions] = useState<SavedPrompt[]>([]);
  const intentRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const webSources = data.sources.filter((source) => source.origin === "web" && source.sourceKind === "brand_material");
  const sourceReady =
    researchMode === "web"
      ? !!data.research?.configured
      : webSources.length > 0;
  const aiReady = !!data.ai?.configured;
  const brandName = data.brand.name?.trim() || "thương hiệu của bạn";
  const selectedIntent =
    INTENT_OPTIONS.find((item) => item.id === intent) ?? INTENT_OPTIONS[0];
  const dirty = !!title.trim() || !!objectives.trim() || intent !== "informational";

  useEffect(() => {
    onDirtyChange?.(dirty);
    return () => onDirtyChange?.(false);
  }, [dirty, onDirtyChange]);

  useEffect(() => {
    if (!intentOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (intentRef.current && !intentRef.current.contains(event.target as Node)) {
        setIntentOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIntentOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [intentOpen]);

  useEffect(() => {
    const controller = new AbortController();
    api<SavedPromptInput[]>("/b04/inputs", { signal: controller.signal })
      .then((items) => {
        if (controller.signal.aborted) return;
        const normalizedBrand = (data.brand.name || "").trim().toLowerCase();
        const matching = items.filter((item) => {
          if (item.origin === "fixture") return false;
          const itemBrand = (item.brand?.name || "").trim().toLowerCase();
          return !normalizedBrand || !itemBrand || itemBrand === normalizedBrand;
        });
        const prompts = matching
          .flatMap((item) => item.prompt_set?.prompts ?? [])
          .filter((item) => !!item?.text?.trim())
          .slice(0, 4);
        setSuggestions(prompts);
      })
      .catch(() => {
        if (!controller.signal.aborted) setSuggestions([]);
      });
    return () => controller.abort();
  }, [data.brand.name]);

  async function submitArticle(run: boolean) {
    if (busy || !connected) return;
    const cleaned = title.trim();
    if (cleaned.length < 8) {
      setError("Nhập chủ đề bài viết ít nhất 8 ký tự.");
      inputRef.current?.focus();
      return;
    }
    if (run && (!aiReady || !sourceReady)) return;
    setBusy(true);
    setError("");
    try {
      const article = await post<Article>("/articles", {
        title: cleaned,
        intent,
        engine: "ai",
        researchMode,
        ...(objectives.trim() ? { targetPrompts: objectives.split(/\r?\n/)
          .map((text) => text.trim()).filter(Boolean)
          .map((text, index) => ({ id: `objective-${index + 1}`, text })) } : {}),
        run,
      });
      onDirtyChange?.(false);
      onCreated(article);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent)
      .submitter as HTMLButtonElement | null;
    const run = submitter?.value !== "draft";
    void submitArticle(run);
  }

  const canRunNow = !busy && connected && aiReady && sourceReady && title.trim().length >= 8;

  return (
    <div className="composer-shell">
      <ol className="composer-stepper" aria-label="Quy trình tạo bài viết">
        <li className="is-active">
          <Sparkles size={13} aria-hidden="true" />
          <span>Chủ đề</span>
        </li>
        <li className="composer-stepper-line" aria-hidden="true" />
        <li>
          <SlidersHorizontal size={13} aria-hidden="true" />
          <span>Dàn ý và nguồn</span>
        </li>
        <li className="composer-stepper-line" aria-hidden="true" />
        <li>
          <FileText size={13} aria-hidden="true" />
          <span>Soạn thảo</span>
        </li>
      </ol>

      <header className="composer-head">
        <h2>Bạn muốn viết về chủ đề gì?</h2>
        <p>
          Folia sẽ nghiên cứu nguồn, lập dàn ý và soạn bản thảo theo đúng giọng thương hiệu {brandName}.
        </p>
      </header>

      <form className="composer-box" onSubmit={handleFormSubmit}>
        <div className="composer-sentence-row">
          <span className="composer-sentence-text">Viết bài</span>

          <div className="composer-intent" ref={intentRef}>
            <button
              type="button"
              className={`composer-intent-btn${intentOpen ? " is-open" : ""}`}
              aria-haspopup="menu"
              aria-expanded={intentOpen}
              disabled={busy}
              onClick={() => setIntentOpen((open) => !open)}
            >
              <span>{selectedIntent.label}</span>
              <ChevronDown size={13} className="composer-intent-caret" aria-hidden="true" />
            </button>
            {intentOpen && (
              <div className="composer-intent-menu" role="menu" aria-label="Chọn mục đích nội dung">
                {INTENT_OPTIONS.map((option) => {
                  const active = option.id === intent;
                  return (
                    <button
                      key={option.id}
                      type="button"
                      role="menuitem"
                      className={`composer-intent-option${active ? " is-active" : ""}`}
                      onClick={() => {
                        setIntent(option.id);
                        setIntentOpen(false);
                        inputRef.current?.focus();
                      }}
                    >
                      <span>
                        <strong>{option.label}</strong>
                        <small>{option.hint}</small>
                      </span>
                      {active && <Check size={14} aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <span className="composer-sentence-text">về</span>
        </div>

        <label className="sr-only" htmlFor="article-composer-topic">
          Chủ đề bài viết
        </label>
        <textarea
          id="article-composer-topic"
          ref={inputRef}
          className="composer-textarea"
          rows={2}
          value={title}
          onChange={(event) => {
            setTitle(event.target.value);
            if (error) setError("");
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void submitArticle(aiReady && sourceReady);
            }
          }}
          placeholder="Nhập chủ đề hoặc câu hỏi khách hàng muốn giải đáp…"
          maxLength={180}
          disabled={busy}
          autoFocus
        />

        <label
          htmlFor="article-composer-objectives"
          style={{ display: "block", marginLeft: 16 }}
        >
          Mục tiêu nghiên cứu
        </label>
        <textarea
          id="article-composer-objectives"
          className="composer-textarea"
          rows={3}
          value={objectives}
          onChange={(event) => setObjectives(event.target.value)}
          placeholder="Nhập mỗi câu hỏi mục tiêu trên một dòng…"
          aria-describedby="article-composer-objectives-hint"
          disabled={busy}
        />
        <small
          id="article-composer-objectives-hint"
          style={{ display: "block", marginLeft: 16 }}
        >
          Mỗi câu hỏi sinh một truy vấn nghiên cứu tương ứng.
        </small>
        <div className="composer-toolbar">
          <div className="composer-sources" role="group" aria-label="Nguồn nghiên cứu">
            <button
              type="button"
              className={`composer-source-chip${researchMode === "web" ? " is-active" : ""}`}
              disabled={busy || !data.research?.configured}
              onClick={() => setResearchMode("web")}
              title={
                data.research?.configured
                  ? "Tự động tìm thêm nguồn mới trên web"
                  : "Tìm kiếm web chưa được cấu hình"
              }
            >
              <Globe2 size={13} aria-hidden="true" />
              <span>Tìm trên web</span>
            </button>
            <button
              type="button"
              className={`composer-source-chip${researchMode === "library" ? " is-active" : ""}`}
              disabled={busy}
              onClick={() => setResearchMode("library")}
            >
              <BookOpen size={13} aria-hidden="true" />
              <span>Tài liệu thương hiệu ({webSources.length})</span>
            </button>
          </div>

          <div className="composer-actions">
            <span className="composer-kbd-hint">Enter để tạo</span>
            <button
              type="submit"
              name="action"
              value="draft"
              className="button button-secondary composer-draft-btn"
              disabled={busy || !connected || title.trim().length < 8}
            >
              Lưu nháp
            </button>
            <button
              type="submit"
              name="action"
              value="run"
              className="button button-primary composer-send-btn"
              disabled={!canRunNow}
              title="Tạo bản thảo bằng AI"
            >
              {busy ? (
                <Loader2 size={15} className="spin" aria-hidden="true" />
              ) : (
                <ArrowUp size={15} aria-hidden="true" />
              )}
              <span>Tạo bản thảo</span>
            </button>
          </div>
        </div>
      </form>

      {(!sourceReady || !aiReady || error) && (
        <div className="composer-notices">
          {error && (
            <p className="error-inline" role="alert">
              {error}
            </p>
          )}
          {!sourceReady && (
            <div className="composer-notice">
              <span>
                {researchMode === "web"
                  ? "Tìm kiếm web chưa sẵn sàng. Bạn có thể chọn tài liệu thương hiệu hoặc lưu nháp trước."
                  : "Lưu nháp trước để thêm nguồn riêng cho bài, hoặc thu thập tài liệu thương hiệu."}
              </span>
              <button type="button" className="text-link" onClick={onOpenSources}>
                Quản lý nguồn <ArrowRight size={13} aria-hidden="true" />
              </button>
            </div>
          )}
          {!aiReady && (
            <div className="composer-notice">
              <span>Tạo bài bằng AI chưa sẵn sàng. Bạn vẫn có thể bấm Lưu nháp để chạy sau.</span>
            </div>
          )}
        </div>
      )}

      <section className="composer-suggestions" aria-label="Gợi ý chủ đề bài viết">
        <div className="composer-suggestions-head">
          <Sparkles size={13} aria-hidden="true" />
          <span>Gợi ý chủ đề</span>
        </div>

        {suggestions.length > 0 ? (
          <ul className="composer-suggestion-list">
            {suggestions.map((item) => {
              const intentInfo = INTENT_OPTIONS.find((opt) => opt.id === item.intent);
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    className="composer-suggestion-item"
                    onClick={() => {
                      setTitle(item.text);
                      if (isValidIntent(item.intent)) setIntent(item.intent);
                      setError("");
                      inputRef.current?.focus();
                    }}
                  >
                    <span className="composer-suggestion-copy">
                      <strong>{item.text}</strong>
                      {(item.topic || intentInfo) && (
                        <small>
                          {[item.topic, intentInfo?.label].filter(Boolean).join(" · ")}
                        </small>
                      )}
                    </span>
                    <ArrowUpRight size={15} aria-hidden="true" />
                  </button>
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="composer-suggestion-empty">
            <span className="composer-suggestion-icon" aria-hidden="true">
              <MessageSquareText size={16} />
            </span>
            <div className="composer-suggestion-empty-copy">
              <strong>Chưa có danh sách câu hỏi khách hàng cho {brandName}</strong>
              <p>
                Tạo bộ câu hỏi khách hàng thường hỏi AI để Folia gợi ý đúng chủ đề bài viết ngay tại đây.
              </p>
            </div>
            <button
              type="button"
              className="button button-secondary"
              onClick={onOpenQuestions}
            >
              Tạo câu hỏi <ArrowRight size={14} aria-hidden="true" />
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
