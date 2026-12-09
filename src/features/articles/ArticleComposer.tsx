import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  Check,
  ChevronDown,
  Loader2,
  MessageSquareText,
  Search,
  Sparkles,
  Tag,
  X,
} from "lucide-react";
import { api, currentNewsroomId } from "../../api";
import {
  isBackgroundPromptRunning,
  useBackgroundPromptJob,
} from "../prompt-generation/backgroundPromptJob";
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
  brand?: { name?: string; attributes?: { name?: string } };
  prompt_set?: { id?: string; topics?: string[]; prompts?: SavedPrompt[] };
};

const MAX_AUTO_TARGET_PROMPTS = 4;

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
  newsroomId,
  embedded = false,
  onCreated,
  onOpenSources,
  onOpenQuestions,
  onDirtyChange,
}: {
  data: Workspace;
  connected: boolean;
  newsroomId?: string;
  embedded?: boolean;
  onCreated: (article: Article) => void;
  onOpenSources: () => void;
  onOpenQuestions: () => void;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const [title, setTitle] = useState("");
  const [intent, setIntent] = useState<IntentId>("informational");
  const [intentOpen, setIntentOpen] = useState(false);
  const [selectedTopic, setSelectedTopic] = useState("");
  const [topicOpen, setTopicOpen] = useState(false);
  const [pickedPromptId, setPickedPromptId] = useState("");
  const [showTargetPreview, setShowTargetPreview] = useState(false);
  const [promptSearch, setPromptSearch] = useState("");
  const [showAllPrompts, setShowAllPrompts] = useState(false);
  const [browseOpen, setBrowseOpen] = useState(false);
  const researchMode: "web" | "library" = data.research?.configured ? "web" : "library";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [allPrompts, setAllPrompts] = useState<SavedPrompt[]>([]);
  const [availableTopics, setAvailableTopics] = useState<string[]>([]);
  const intentRef = useRef<HTMLDivElement>(null);
  const topicRef = useRef<HTMLDivElement>(null);
  const targetRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const sourceReady = !!data.research?.configured;
  const aiReady = !!data.ai?.configured;
  const brandName = data.brand.name?.trim() || "thương hiệu của bạn";
  const selectedIntent =
    INTENT_OPTIONS.find((item) => item.id === intent) ?? INTENT_OPTIONS[0];
  const dirty = !!title.trim() || !!selectedTopic || intent !== "informational";

  useEffect(() => {
    onDirtyChange?.(dirty);
    return () => onDirtyChange?.(false);
  }, [dirty, onDirtyChange]);

  useEffect(() => {
    if (!intentOpen && !topicOpen && !showTargetPreview) return;
    const onPointerDown = (event: PointerEvent) => {
      if (intentOpen && intentRef.current && !intentRef.current.contains(event.target as Node)) {
        setIntentOpen(false);
      }
      if (topicOpen && topicRef.current && !topicRef.current.contains(event.target as Node)) {
        setTopicOpen(false);
      }
      if (showTargetPreview && targetRef.current && !targetRef.current.contains(event.target as Node)) {
        setShowTargetPreview(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIntentOpen(false);
        setTopicOpen(false);
        setShowTargetPreview(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [intentOpen, topicOpen, showTargetPreview]);

  const activeRoomId = newsroomId || currentNewsroomId();
  const roomHeaders = newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined;
  const bgPromptJob = useBackgroundPromptJob(activeRoomId);
  const bgPromptRunning = isBackgroundPromptRunning(bgPromptJob);
  const [promptReload, setPromptReload] = useState(0);

  useEffect(() => {
    const onUpdated = (event: Event) => {
      const detail = (event as CustomEvent<{ roomId?: string }>).detail;
      if (!detail?.roomId || detail.roomId === activeRoomId) {
        setPromptReload((n) => n + 1);
      }
    };
    window.addEventListener("folio:prompts-updated", onUpdated);
    return () => window.removeEventListener("folio:prompts-updated", onUpdated);
  }, [activeRoomId]);

  useEffect(() => {
    const controller = new AbortController();
    api<SavedPromptInput[]>("/b04/inputs", {
      signal: controller.signal,
      ...(roomHeaders ? { headers: roomHeaders } : {}),
    })
      .then((items) => {
        if (controller.signal.aborted) return;
        const normalizedBrand = (data.brand.name || "").trim().toLowerCase();
        const matching = items.filter((item) => {
          if (item.origin === "fixture") return false;
          const itemBrand = (item.brand?.attributes?.name || item.brand?.name || "")
            .trim()
            .toLowerCase();
          return !normalizedBrand || !itemBrand || itemBrand === normalizedBrand;
        });

        const topics: string[] = [];
        const seenTopics = new Set<string>();
        const prompts: SavedPrompt[] = [];
        const seenTexts = new Set<string>();

        for (const item of matching) {
          for (const rawTopic of item.prompt_set?.topics ?? []) {
            const cleanTopic = rawTopic.trim();
            if (!cleanTopic) continue;
            const key = cleanTopic.toLowerCase();
            if (!seenTopics.has(key)) {
              seenTopics.add(key);
              topics.push(cleanTopic);
            }
          }
          for (const prompt of item.prompt_set?.prompts ?? []) {
            const cleanText = prompt?.text?.trim();
            if (!cleanText) continue;
            const textKey = cleanText.toLowerCase();
            if (seenTexts.has(textKey)) continue;
            seenTexts.add(textKey);
            const cleanTopic = prompt.topic?.trim();
            if (cleanTopic && !seenTopics.has(cleanTopic.toLowerCase())) {
              seenTopics.add(cleanTopic.toLowerCase());
              topics.push(cleanTopic);
            }
            prompts.push({
              id: prompt.id || `prompt-${prompts.length + 1}`,
              text: cleanText,
              intent: prompt.intent,
              topic: cleanTopic,
            });
          }
        }
        setAvailableTopics(topics);
        setAllPrompts(prompts);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setAvailableTopics([]);
          setAllPrompts([]);
        }
      });
    return () => controller.abort();
  }, [data.brand.name, activeRoomId, promptReload]);

  const topicCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const prompt of allPrompts) {
      if (!prompt.topic) continue;
      counts.set(prompt.topic, (counts.get(prompt.topic) ?? 0) + 1);
    }
    return counts;
  }, [allPrompts]);

  const linkedTargetPrompts = useMemo(() => {
    if (!selectedTopic && !pickedPromptId) return [];
    const picked = pickedPromptId
      ? allPrompts.find((item) => item.id === pickedPromptId)
      : undefined;
    const pool = selectedTopic
      ? allPrompts.filter((item) => item.topic === selectedTopic)
      : picked?.topic
        ? allPrompts.filter((item) => item.topic === picked.topic)
        : [];
    const sameIntent = pool.filter((item) => item.intent === intent);
    const otherIntent = pool.filter((item) => item.intent !== intent);
    const ordered = [
      ...(picked ? [picked] : []),
      ...sameIntent,
      ...otherIntent,
    ];
    const unique: SavedPrompt[] = [];
    const seen = new Set<string>();
    for (const item of ordered) {
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      unique.push(item);
      if (unique.length >= MAX_AUTO_TARGET_PROMPTS) break;
    }
    return unique;
  }, [allPrompts, intent, pickedPromptId, selectedTopic]);

  const filteredPrompts = useMemo(() => {
    const query = promptSearch.trim().toLowerCase();
    return allPrompts.filter((item) => {
      if (!showAllPrompts && selectedTopic && item.topic !== selectedTopic) return false;
      if (query) {
        const hay = `${item.text} ${item.topic || ""}`.toLowerCase();
        if (!hay.includes(query)) return false;
      }
      return true;
    });
  }, [allPrompts, promptSearch, selectedTopic, showAllPrompts]);

  function selectTopicFromDropdown(nextTopic: string) {
    const previousTopic = selectedTopic;
    setSelectedTopic(nextTopic);
    setPickedPromptId("");
    setShowAllPrompts(false);
    setTopicOpen(false);
    setError("");
    if (nextTopic && (!title.trim() || title.trim() === previousTopic)) {
      setTitle(nextTopic);
    } else if (!nextTopic && title.trim() === previousTopic) {
      setTitle("");
    }
    inputRef.current?.focus();
  }

  function pickPromptQuestion(item: SavedPrompt) {
    setTitle(item.text);
    setPickedPromptId(item.id);
    if (item.topic) setSelectedTopic(item.topic);
    if (isValidIntent(item.intent)) setIntent(item.intent);
    setError("");
    inputRef.current?.focus();
  }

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
      const targetPrompts =
        linkedTargetPrompts.length > 0
          ? linkedTargetPrompts.map((item, index) => ({
              id: item.id || `target-${index + 1}`,
              text: item.text,
            }))
          : undefined;
      const article = await api<Article>("/articles", {
        method: "POST",
        ...(roomHeaders ? { headers: roomHeaders } : {}),
        body: JSON.stringify({
          title: cleaned,
          intent,
          engine: "ai",
          researchMode,
          ...(targetPrompts ? { targetPrompts } : {}),
          run,
        }),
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
    void submitArticle(true);
  }

  const canRunNow = !busy && connected && aiReady && sourceReady && title.trim().length >= 8;
  const displayedPrompts = browseOpen ? filteredPrompts : filteredPrompts.slice(0, 3);

  return (
    <div className={`composer-shell${embedded ? " is-embedded" : ""}${browseOpen ? " is-browsing" : ""}`}>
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
              onClick={() => {
                setTopicOpen(false);
                setIntentOpen((open) => !open);
              }}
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
            if (pickedPromptId) setPickedPromptId("");
            if (error) setError("");
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              if (aiReady && sourceReady) void submitArticle(true);
            }
          }}
          placeholder="Nhập chủ đề hoặc câu hỏi khách hàng muốn giải đáp…"
          maxLength={180}
          disabled={busy}
          autoFocus
        />

        <div className="composer-toolbar">
          <div className="composer-toolbar-left">
            {availableTopics.length > 0 && (
              <div className="composer-topic-picker" ref={topicRef}>
                <button
                  type="button"
                  className={`composer-topic-btn${selectedTopic ? " is-selected" : ""}${topicOpen ? " is-open" : ""}`}
                  aria-haspopup="menu"
                  aria-expanded={topicOpen}
                  aria-label="Chọn chủ đề trọng tâm"
                  disabled={busy}
                  onClick={() => {
                    setIntentOpen(false);
                    setShowTargetPreview(false);
                    setTopicOpen((open) => !open);
                  }}
                >
                  <Tag size={12} aria-hidden="true" />
                  <span className="composer-topic-btn-label">
                    {selectedTopic || "Tất cả chủ đề"}
                  </span>
                  <ChevronDown size={13} className="composer-intent-caret" aria-hidden="true" />
                </button>
                {topicOpen && (
                  <div className="composer-topic-menu" role="menu" aria-label="Chọn chủ đề từ bộ câu hỏi">
                    <button
                      type="button"
                      role="menuitem"
                      className={`composer-intent-option${!selectedTopic ? " is-active" : ""}`}
                      onClick={() => selectTopicFromDropdown("")}
                    >
                      <span>
                        <strong>Chủ đề tự nhập</strong>
                        <small>Tự gõ chủ đề hoặc chọn bất kỳ câu hỏi nào bên dưới</small>
                      </span>
                      {!selectedTopic && <Check size={14} aria-hidden="true" />}
                    </button>
                    {availableTopics.map((topic) => {
                      const active = topic === selectedTopic;
                      const count = topicCounts.get(topic) ?? 0;
                      return (
                        <button
                          key={topic}
                          type="button"
                          role="menuitem"
                          className={`composer-intent-option${active ? " is-active" : ""}`}
                          onClick={() => selectTopicFromDropdown(topic)}
                        >
                          <span>
                            <strong>{topic}</strong>
                            {count > 0 && <small>{count} câu hỏi khách hàng</small>}
                          </span>
                          {active && <Check size={14} aria-hidden="true" />}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {linkedTargetPrompts.length > 0 && (
              <div className="composer-target-wrap" ref={targetRef}>
                <button
                  type="button"
                  className={`composer-target-pill${showTargetPreview ? " is-open" : ""}`}
                  aria-expanded={showTargetPreview}
                  aria-haspopup="dialog"
                  onClick={() => {
                    setIntentOpen(false);
                    setTopicOpen(false);
                    setShowTargetPreview((open) => !open);
                  }}
                  title="Xem nhóm câu hỏi mục tiêu tự động gắn cho bài viết"
                >
                  <Sparkles size={12} aria-hidden="true" />
                  <span>{linkedTargetPrompts.length} câu mục tiêu</span>
                </button>
                {showTargetPreview && (
                  <div className="composer-target-popover" role="dialog" aria-label="Nhóm câu hỏi mục tiêu">
                    <div className="composer-target-popover-head">
                      <strong>{linkedTargetPrompts.length} câu hỏi mục tiêu</strong>
                      <button
                        type="button"
                        className="composer-target-clear"
                        title="Bỏ chọn chủ đề và câu hỏi mục tiêu"
                        aria-label="Bỏ chọn chủ đề và câu hỏi mục tiêu"
                        onClick={() => {
                          setSelectedTopic("");
                          setPickedPromptId("");
                          setShowTargetPreview(false);
                        }}
                      >
                        <X size={13} aria-hidden="true" />
                      </button>
                    </div>
                    <p className="composer-target-popover-hint">
                      Folia dùng nhóm câu này để nghiên cứu nguồn và trả lời trực tiếp trong bài.
                    </p>
                    <ul className="composer-target-list">
                      {linkedTargetPrompts.map((item) => (
                        <li key={item.id}>{item.text}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="composer-actions">
            <span className="composer-kbd-hint">Enter để tạo</span>
            <button
              type="submit"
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
              <span>Tìm kiếm web chưa sẵn sàng. Kiểm tra cấu hình nguồn tìm kiếm để bắt đầu tạo bản thảo.</span>
              <button type="button" className="text-link" onClick={onOpenSources}>
                Kho tri thức <ArrowRight size={13} aria-hidden="true" />
              </button>
            </div>
          )}
          {!aiReady && (
            <div className="composer-notice">
              <span>Tạo bài bằng AI chưa sẵn sàng. Kiểm tra cấu hình AI trước khi tạo bản thảo.</span>
            </div>
          )}
        </div>
      )}

      <section
        className={`composer-suggestions${browseOpen ? " is-expanded" : " is-compact"}`}
        aria-label="Chọn từ bộ câu hỏi khách hàng"
      >
        <div className="composer-suggestions-bar">
          <div className="composer-suggestions-head">
            <Sparkles size={13} aria-hidden="true" />
            <span>
              {allPrompts.length > 0
                ? browseOpen
                  ? `Bộ câu hỏi khách hàng (${filteredPrompts.length}/${allPrompts.length})`
                  : selectedTopic
                    ? `Gợi ý trong chủ đề (${filteredPrompts.length} câu)`
                    : "Gợi ý từ bộ câu hỏi khách hàng"
                : "Gợi ý chủ đề"}
            </span>
          </div>

          {allPrompts.length > 0 && (
            <div className="composer-suggestions-tools">
              {browseOpen && selectedTopic && (
                <button
                  type="button"
                  className={`composer-filter-toggle${showAllPrompts ? " is-active" : ""}`}
                  onClick={() => setShowAllPrompts((value) => !value)}
                >
                  {showAllPrompts ? "Đang xem tất cả" : `Xem cả ${allPrompts.length} câu`}
                </button>
              )}
              {browseOpen && (
                <label className="composer-search-box">
                  <Search size={13} aria-hidden="true" />
                  <input
                    type="search"
                    value={promptSearch}
                    onChange={(event) => setPromptSearch(event.target.value)}
                    placeholder="Lọc câu hỏi…"
                    aria-label="Lọc câu hỏi khách hàng"
                  />
                </label>
              )}
              {allPrompts.length > 3 && (
                <button
                  type="button"
                  className="composer-browse-toggle"
                  aria-expanded={browseOpen}
                  onClick={() => {
                    setBrowseOpen((open) => {
                      if (open) setPromptSearch("");
                      return !open;
                    });
                  }}
                >
                  {browseOpen ? "Thu gọn" : `Xem tất cả (${allPrompts.length})`}
                </button>
              )}
            </div>
          )}
        </div>

        {allPrompts.length > 0 ? (
          displayedPrompts.length > 0 ? (
            <ul className={`composer-suggestion-list${browseOpen ? " is-scrollable" : " is-quiet"}`}>
              {displayedPrompts.map((item) => {
                const intentInfo = INTENT_OPTIONS.find((opt) => opt.id === item.intent);
                const active = pickedPromptId === item.id;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      className={`composer-suggestion-item${active ? " is-selected" : ""}`}
                      onClick={() => pickPromptQuestion(item)}
                    >
                      <span className="composer-suggestion-copy">
                        <strong>{item.text}</strong>
                        {browseOpen && (item.topic || intentInfo) && (
                          <small>
                            {[item.topic, intentInfo?.label].filter(Boolean).join(" · ")}
                          </small>
                        )}
                      </span>
                      {active ? (
                        <Check size={14} aria-hidden="true" />
                      ) : (
                        <ArrowUpRight size={14} aria-hidden="true" />
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : (
            <div className="composer-suggestion-empty">
              <div className="composer-suggestion-empty-copy">
                <strong>Không có câu hỏi khớp bộ lọc hiện tại</strong>
                <p>Xóa từ khóa tìm kiếm hoặc xem toàn bộ {allPrompts.length} câu hỏi đã tạo.</p>
              </div>
              <button
                type="button"
                className="button button-secondary"
                onClick={() => {
                  setPromptSearch("");
                  setShowAllPrompts(true);
                }}
              >
                Xem tất cả ({allPrompts.length})
              </button>
            </div>
          )
        ) : (
          <div className="composer-suggestion-empty">
            <span className="composer-suggestion-icon" aria-hidden="true">
              {bgPromptRunning ? (
                <Loader2 size={16} className="spin" />
              ) : (
                <MessageSquareText size={16} />
              )}
            </span>
            <div className="composer-suggestion-empty-copy">
              <strong>
                {bgPromptRunning
                  ? `Đang sinh câu hỏi khách hàng cho ${brandName} ở nền…`
                  : `Chưa có danh sách câu hỏi khách hàng cho ${brandName}`}
              </strong>
              <p>
                {bgPromptRunning
                  ? `${bgPromptJob?.label || "Đang xử lý…"} Gợi ý chủ đề sẽ tự hiện ngay khi hoàn tất.`
                  : "Tạo bộ câu hỏi khách hàng thường hỏi AI để Folia gợi ý đúng chủ đề bài viết ngay tại đây."}
              </p>
            </div>
            <button
              type="button"
              className="button button-secondary"
              onClick={onOpenQuestions}
            >
              {bgPromptRunning ? "Xem tiến độ" : "Tạo câu hỏi"}{" "}
              <ArrowRight size={14} aria-hidden="true" />
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
