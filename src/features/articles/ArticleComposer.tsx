import { useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";
import {
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  CalendarDays,
  Check,
  ChevronDown,
  CircleHelp,
  Loader2,
  Lock,
  MessageSquareText,
  PanelLeftClose,
  Sparkles,
  X,
} from "lucide-react";
import { api, currentNewsroomId } from "../../api";
import { notifyToast } from "../../components/ToastHost";
import {
  MIN_PROMPTS_TO_WRITE,
  useNewsroomSetup,
} from "../dashboard/useNewsroomSetup";
import {
  isBackgroundPromptRunning,
  useBackgroundPromptJob,
} from "../prompt-generation/backgroundPromptJob";
import { primePromptKeyCache } from "./ContentCalendar";
import HomeMascotLounge from "./HomeMascotLounge";
import { launchMascotsToArticle } from "./mascotFlight";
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
  displayName,
  role,
  activeDrawer = null,
  brandVoice,
  brandAudience,
  sourceCount,
  calendarCount = 0,
  runningCalendarCount = 0,
  suggestionsOpen: controlledSuggestionsOpen,
  suggestionsPortal,
  onToggleSuggestions,
  onCloseSuggestions,
  mobileViewport = false,
  onCreated,
  onOpenArticle,
  onOpenCalendarList,
  onOpenSources,
  onOpenQuestions,
  onOpenCalendar,
  onDirtyChange,
}: {
  data: Workspace;
  connected: boolean;
  newsroomId?: string;
  embedded?: boolean;
  displayName?: string;
  role?: string;
  activeDrawer?: "suggestions" | "profile" | "activity" | "calendar" | null;
  brandVoice?: string;
  brandAudience?: string;
  sourceCount?: number;
  calendarCount?: number;
  runningCalendarCount?: number;
  suggestionsOpen?: boolean;
  suggestionsPortal?: HTMLElement | null;
  onToggleSuggestions?: () => void;
  onCloseSuggestions?: () => void;
  mobileViewport?: boolean;
  onCreated: (article: Article) => void;
  onOpenArticle?: (articleId: string) => void;
  onOpenCalendarList?: () => void;
  onOpenSources: () => void;
  onOpenQuestions: () => void;
  onOpenCalendar?: () => void;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const [title, setTitle] = useState("");
  const [intent, setIntent] = useState<IntentId>("informational");
  const [intentOpen, setIntentOpen] = useState(false);
  const [selectedTopic, setSelectedTopic] = useState("");
  const [expandedTopics, setExpandedTopics] = useState<Set<string>>(() => new Set());
  const [localSuggestionsOpen, setLocalSuggestionsOpen] = useState(false);
  const [pickedPromptId, setPickedPromptId] = useState("");
  const [additionalPromptIds, setAdditionalPromptIds] = useState<string[]>([]);
  const [showTargetPreview, setShowTargetPreview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [allPrompts, setAllPrompts] = useState<SavedPrompt[]>([]);
  const [availableTopics, setAvailableTopics] = useState<string[]>([]);
  const intentRef = useRef<HTMLDivElement>(null);
  const targetRef = useRef<HTMLDivElement>(null);
  const targetButtonRef = useRef<HTMLButtonElement>(null);
  const targetPopoverRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const isControlledSuggestions = typeof controlledSuggestionsOpen === "boolean" && Boolean(onToggleSuggestions);
  const suggestionsOpen = isControlledSuggestions ? controlledSuggestionsOpen : localSuggestionsOpen;
  const toggleSuggestions = () => {
    setIntentOpen(false);
    setShowTargetPreview(false);
    if (isControlledSuggestions) onToggleSuggestions?.();
    else setLocalSuggestionsOpen((open) => !open);
  };
  const closeSuggestions = () => {
    if (isControlledSuggestions) onCloseSuggestions?.();
    else setLocalSuggestionsOpen(false);
  };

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
    if (!intentOpen && !showTargetPreview) return;
    const onPointerDown = (event: PointerEvent) => {
      if (intentOpen && intentRef.current && !intentRef.current.contains(event.target as Node)) {
        setIntentOpen(false);
      }
      if (showTargetPreview && targetRef.current && !targetRef.current.contains(event.target as Node)) {
        setShowTargetPreview(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        if (showTargetPreview) {
          targetButtonRef.current?.focus();
        }
        setIntentOpen(false);
        setShowTargetPreview(false);
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [intentOpen, showTargetPreview]);

  useLayoutEffect(() => {
    if (!showTargetPreview) return;
    const panel = targetPopoverRef.current;
    if (!panel) return;
    const place = () => {
      const anchor = targetRef.current?.getBoundingClientRect();
      if (!anchor) return;
      const width = Math.min(440, window.innerWidth - 32);
      const belowSpace = window.innerHeight - anchor.bottom - 24;
      const aboveSpace = anchor.top - 24;
      const openBelow = belowSpace >= 300 || belowSpace >= aboveSpace;
      panel.style.width = `${width}px`;
      panel.style.maxHeight = `${Math.min(520, Math.max(280, openBelow ? belowSpace : aboveSpace), window.innerHeight - 32)}px`;
      const height = panel.getBoundingClientRect().height;
      const top = Math.max(16, Math.min(openBelow ? anchor.bottom + 8 : anchor.top - height - 8, window.innerHeight - height - 16));
      panel.style.left = `${Math.max(16, Math.min(anchor.left, window.innerWidth - width - 16))}px`;
      panel.style.top = `${top}px`;
    };
    place();
    panel.focus({ preventScroll: true });
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [showTargetPreview]);

  function closeTargetPreview() {
    setShowTargetPreview(false);
    targetButtonRef.current?.focus();
  }

  const activeRoomId = newsroomId || currentNewsroomId();
  const roomHeaders = newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined;
  const bgPromptJob = useBackgroundPromptJob(activeRoomId);
  const bgPromptRunning = isBackgroundPromptRunning(bgPromptJob);
  const [promptReload, setPromptReload] = useState(0);
  const setup = useNewsroomSetup(activeRoomId, data);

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
        primePromptKeyCache(activeRoomId ?? undefined, items[0]?.key || "");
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

  const topicGroups = useMemo(() => {
    const byTopic = new Map<string, SavedPrompt[]>();
    for (const topic of availableTopics) {
      byTopic.set(topic, []);
    }
    const uncategorized: SavedPrompt[] = [];
    for (const prompt of allPrompts) {
      if (prompt.topic) {
        const list = byTopic.get(prompt.topic);
        if (list) list.push(prompt);
        else byTopic.set(prompt.topic, [prompt]);
      } else {
        uncategorized.push(prompt);
      }
    }
    const groups: { key: string; label: string; prompts: SavedPrompt[] }[] = [];
    for (const [topic, prompts] of byTopic.entries()) {
      if (prompts.length > 0) {
        groups.push({ key: topic, label: topic, prompts });
      }
    }
    if (uncategorized.length > 0) {
      groups.push({ key: "__other__", label: "Chủ đề khác", prompts: uncategorized });
    }
    return groups;
  }, [allPrompts, availableTopics]);

  const linkedTargetPrompts = useMemo(() => {
    const picked = pickedPromptId
      ? allPrompts.find((item) => item.id === pickedPromptId)
      : undefined;
    return [
      ...(picked ? [picked] : title.trim() ? [{ id: "topic", text: title.trim() }] : []),
      ...allPrompts.filter((item) => item.id !== pickedPromptId && additionalPromptIds.includes(item.id)),
    ];
  }, [allPrompts, additionalPromptIds, pickedPromptId, title]);

  const secondaryPrompts = allPrompts.filter((item) =>
    item.id !== pickedPromptId && (!selectedTopic || item.topic === selectedTopic),
  );

  function toggleTopicGroup(topicKey: string) {
    setExpandedTopics((prev) => {
      const next = new Set(prev);
      if (next.has(topicKey)) next.delete(topicKey);
      else next.add(topicKey);
      return next;
    });
  }

  function pickPromptQuestion(item: SavedPrompt) {
    setTitle(item.text);
    setPickedPromptId(item.id);
    setAdditionalPromptIds([]);
    setSelectedTopic(item.topic || "");
    if (isValidIntent(item.intent)) setIntent(item.intent);
    setError("");
    if (mobileViewport) closeSuggestions();
    inputRef.current?.focus();
  }

  async function submitArticle() {
    if (busy || !connected) return;
    if (!promptReady) {
      setError(`Cần hoàn tất tối thiểu ${MIN_PROMPTS_TO_WRITE} câu hỏi khách hàng trước khi tạo bài viết.`);
      return;
    }
    const cleaned = title.trim();
    if (cleaned.length < 8) {
      setError("Nhập chủ đề bài viết ít nhất 8 ký tự.");
      inputRef.current?.focus();
      return;
    }
    if (!aiReady || !sourceReady) return;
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
          researchMode: "web",
          ...(targetPrompts ? { targetPrompts } : {}),
          run: true,
        }),
      });
      onDirtyChange?.(false);
      launchMascotsToArticle();
      notifyToast({
        message: "Đã bắt đầu tạo bản thảo. Các bé đang tiếp nhận yêu cầu.",
        tone: "ok",
      });
      onCreated(article);
    } catch (err) {
      const msg = (err as Error).message;
      setError(msg);
      notifyToast({ message: msg, tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  function handleFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitArticle();
  }

  const promptReady = allPrompts.length >= MIN_PROMPTS_TO_WRITE;
  const composerLocked = !promptReady;
  const canRunNow = !busy && connected && aiReady && sourceReady && promptReady && title.trim().length >= 8;

  const suggestionsPanelContent = promptReady ? (
    <aside
      id="workspace-home-suggestions"
      className="workspace-home-profile is-side workspace-home-suggestions"
      aria-labelledby="workspace-home-suggestions-title"
    >
      <div className="workspace-home-profile-top">
        <h2 id="workspace-home-suggestions-title" className="workspace-home-section-label">
          <Sparkles size={14} aria-hidden="true" />
          <span>Gợi ý chủ đề</span>
          <span className="home-suggestions-count">{allPrompts.length}</span>
        </h2>
        <button
          type="button"
          className="workspace-home-profile-close"
          aria-label="Đóng gợi ý chủ đề"
          title="Thu gọn"
          onClick={closeSuggestions}
        >
          <PanelLeftClose size={15} aria-hidden="true" />
        </button>
      </div>

      <div className="home-suggestions-groups" role="list" aria-label="Danh sách chủ đề gợi ý">
        {topicGroups.map((group) => {
          const isOpen = expandedTopics.has(group.key);
          const hasPicked = group.prompts.some((item) => item.id === pickedPromptId);
          return (
            <div
              key={group.key}
              role="listitem"
              className={`home-suggestions-group${isOpen ? " is-open" : ""}${hasPicked ? " has-selected" : ""}`}
            >
              <button
                type="button"
                className="home-suggestions-group-toggle"
                aria-expanded={isOpen}
                onClick={() => toggleTopicGroup(group.key)}
              >
                <span className="home-suggestions-group-label">{group.label}</span>
                <span className="home-suggestions-group-meta">
                  <span className="home-suggestions-group-count">{group.prompts.length}</span>
                  <ChevronDown size={14} className="home-suggestions-group-chevron" aria-hidden="true" />
                </span>
              </button>
              <div className="home-suggestions-group-panel" inert={!isOpen}>
                <div className="home-suggestions-group-inner">
                  <ul className="home-suggestions-list">
                    {group.prompts.map((item) => {
                      const intentInfo = INTENT_OPTIONS.find((opt) => opt.id === item.intent);
                      const active = pickedPromptId === item.id;
                      return (
                        <li key={item.id}>
                          <button
                            type="button"
                            className={`home-suggestions-item${active ? " is-selected" : ""}`}
                            onClick={() => pickPromptQuestion(item)}
                          >
                            <span className="home-suggestions-item-copy">
                              <strong>{item.text}</strong>
                              {intentInfo && <small>{intentInfo.label}</small>}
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
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </aside>
  ) : null;

  return (
    <div className={`composer-shell${embedded ? " is-embedded" : ""}`}>
      {suggestionsPortal && suggestionsPanelContent
        ? createPortal(suggestionsPanelContent, suggestionsPortal)
        : null}
      <header className="composer-head">
        <h2>Bạn muốn viết về chủ đề gì?</h2>
        <p>
          Folia sẽ nghiên cứu nguồn, lập dàn ý và soạn bản thảo theo đúng giọng thương hiệu {brandName}.
        </p>
      </header>

      <form className={`composer-box${composerLocked ? " is-locked" : ""}`} onSubmit={handleFormSubmit}>
        <div className="composer-sentence-row">
          <span className="composer-sentence-text">Viết bài</span>

          <div className="composer-intent" ref={intentRef}>
            <button
              type="button"
              className={`composer-intent-btn${intentOpen ? " is-open" : ""}`}
              aria-haspopup="menu"
              aria-expanded={intentOpen}
              disabled={busy || composerLocked}
              onClick={() => {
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
            setAdditionalPromptIds([]);
            if (error) setError("");
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !window.matchMedia("(pointer: coarse)").matches) {
              event.preventDefault();
              if (aiReady && sourceReady && promptReady) void submitArticle();
            }
          }}
          placeholder={
            composerLocked
              ? bgPromptRunning
                ? `Đang sinh bộ câu hỏi khách hàng… Khung tạo bài sẽ mở ngay khi đủ ${MIN_PROMPTS_TO_WRITE} câu.`
                : `Cần hoàn tất tối thiểu ${MIN_PROMPTS_TO_WRITE} câu hỏi khách hàng trước khi tạo bài viết…`
              : "Nhập chủ đề hoặc câu hỏi khách hàng muốn giải đáp…"
          }
          maxLength={180}
          disabled={busy || composerLocked}
          autoFocus={!composerLocked}
        />

        <div className="composer-toolbar">
          <div className="composer-toolbar-left">
            {composerLocked && (
              <span className="composer-lock-pill" role="status">
                {bgPromptRunning ? (
                  <Loader2 size={12} className="spin" aria-hidden="true" />
                ) : (
                  <Lock size={12} aria-hidden="true" />
                )}
                <span>
                  {bgPromptRunning
                    ? `Đang tạo câu hỏi (${bgPromptJob?.progress ?? 0}%)`
                    : `Đã có ${allPrompts.length}/${MIN_PROMPTS_TO_WRITE} câu hỏi`}
                </span>
              </span>
            )}
            {!composerLocked && allPrompts.length > 0 && (
              <button
                type="button"
                className={`composer-topic-btn${suggestionsOpen ? " is-selected is-open" : ""}`}
                aria-expanded={suggestionsOpen}
                aria-controls="workspace-home-suggestions"
                disabled={busy}
                onClick={toggleSuggestions}
              >
                {suggestionsOpen ? (
                  <PanelLeftClose size={13} aria-hidden="true" />
                ) : (
                  <Sparkles size={13} aria-hidden="true" />
                )}
                <span className="composer-topic-btn-label">Gợi ý chủ đề</span>
                <span className="composer-topic-btn-count">{allPrompts.length}</span>
              </button>
            )}

            {linkedTargetPrompts.length > 0 && (
              <div className="composer-target-wrap" ref={targetRef}>
                <button
                  type="button"
                  className={`composer-target-pill${showTargetPreview ? " is-open" : ""}`}
                  ref={targetButtonRef}
                  aria-expanded={showTargetPreview}
                  aria-haspopup="dialog"
                  aria-controls="composer-target-dialog"
                  onClick={() => {
                    setIntentOpen(false);
                    setShowTargetPreview((open) => !open);
                  }}
                  title="Chọn câu hỏi phụ cho bài viết"
                >
                  <Sparkles size={12} aria-hidden="true" />
                  <span>{linkedTargetPrompts.length} câu mục tiêu</span>
                </button>
                {showTargetPreview && (
                  <div ref={targetPopoverRef} id="composer-target-dialog" className="composer-target-popover"
                    role="dialog" aria-label="Nhóm câu hỏi mục tiêu" tabIndex={-1}>
                    <div className="composer-target-main">
                      <div className="composer-target-main-head">
                        <span>Câu hỏi chính</span>
                        <span className="composer-target-help">
                          <button type="button" className="composer-target-help-button"
                            aria-label="Giải thích câu hỏi mục tiêu" aria-describedby="composer-target-hint">
                            <CircleHelp size={14} aria-hidden="true" />
                          </button>
                          <span id="composer-target-hint" role="tooltip" className="composer-target-hint">
                            <strong>Câu hỏi mục tiêu</strong>
                            <span>Thêm câu hỏi phụ cùng vấn đề để bài viết trả lời đầy đủ hơn.</span>
                          </span>
                        </span>
                        <button type="button" className="composer-target-clear"
                          title="Đóng" aria-label="Đóng câu hỏi mục tiêu" onClick={closeTargetPreview}>
                          <X size={14} aria-hidden="true" />
                        </button>
                      </div>
                      <p>{linkedTargetPrompts[0]?.text}</p>
                    </div>
                    <div className="composer-target-secondary-head">
                      <strong>Câu hỏi phụ</strong>
                      <span>{additionalPromptIds.length} đã chọn</span>
                    </div>
                    <ul className="composer-target-list" aria-label="Câu hỏi phụ">
                      {secondaryPrompts.map((item) => (
                        <li key={item.id}>
                          <label className={additionalPromptIds.includes(item.id) ? "is-selected" : undefined}>
                            <input
                              type="checkbox"
                              checked={additionalPromptIds.includes(item.id)}
                              disabled={busy || additionalPromptIds.length >= 99 && !additionalPromptIds.includes(item.id)}
                              onChange={(event) => setAdditionalPromptIds((ids) => event.target.checked
                                ? [...ids, item.id] : ids.filter((id) => id !== item.id))}
                            />
                            <span>{item.text}</span>
                          </label>
                        </li>
                      ))}
                    </ul>
                    {secondaryPrompts.length === 0 && (
                      <p className="composer-target-empty">Chưa có câu hỏi phụ trong chủ đề này.</p>
                    )}
                    <div className="composer-target-footer">
                      <button type="button" className="text-link" disabled={busy || additionalPromptIds.length === 0}
                        onClick={() => setAdditionalPromptIds([])}>Bỏ chọn câu phụ</button>
                      <button type="button" className="button button-secondary button-sm" onClick={closeTargetPreview}>Xong</button>
                    </div>
                  </div>
                )}
              </div>
            )}

          </div>
          <div className="composer-actions">
            <button
              type="submit"
              className="button button-primary composer-send-btn"
              disabled={!canRunNow}
              aria-keyshortcuts="Enter"
              title={
                composerLocked
                  ? `Cần tối thiểu ${MIN_PROMPTS_TO_WRITE} câu hỏi khách hàng trước khi tạo bài viết`
                  : "Tạo bản thảo bằng AI"
              }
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
              <span>Tìm kiếm web chưa sẵn sàng. Kiểm tra cấu hình tìm kiếm trước khi tạo bản thảo.</span>
            </div>
          )}
          {!aiReady && (
            <div className="composer-notice">
              <span>Tạo bài bằng AI chưa sẵn sàng. Kiểm tra cấu hình AI trước khi tạo bản thảo.</span>
            </div>
          )}
        </div>
      )}

      {!suggestionsPortal && suggestionsOpen && suggestionsPanelContent && (
        <div className="composer-inline-suggestions">
          {suggestionsPanelContent}
        </div>
      )}

      {embedded && promptReady && (
        <HomeMascotLounge
          displayName={displayName}
          brandName={brandName}
          brandVoice={brandVoice ?? data.brand.voice}
          brandAudience={brandAudience ?? data.brand.audience}
          sourceCount={sourceCount ?? data.sourceMembershipCount ?? data.sources.length}
          calendarCount={calendarCount}
          runningCalendarCount={runningCalendarCount}
          activeDrawer={activeDrawer}
          newsroomId={activeRoomId ?? undefined}
          articles={data.articles}
          samplePrompts={allPrompts}
          draftingTitle={title}
          aiConfigured={aiReady}
          connected={connected}
          role={role}
          onOpenArticle={onOpenArticle}
          onOpenCalendarList={onOpenCalendarList}
          onPickPrompt={pickPromptQuestion}
        />
      )}

      {!promptReady && (
        <section
          className="composer-suggestions is-compact"
          aria-label="Chuẩn bị trước khi tạo bài viết"
        >
          <div className="composer-suggestions-bar">
            <div className="composer-suggestions-head">
              <Sparkles size={13} aria-hidden="true" />
              <span>Chuẩn bị trước khi tạo bài viết</span>
            </div>
          </div>
          <div className="composer-waiting-stack">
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
                    ? `Đang sinh bộ câu hỏi khách hàng cho ${brandName} ở nền…`
                    : `Cần tối thiểu ${MIN_PROMPTS_TO_WRITE} câu hỏi khách hàng (${allPrompts.length}/${MIN_PROMPTS_TO_WRITE})`}
                </strong>
                <p>
                  {bgPromptRunning
                    ? bgPromptJob?.label || "Đang xử lý…"
                    : `Hoàn tất tối thiểu ${MIN_PROMPTS_TO_WRITE} câu hỏi khách hàng để mở khóa tính năng tạo bài viết và chọn chủ đề chuẩn GEO.`}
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

            {!setup.allDone && (
              <div className="composer-setup-card" aria-label="Hoàn thiện 3 bước khởi đầu">
                <div className="composer-setup-head">
                  <div>
                    <strong>Trong lúc chờ, hoàn thiện 3 bước khởi đầu</strong>
                    <span>Tòa soạn sẵn sàng viết bài chuẩn GEO và xuất bản ngay khi đủ câu hỏi.</span>
                  </div>
                  <span className="composer-setup-progress">{setup.completed}/{setup.total}</span>
                </div>
                <ol className="composer-setup-grid">
                  <li className={setup.questionsDone ? "is-done" : undefined}>
                    <span className="composer-setup-step-num" aria-hidden="true">
                      {setup.questionsDone ? <Check size={12} strokeWidth={2.5} /> : "1"}
                    </span>
                    <div className="composer-setup-step-body">
                      <strong>Bộ câu hỏi khách hàng</strong>
                      <small>{allPrompts.length}/{MIN_PROMPTS_TO_WRITE} câu</small>
                    </div>
                    <button type="button" className="composer-setup-action" onClick={onOpenQuestions}>
                      <MessageSquareText size={12} aria-hidden="true" />
                      <span>{bgPromptRunning ? "Tiến độ" : "Mở"}</span>
                    </button>
                  </li>
                  <li className={setup.knowledgeDone ? "is-done" : undefined}>
                    <span className="composer-setup-step-num" aria-hidden="true">
                      {setup.knowledgeDone ? <Check size={12} strokeWidth={2.5} /> : "2"}
                    </span>
                    <div className="composer-setup-step-body">
                      <strong>Kho tri thức trích dẫn</strong>
                      <small>{setup.knowledgeDone ? "Đã có tài liệu" : "Thêm tài liệu chuẩn"}</small>
                    </div>
                    <button type="button" className="composer-setup-action" onClick={onOpenSources}>
                      <BookOpen size={12} aria-hidden="true" />
                      <span>Mở</span>
                    </button>
                  </li>
                  <li className={setup.calendarDone ? "is-done" : undefined}>
                    <span className="composer-setup-step-num" aria-hidden="true">
                      {setup.calendarDone ? <Check size={12} strokeWidth={2.5} /> : "3"}
                    </span>
                    <div className="composer-setup-step-body">
                      <strong>Lịch nội dung 4 tuần</strong>
                      <small>{setup.calendarDone ? "Đã thiết lập" : "Lập kế hoạch bài"}</small>
                    </div>
                    {onOpenCalendar && (
                      <button type="button" className="composer-setup-action" onClick={onOpenCalendar}>
                        <CalendarDays size={12} aria-hidden="true" />
                        <span>Lập lịch</span>
                      </button>
                    )}
                  </li>
                </ol>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
