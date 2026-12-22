import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { ArrowUpRight, Pause, Play, Sparkles } from "lucide-react";
import { api } from "../../api";
import type { Article } from "../../types";
import { AgentMascot } from "./AgentMascot";
import { articleAgents, type ArticleAgent } from "./articleAgents";
import {
  MASCOT_ORDER,
  buildLocalSkits,
  buildLoungeContext,
  reactionForDrawer,
  reactionForMascot,
  shortTitle,
  type BanterLine,
  type BanterSkit,
  type HomeDrawerInteraction,
  type MascotAction,
} from "./mascotBanter";
import "./home-mascot-lounge.css";

interface BanterApiResponse {
  source: string;
  skits: { lines: BanterLine[] }[];
}

const SESSION_CACHE_PREFIX = "folia.mascot-banter.v1:";
const SESSION_TTL_MS = 15 * 60 * 1000;

function readSessionSkits(key: string): BanterSkit[] | null {
  try {
    const raw = sessionStorage.getItem(SESSION_CACHE_PREFIX + key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { at: number; skits: BanterSkit[] };
    if (!parsed || Date.now() - parsed.at > SESSION_TTL_MS || !Array.isArray(parsed.skits)) {
      return null;
    }
    return parsed.skits;
  } catch {
    return null;
  }
}

function writeSessionSkits(key: string, skits: BanterSkit[]): void {
  try {
    sessionStorage.setItem(
      SESSION_CACHE_PREFIX + key,
      JSON.stringify({ at: Date.now(), skits }),
    );
  } catch {
    /* Ignore sessionStorage quota errors. */
  }
}

const INDEX_BY_AGENT: Record<ArticleAgent, number> = {
  research: 0,
  curator: 1,
  outline: 2,
  writer: 3,
  check: 4,
  editor: 5,
  supervisor: 6,
};

export default function HomeMascotLounge({
  displayName,
  brandName,
  brandVoice,
  brandAudience,
  sourceCount = 0,
  calendarCount = 0,
  runningCalendarCount = 0,
  activeDrawer = null,
  newsroomId,
  articles,
  samplePrompts,
  draftingTitle,
  aiConfigured,
  connected,
  role,
  onOpenArticle,
  onOpenCalendarList,
  onPickPrompt,
}: {
  displayName?: string;
  brandName?: string;
  brandVoice?: string;
  brandAudience?: string;
  sourceCount?: number;
  calendarCount?: number;
  runningCalendarCount?: number;
  activeDrawer?: "suggestions" | "profile" | "activity" | "calendar" | null;
  newsroomId?: string;
  articles: Article[];
  samplePrompts: { id: string; text: string; intent?: string; topic?: string }[];
  draftingTitle?: string;
  aiConfigured: boolean;
  connected: boolean;
  role?: string;
  onOpenArticle?: (articleId: string) => void;
  onOpenCalendarList?: () => void;
  onPickPrompt?: (prompt: { id: string; text: string; intent?: string; topic?: string }) => void;
}) {
  const samplePrompt = useMemo(() => {
    if (!samplePrompts.length) return undefined;
    const seed = Math.abs((newsroomId || brandName || "").split("").reduce((s, c) => s + c.charCodeAt(0), 0));
    return samplePrompts[seed % samplePrompts.length];
  }, [samplePrompts, newsroomId, brandName]);

  const ctx = useMemo(
    () =>
      buildLoungeContext({
        displayName,
        brandName,
        brandVoice,
        brandAudience,
        sourceCount,
        promptCount: samplePrompts.length,
        calendarCount,
        runningCalendarCount,
        articles,
        samplePrompt,
        role,
      }),
    [
      displayName,
      brandName,
      brandVoice,
      brandAudience,
      sourceCount,
      samplePrompts.length,
      calendarCount,
      runningCalendarCount,
      articles,
      samplePrompt,
      role,
    ],
  );

  const localSkits = useMemo(() => buildLocalSkits(ctx), [ctx]);
  const [aiSkits, setAiSkits] = useState<BanterSkit[]>([]);
  const [paused, setPaused] = useState(false);
  const [activeSkit, setActiveSkit] = useState<BanterSkit | null>(null);
  const [lineIndex, setLineIndex] = useState(0);
  const [loadingAi, setLoadingAi] = useState(false);

  const skitCursorRef = useRef(0);
  const fetchedKeyRef = useRef("");
  const lastReactedTopicRef = useRef("");
  const prevDrawerRef = useRef(activeDrawer);
  const drawerHitCountsRef = useRef<Partial<Record<HomeDrawerInteraction, number>>>({});
  const ctxRef = useRef(ctx);
  ctxRef.current = ctx;

  const skitPool = useMemo(() => {
    if (!aiSkits.length) return localSkits;
    const merged: BanterSkit[] = [];
    const maxLen = Math.max(aiSkits.length, localSkits.length);
    for (let i = 0; i < maxLen; i += 1) {
      if (aiSkits[i]) merged.push(aiSkits[i]);
      if (localSkits[i]) merged.push(localSkits[i]);
    }
    return merged;
  }, [aiSkits, localSkits]);

  const contextCacheKey = `${newsroomId || "default"}:${ctx.displayName}:${ctx.readyArticle?.id || ""}:${ctx.issueArticle?.id || ""}:${ctx.notificationCount}`;

  const fetchSharedAiSkits = useCallback(
    async (force = false) => {
      if (!aiConfigured || !connected) return;
      if (!force) {
        const cached = readSessionSkits(contextCacheKey);
        if (cached && cached.length > 0) {
          setAiSkits(cached);
          return;
        }
      }
      setLoadingAi(true);
      try {
        const result = await api<BanterApiResponse>("/mascot-banter", {
          method: "POST",
          headers: newsroomId ? { "X-Folio-Newsroom": newsroomId } : undefined,
          body: JSON.stringify({
            displayName: ctx.displayName,
            brandName: ctx.brandName,
            timeOfDay: ctx.timeOfDay,
            readyTitle: ctx.readyArticle?.title,
            activeTitle: ctx.activeArticle?.title,
            issueTitle: ctx.issueArticle?.title,
            issueCount: ctx.notificationCount,
            sampleTopic: ctx.samplePrompt?.text,
            force,
          }),
        });
        const formatted: BanterSkit[] = (result.skits || [])
          .filter((item) => Array.isArray(item.lines) && item.lines.length > 0)
          .map((item, idx) => ({ id: `ai-${Date.now()}-${idx}`, lines: item.lines }));
        if (formatted.length > 0) {
          setAiSkits(formatted);
          writeSessionSkits(contextCacheKey, formatted);
        }
      } catch {
        /* Silently fall back to zero-token local context skits. */
      } finally {
        setLoadingAi(false);
      }
    },
    [aiConfigured, connected, contextCacheKey, ctx, newsroomId],
  );

  useEffect(() => {
    if (!aiConfigured || !connected) return;
    if (fetchedKeyRef.current === contextCacheKey) return;
    fetchedKeyRef.current = contextCacheKey;
    const timer = window.setTimeout(() => {
      void fetchSharedAiSkits(false);
    }, 1800);
    return () => window.clearTimeout(timer);
  }, [aiConfigured, connected, contextCacheKey, fetchSharedAiSkits]);

  const startNextSkit = useCallback(() => {
    if (!skitPool.length) return;
    const next = skitPool[skitCursorRef.current % skitPool.length];
    skitCursorRef.current += 1;
    setActiveSkit(next);
    setLineIndex(0);
  }, [skitPool]);

  useEffect(() => {
    if (paused || activeSkit || !skitPool.length) return;
    const initialDelay = skitCursorRef.current === 0 ? 1100 : 4000;
    const timer = window.setTimeout(() => {
      if (!document.hidden) startNextSkit();
    }, initialDelay);
    return () => window.clearTimeout(timer);
  }, [paused, activeSkit, skitPool.length, startNextSkit]);

  useEffect(() => {
    if (paused || !activeSkit) return;
    const current = activeSkit.lines[lineIndex];
    if (!current) {
      setActiveSkit(null);
      return;
    }
    const readMs = Math.min(5400, Math.max(3200, 1700 + current.text.length * 38));
    const timer = window.setTimeout(() => {
      if (lineIndex + 1 < activeSkit.lines.length) {
        setLineIndex((n) => n + 1);
      } else {
        setActiveSkit(null);
        setLineIndex(0);
      }
    }, readMs);
    return () => window.clearTimeout(timer);
  }, [paused, activeSkit, lineIndex]);

  useEffect(() => {
    const cleaned = (draftingTitle || "").trim();
    if (paused || cleaned.length < 14 || cleaned === lastReactedTopicRef.current) return;
    const timer = window.setTimeout(() => {
      lastReactedTopicRef.current = cleaned;
      setActiveSkit({
        id: `typing-${Date.now()}`,
        lines: [
          {
            speaker: "outline",
            target: "user",
            pose: "peek",
            text: `Ồ, chủ đề “${shortTitle(cleaned, 36)}” nghe hay ghê ${ctx.displayName}!`,
            action: "none",
          },
          {
            speaker: "research",
            target: "outline",
            pose: "cheer",
            text: "Bấm Tạo bản thảo là tụi mình bắt tay nghiên cứu liền luôn nha!",
            action: "none",
          },
        ],
      });
      setLineIndex(0);
    }, 1400);
    return () => window.clearTimeout(timer);
  }, [draftingTitle, paused, ctx.displayName]);

  useEffect(() => {
    const prev = prevDrawerRef.current;
    prevDrawerRef.current = activeDrawer;
    if (paused || !activeDrawer || activeDrawer === prev) return;
    const hit = drawerHitCountsRef.current[activeDrawer] ?? 0;
    drawerHitCountsRef.current[activeDrawer] = hit + 1;
    const timer = window.setTimeout(() => {
      setActiveSkit(reactionForDrawer(activeDrawer, ctxRef.current, hit));
      setLineIndex(0);
    }, 140);
    return () => window.clearTimeout(timer);
  }, [activeDrawer, paused]);

  useEffect(() => {
    const onCalendarEvent = (event: Event) => {
      const detail = (
        event as CustomEvent<{ roomId?: string; action?: string; itemCount?: number }>
      ).detail;
      if (paused || detail?.action !== "started") return;
      if (detail.roomId && newsroomId && detail.roomId !== newsroomId) return;
      setActiveSkit(
        reactionForDrawer("calendar_started", ctxRef.current, 0, {
          itemCount: detail.itemCount,
        }),
      );
      setLineIndex(0);
    };
    window.addEventListener("folio:calendars-updated", onCalendarEvent);
    return () => window.removeEventListener("folio:calendars-updated", onCalendarEvent);
  }, [paused, newsroomId]);

  const currentLine = activeSkit?.lines[lineIndex] ?? null;
  const speakerIdx = currentLine ? INDEX_BY_AGENT[currentLine.speaker] : -1;
  const targetIdx =
    currentLine && currentLine.target !== "user"
      ? INDEX_BY_AGENT[currentLine.target]
      : -1;

  function handleAction(action: MascotAction) {
    if (action === "open_ready" && ctx.readyArticle && onOpenArticle) {
      onOpenArticle(ctx.readyArticle.id);
      return;
    }
    if (action === "open_issue" && ctx.issueArticle && onOpenArticle) {
      onOpenArticle(ctx.issueArticle.id);
      return;
    }
    if (action === "open_active" && ctx.activeArticle && onOpenArticle) {
      onOpenArticle(ctx.activeArticle.id);
      return;
    }
    if (action === "use_topic" && ctx.samplePrompt && onPickPrompt) {
      onPickPrompt(ctx.samplePrompt);
      return;
    }
    if (action === "open_calendar_list" && onOpenCalendarList) {
      onOpenCalendarList();
      return;
    }
    if (action === "open_notifications") {
      const bell = document.querySelector<HTMLButtonElement>(".newsroom-notification");
      bell?.click();
    }
  }

  function actionMeta(action: MascotAction): { label: string } | null {
    if (action === "open_ready" && ctx.readyArticle && onOpenArticle) {
      return { label: "Mở bài duyệt" };
    }
    if (action === "open_issue" && ctx.issueArticle && onOpenArticle) {
      return { label: "Xem bài cần sửa" };
    }
    if (action === "open_active" && ctx.activeArticle && onOpenArticle) {
      return { label: "Xem tiến độ" };
    }
    if (action === "use_topic" && ctx.samplePrompt && onPickPrompt) {
      return { label: "Điền chủ đề" };
    }
    if (action === "open_calendar_list" && onOpenCalendarList) {
      return { label: "Xem lịch nội dung" };
    }
    if (action === "open_notifications" && ctx.notificationCount > 0) {
      return { label: "Mở thông báo" };
    }
    return null;
  }

  const bubbleAction = currentLine ? actionMeta(currentLine.action) : null;
  const bubbleAlign =
    speakerIdx <= 1 ? "is-left" : speakerIdx >= 5 ? "is-right" : "is-center";

  function handleMascotClick(agent: ArticleAgent) {
    setPaused(false);
    setActiveSkit(reactionForMascot(agent, ctx));
    setLineIndex(0);
  }

  function handleShuffleSkit() {
    setPaused(false);
    startNextSkit();
    if (aiConfigured && connected && aiSkits.length === 0 && !loadingAi) {
      void fetchSharedAiSkits(false);
    }
  }

  return (
    <section
      className={`mascot-lounge${currentLine ? " has-bubble" : ""}`}
      aria-label="Góc sinh hoạt 7 bé Folia"
    >
      <div className="mascot-lounge-corner-controls">
        <button
          type="button"
          className="mascot-lounge-ctrl"
          aria-label="Đổi mẩu thoại khác"
          title="Đổi mẩu thoại khác"
          onClick={handleShuffleSkit}
        >
          <Sparkles size={13} aria-hidden="true" />
        </button>
        <button
          type="button"
          className="mascot-lounge-ctrl"
          aria-pressed={paused}
          aria-label={paused ? "Tiếp tục trò chuyện" : "Tạm nghỉ trò chuyện"}
          title={paused ? "Tiếp tục" : "Tạm nghỉ"}
          onClick={() => {
            setPaused((current) => {
              if (!current) setActiveSkit(null);
              return !current;
            });
          }}
        >
          {paused ? <Play size={13} aria-hidden="true" /> : <Pause size={13} aria-hidden="true" />}
        </button>
      </div>

      <ul className="mascot-lounge-crew">
        {MASCOT_ORDER.map((member, index) => {
          const info = articleAgents[member.id];
          const isSpeaker = currentLine?.speaker === member.id;
          const isListener = currentLine?.target === member.id;
          let lookClass = "";
          if (isSpeaker && currentLine.gaze) {
            lookClass =
              currentLine.gaze === "right"
                ? "is-look-right"
                : currentLine.gaze === "left"
                  ? "is-look-left"
                  : "is-look-user";
          } else if (isSpeaker && targetIdx >= 0) {
            lookClass = targetIdx > index ? "is-look-right" : "is-look-left";
          } else if (isSpeaker) {
            lookClass = "is-look-user";
          } else if (isListener && speakerIdx >= 0) {
            lookClass = speakerIdx > index ? "is-look-right" : "is-look-left";
          }
          const poseClass = isSpeaker
            ? `is-pose-${currentLine.pose}`
            : isListener
              ? "is-listening"
              : "";

          return (
            <li
              key={member.id}
              className={`mascot-lounge-slot${isSpeaker ? " is-speaking" : ""}${isListener ? " is-listener" : ""} ${lookClass} ${poseClass}`}
              style={{ "--crew-index": index } as CSSProperties}
              onClick={() => handleMascotClick(member.id)}
            >
              <div className="mascot-lounge-stage">
                <div className="mascot-lounge-bob">
                  <AgentMascot
                    agent={member.id}
                    size={54}
                    className="mascot-lounge-avatar"
                  />
                  {isSpeaker && currentLine.pose === "blush" && (
                    <span className="mascot-lounge-blush" aria-hidden="true" />
                  )}
                </div>
                <span className="mascot-lounge-shadow" aria-hidden="true" />
              </div>
              <span className="mascot-lounge-name">{info.name}</span>
              <span className="mascot-lounge-role">{member.shortRole}</span>
            </li>
          );
        })}
      </ul>

      <div
        className={`mascot-lounge-bubble-wrap${currentLine ? " is-open" : ""}`}
        aria-live="polite"
      >
        <div className="mascot-lounge-bubble-inner">
          {currentLine && (
            <div className="mascot-lounge-bubble-zone">
              <div
                key={`${activeSkit?.id}:${lineIndex}`}
                className={`mascot-lounge-bubble ${bubbleAlign} is-col-${speakerIdx}`}
              >
                <span className="mascot-lounge-bubble-tail" aria-hidden="true" />
                <div className="mascot-lounge-bubble-head">
                  <span className="mascot-lounge-bubble-who">
                    <strong>{articleAgents[currentLine.speaker].name}</strong>
                    {currentLine.target !== "user" && (
                      <span className="mascot-lounge-bubble-to">
                        nhắn {articleAgents[currentLine.target].name}
                      </span>
                    )}
                  </span>
                  {bubbleAction && (
                    <button
                      type="button"
                      className="mascot-lounge-bubble-cta"
                      onClick={() => handleAction(currentLine.action)}
                    >
                      <span>{bubbleAction.label}</span>
                      <ArrowUpRight size={11} aria-hidden="true" />
                    </button>
                  )}
                </div>
                <p className="mascot-lounge-bubble-text" title={currentLine.text}>
                  {currentLine.text}
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
