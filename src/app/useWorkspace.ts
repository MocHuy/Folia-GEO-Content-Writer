import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, apiWithEtag } from "../api";
import { isRunning } from "../components";
import type { Article, ArticleProgress, Workspace } from "../types";

const FOCUS_REFRESH_COOLDOWN_MS = 20_000;
const PROGRESS_POLL_MS = 2_000;
const RUNNING_LIST_POLL_MS = 3_500;
const MOCK_RUNNING_POLL_MS = 2_200;

function isInterceptedSummary(article: Article): boolean {
  const base = article.summaryBaseline;
  if (!base) return false;
  return (
    article.status !== base.status ||
    (article.stageIndex ?? 0) !== base.stageIndex ||
    article.progress !== base.progress ||
    article.engine !== base.engine ||
    (article.content?.length ?? 0) > 0 ||
    (article.claims?.length ?? 0) > 0 ||
    (article.trace?.length ?? 0) > 0 ||
    (article.lastError ?? null) !== (base.lastError ?? null) ||
    (article.lastFailure?.code ?? null) !== (base.lastFailureCode ?? null) ||
    (article.supervisor?.state ?? null) !== (base.supervisorState ?? null) ||
    (article.activeActivity?.message ?? null) !== (base.activeMessage ?? null) ||
    (article.approvalReasons?.length ?? 0) !== base.approvalReasonsCount
  );
}

function hydrateInterceptedSummary(full: Article, patched: Article): Article {
  return {
    ...full,
    ...patched,
    content: patched.content?.length ? patched.content : full.content,
    claims: patched.claims?.length ? patched.claims : full.claims,
    trace: patched.trace?.length ? patched.trace : full.trace,
    evidenceSources: patched.evidenceSources?.length ? patched.evidenceSources : full.evidenceSources,
    outline: patched.outline ?? full.outline,
    citations: patched.citations?.length ? patched.citations : full.citations,
    summaryOnly: false,
  };
}

function mergeProgress(article: Article, prog: ArticleProgress): Article {
  const existing = article.trace || [];
  const seen = new Set(existing.map((e) => e.id));
  const appended = (prog.traceDelta || []).filter((e) => !seen.has(e.id));
  const trace = appended.length ? [...existing, ...appended] : existing;
  return {
    ...article,
    status: prog.status,
    stageIndex: prog.stageIndex ?? article.stageIndex,
    progress: prog.progress,
    updatedAt: prog.updatedAt || article.updatedAt,
    activityId: prog.activityId ?? article.activityId,
    contentVersion: prog.contentVersion ?? article.contentVersion,
    contentHash: prog.contentHash ?? article.contentHash,
    wordCount: prog.wordCount ?? article.wordCount,
    sectionCount: prog.sectionCount ?? article.sectionCount,
    claimSummary: prog.claimSummary ?? article.claimSummary,
    lastError: prog.lastError ?? undefined,
    lastFailure: prog.lastFailure ?? undefined,
    supervisor: prog.supervisor ?? article.supervisor,
    researchConsent: prog.researchConsent ?? article.researchConsent,
    activeActivity: prog.activeActivity ?? null,
    queuePosition: prog.queuePosition,
    factcheckExhausted: prog.factcheckExhausted ?? article.factcheckExhausted,
    approvalCurrent: prog.approvalCurrent ?? article.approvalCurrent,
    approvalReasons: prog.approvalReasons ?? article.approvalReasons,
    trace,
  };
}

export function useWorkspace(
  enabled: boolean,
  username?: string,
  newsroomId?: string,
  activeArticleId?: string,
) {
  const identity = enabled ? `${username}:${newsroomId || "legacy"}` : "";
  const [loadedIdentity, setLoadedIdentity] = useState("");
  const [data, setData] = useState<Workspace | null>(null);
  const [error, setError] = useState("");
  const [connected, setConnected] = useState(false);
  const [updatedAt, setUpdatedAt] = useState("");
  const [watchPendingUntil, setWatchPendingUntil] = useState(0);

  const generation = useRef(0);
  const refreshSequence = useRef(0);
  const etagRef = useRef<string | null>(null);
  const summaryModeRef = useRef(false);
  const progressEndpointSupportedRef = useRef(true);
  const detailCacheRef = useRef<Map<string, Article>>(new Map());
  const interceptedArticleRef = useRef<Set<string>>(new Set());
  const lastFocusRefreshRef = useRef(0);
  const dataRef = useRef<Workspace | null>(null);
  const activeArticleIdRef = useRef(activeArticleId);
  dataRef.current = data;
  activeArticleIdRef.current = activeArticleId;

  const mergeDetailIntoWorkspace = useCallback((workspace: Workspace): Workspace => {
    const cache = detailCacheRef.current;
    if (!cache.size || !Array.isArray(workspace.articles)) return workspace;
    let changed = false;
    const articles = workspace.articles.map((item) => {
      if (!item.summaryOnly) return item;
      const full = cache.get(item.id);
      if (full && isInterceptedSummary(item)) {
        changed = true;
        interceptedArticleRef.current.add(item.id);
        return hydrateInterceptedSummary(full, item);
      }
      if (
        full &&
        full.updatedAt === item.updatedAt &&
        full.contentVersion === item.contentVersion &&
        full.status === item.status
      ) {
        changed = true;
        return { ...full, activeActivity: item.activeActivity ?? full.activeActivity };
      }
      if (full && item.id === activeArticleIdRef.current) {
        // Keep the open article mounted with its full body while fetchArticleDetail refreshes it,
        // so actions like submit/approve on the WordPress tab never unmount ArticleDetail.
        changed = true;
        return hydrateInterceptedSummary(full, item);
      }
      return item;
    });
    return changed ? { ...workspace, articles } : workspace;
  }, []);

  const fetchArticleDetail = useCallback(
    async (articleId: string, signal?: AbortSignal) => {
      const started = generation.current;
      const full = await api<Article>(`/articles/${encodeURIComponent(articleId)}`, {
        headers: { "X-Folio-Newsroom": newsroomId || "" },
        signal,
      });
      if (started !== generation.current) return null;
      detailCacheRef.current.set(articleId, full);
      setData((current) => {
        if (!current || !Array.isArray(current.articles)) return current;
        const exists = current.articles.some((a) => a.id === articleId);
        if (!exists) return current;
        return {
          ...current,
          articles: current.articles.map((a) => {
            if (a.id !== articleId) return a;
            if (isInterceptedSummary(a)) {
              interceptedArticleRef.current.add(articleId);
              return hydrateInterceptedSummary(full, a);
            }
            interceptedArticleRef.current.delete(articleId);
            return full;
          }),
        };
      });
      return full;
    },
    [newsroomId],
  );

  const loadWorkspace = useCallback(
    async ({ bypassEtag = false, signal }: { bypassEtag?: boolean; signal?: AbortSignal } = {}) => {
      const started = generation.current;
      const sequence = ++refreshSequence.current;
      const res = await apiWithEtag<Workspace>(
        "/workspace",
        {
          headers: {
            "X-Folio-Newsroom": newsroomId || "",
            "X-Folio-View": "summary",
          },
          signal,
        },
        bypassEtag ? null : etagRef.current,
      );
      if (started !== generation.current || sequence !== refreshSequence.current) return;
      etagRef.current = res.etag;
      setError("");
      setConnected(true);
      setUpdatedAt(new Date().toISOString());
      if (res.status === 304) return;
      const workspace = res.data;
      const articlesList = Array.isArray(workspace.articles) ? workspace.articles : [];
      const isSummary = Boolean(
        workspace.view === "summary" ||
          articlesList.some((a) => a.summaryOnly),
      );
      summaryModeRef.current = isSummary;
      const merged = mergeDetailIntoWorkspace(workspace);
      setData(merged);
      setLoadedIdentity(identity);
      const openedId = activeArticleIdRef.current;
      if (openedId && isSummary) {
        const opened = (merged.articles || []).find((a) => a.id === openedId);
        const cached = detailCacheRef.current.get(openedId);
        const rawOpened = articlesList.find((a) => a.id === openedId);
        const staleMeta = Boolean(
          cached &&
            rawOpened &&
            (cached.updatedAt !== rawOpened.updatedAt ||
              cached.contentVersion !== rawOpened.contentVersion ||
              cached.status !== rawOpened.status),
        );
        if (opened?.summaryOnly || staleMeta || bypassEtag) {
          void fetchArticleDetail(openedId, signal).catch(() => {});
        }
      }
    },
    [fetchArticleDetail, identity, mergeDetailIntoWorkspace, newsroomId],
  );

  const refresh = useCallback(async () => {
    etagRef.current = null;
    await loadWorkspace({ bypassEtag: true });
    const openedId = activeArticleIdRef.current;
    if (openedId && summaryModeRef.current) {
      await fetchArticleDetail(openedId).catch(() => {});
    }
  }, [fetchArticleDetail, loadWorkspace]);

  const revalidate = useCallback(async () => {
    await loadWorkspace({ bypassEtag: false });
  }, [loadWorkspace]);

  // Initial load + room/user lifecycle + throttled focus refresh (ZERO idle polling).
  useEffect(() => {
    if (!enabled) {
      setData(null);
      setConnected(false);
      setError("");
      etagRef.current = null;
      detailCacheRef.current.clear();
      return;
    }
    let active = true;
    const controller = new AbortController();
    etagRef.current = null;
    summaryModeRef.current = false;
    detailCacheRef.current.clear();
    setLoadedIdentity(identity);
    setData(null);
    setConnected(false);
    setError("");

    const runLoad = (bypassEtag = false) => {
      if (!active) return;
      void loadWorkspace({ bypassEtag, signal: controller.signal }).catch((err: Error) => {
        if (!active || (err instanceof DOMException && err.name === "AbortError")) return;
        setError(err.message);
        setConnected(false);
      });
    };

    runLoad(true);

    const onFocusOrVisible = () => {
      if (document.hidden) return;
      const nowMs = Date.now();
      if (nowMs - lastFocusRefreshRef.current < FOCUS_REFRESH_COOLDOWN_MS) return;
      lastFocusRefreshRef.current = nowMs;
      runLoad(false);
    };
    const onWorkspaceChanged = (event: Event) => {
      const detail = (event as CustomEvent<{ watchRunningMs?: number }>).detail;
      if (detail?.watchRunningMs && detail.watchRunningMs > 0) {
        setWatchPendingUntil(Date.now() + Math.min(detail.watchRunningMs, 30_000));
      }
      runLoad(true);
    };
    window.addEventListener("focus", onFocusOrVisible);
    document.addEventListener("visibilitychange", onFocusOrVisible);
    window.addEventListener("folio:workspace-changed", onWorkspaceChanged);
    return () => {
      active = false;
      generation.current += 1;
      controller.abort();
      window.removeEventListener("focus", onFocusOrVisible);
      document.removeEventListener("visibilitychange", onFocusOrVisible);
      window.removeEventListener("folio:workspace-changed", onWorkspaceChanged);
    };
  }, [enabled, identity, loadWorkspace]);

  // Lazy-load full article detail when user navigates to a summaryOnly article.
  const activeArticle =
    activeArticleId && Array.isArray(data?.articles)
      ? data.articles.find((a) => a.id === activeArticleId)
      : undefined;
  const activeSummaryOnly = Boolean(activeArticle?.summaryOnly);

  useEffect(() => {
    if (!enabled || !activeArticleId || !activeSummaryOnly) return;
    const controller = new AbortController();
    void fetchArticleDetail(activeArticleId, controller.signal).catch(() => {});
    return () => controller.abort();
  }, [activeArticleId, activeSummaryOnly, enabled, fetchArticleDetail]);

  // Smart polling: ONLY runs when at least one article is actively processing!
  const activeArticleRunning = Boolean(activeArticle && isRunning(activeArticle.status));
  const anyArticleRunning = Boolean(Array.isArray(data?.articles) && data.articles.some((a) => isRunning(a.status)));

  useEffect(() => {
    if (!enabled || anyArticleRunning || watchPendingUntil <= Date.now()) return;
    let active = true;
    const controller = new AbortController();
    const timer = window.setInterval(() => {
      if (!active || document.hidden) return;
      if (Date.now() >= watchPendingUntil) {
        setWatchPendingUntil(0);
        return;
      }
      void loadWorkspace({ bypassEtag: false, signal: controller.signal }).catch(() => {});
    }, 1500);
    return () => {
      active = false;
      controller.abort();
      window.clearInterval(timer);
    };
  }, [enabled, anyArticleRunning, watchPendingUntil, loadWorkspace]);

  useEffect(() => {
    if (!enabled || !anyArticleRunning) return;
    let active = true;
    let inFlight = false;
    const controller = new AbortController();

    const pollOnce = async () => {
      if (!active || inFlight || document.hidden) return;
      inFlight = true;
      try {
        const useProgressEndpoint =
          progressEndpointSupportedRef.current &&
          activeArticleId &&
          activeArticleRunning &&
          summaryModeRef.current &&
          !interceptedArticleRef.current.has(activeArticleId);
        if (useProgressEndpoint) {
          const currentArt = dataRef.current?.articles.find((a) => a.id === activeArticleId);
          const lastTraceId = currentArt?.trace?.length
            ? currentArt.trace[currentArt.trace.length - 1].id
            : "";
          const params = new URLSearchParams();
          if (lastTraceId) params.set("afterTraceId", lastTraceId);
          if (typeof currentArt?.contentVersion === "number") {
            params.set("contentVersion", String(currentArt.contentVersion));
          }
          if (currentArt?.contentHash) params.set("contentHash", currentArt.contentHash);
          const qs = params.toString();
          try {
            const prog = await api<ArticleProgress>(
              `/articles/${encodeURIComponent(activeArticleId)}/progress${qs ? `?${qs}` : ""}`,
              { headers: { "X-Folio-Newsroom": newsroomId || "" }, signal: controller.signal },
            );
            if (!active) return;
            setConnected(true);
            setUpdatedAt(new Date().toISOString());
            if (prog.contentChanged || !isRunning(prog.status)) {
              await fetchArticleDetail(activeArticleId, controller.signal).catch(() => {});
              await loadWorkspace({ bypassEtag: true, signal: controller.signal }).catch(() => {});
            } else {
              setData((prev) => {
                if (!prev) return prev;
                const nextArticles = prev.articles.map((a) => {
                  if (a.id !== activeArticleId) return a;
                  const patched = mergeProgress(a, prog);
                  if (!patched.summaryOnly) detailCacheRef.current.set(activeArticleId, patched);
                  return patched;
                });
                return { ...prev, articles: nextArticles };
              });
            }
          } catch (progErr) {
            if (progErr instanceof ApiError && progErr.status === 404) {
              // Older backend or article moved; fall back to compact workspace polling cleanly.
              progressEndpointSupportedRef.current = false;
              await loadWorkspace({ bypassEtag: true, signal: controller.signal });
            } else {
              throw progErr;
            }
          }
        } else {
          await loadWorkspace({
            bypassEtag: interceptedArticleRef.current.size > 0,
            signal: controller.signal,
          });
        }
      } catch (err) {
        if (!active || (err instanceof DOMException && err.name === "AbortError")) return;
        // Do not wipe rendered data on transient poll errors.
        setError((err as Error).message);
        setConnected(false);
      } finally {
        inFlight = false;
      }
    };

    const intervalMs =
      activeArticleId && activeArticleRunning
        ? summaryModeRef.current
          ? PROGRESS_POLL_MS
          : MOCK_RUNNING_POLL_MS
        : RUNNING_LIST_POLL_MS;
    const timer = setInterval(() => {
      void pollOnce();
    }, intervalMs);

    return () => {
      active = false;
      controller.abort();
      clearInterval(timer);
    };
  }, [
    activeArticleId,
    activeArticleRunning,
    anyArticleRunning,
    enabled,
    fetchArticleDetail,
    loadWorkspace,
    newsroomId,
  ]);

  const matches = enabled && loadedIdentity === identity;
  return {
    data: matches ? data : null,
    error: matches ? error : "",
    connected: matches && connected,
    updatedAt: matches ? updatedAt : "",
    refresh,
    revalidate,
  };
}
