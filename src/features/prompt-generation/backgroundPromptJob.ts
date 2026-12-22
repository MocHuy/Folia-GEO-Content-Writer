import { useEffect, useSyncExternalStore } from "react";
import { ApiError, sessionExpiryHandler } from "../../api";
import type { BrandProfile } from "../brand-brief/types";
import type { PromptFailure, ReuseQuestions } from "./types";

/** The server runs generation, saving and dedup (backend/api/prompt_jobs.py). This file only starts
 * a run and mirrors its state, so a reload or another page never loses the result. */
type BackgroundPromptPhase =
  | "activating"
  | "generating"
  | "deduping"
  | "done"
  | "needs_review"
  | "error";

type ProfileRef = Pick<BrandProfile, "id" | "version">;

interface ServerPromptJob {
  id: string;
  phase: BackgroundPromptPhase;
  topics: string[];
  reuse?: ReuseQuestions;
  profile: ProfileRef;
  promptCount?: number;
  inputKey?: string;
  progress?: number;
  statusLabel?: string;
  subStage?: string;
  error?: string;
  failure?: PromptFailure;
  updatedAt: string;
}

export interface BackgroundPromptJob {
  roomId: string;
  /** Absent until the server has accepted the run. */
  id?: string;
  profile: ProfileRef;
  topics: string[];
  reuse?: ReuseQuestions;
  /** Kept until the server accepts the run, so a retry after a lost request still applies the profile. */
  activate?: boolean;
  phase: BackgroundPromptPhase;
  progress: number;
  label: string;
  promptCount?: number;
  inputKey?: string;
  error?: string;
  failure?: PromptFailure;
}

const POLL_MS = 3000;
/** An old failure is not announced again when the page opens days later. */
const FAILURE_SHOWN_MS = 24 * 60 * 60 * 1000;

const jobs = new Map<string, BackgroundPromptJob>();
const listeners = new Set<() => void>();
const loadedRooms = new Set<string>();
const polls = new Map<string, number>();

function notify() {
  for (const listener of listeners) listener();
}

function setJob(roomId: string, next: BackgroundPromptJob) {
  jobs.set(roomId, next);
  notify();
}

function extractMessage(cause: unknown, fallback: string) {
  if (cause instanceof ApiError) {
    if (cause.payload && typeof cause.payload === "object" && "error" in cause.payload) {
      const inner = (cause.payload as { error?: unknown }).error;
      if (typeof inner === "string" && inner.trim()) return inner;
      if (inner && typeof inner === "object" && "message" in inner) {
        const msg = (inner as { message?: unknown }).message;
        if (typeof msg === "string" && msg.trim()) return msg;
      }
    }
    if (cause.message.trim()) return cause.message;
  }
  if (cause instanceof Error && cause.message.trim()) return cause.message;
  return fallback;
}

/**
 * Direct room-scoped fetch that does NOT abort when the global active newsroom
 * transitions during onboarding -> workspace entry.
 */
async function scopedRoomFetch<T>(
  roomId: string,
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const expireSession = sessionExpiryHandler();
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        "X-Folio-Newsroom": roomId,
        ...options.headers,
      },
    });
  } catch {
    throw new Error("Không kết nối được máy chủ khi sinh bộ câu hỏi.");
  }
  let result: unknown;
  try {
    result = await response.json();
  } catch {
    throw new Error("Máy chủ chưa phản hồi hợp lệ khi sinh bộ câu hỏi.");
  }
  if (response.status === 401) expireSession();
  if (!response.ok) {
    const errObj = result as { error?: string | { message?: string } };
    const message =
      typeof errObj?.error === "string"
        ? errObj.error
        : errObj?.error?.message || "Không thể hoàn tất sinh bộ câu hỏi.";
    throw new ApiError(response.status, message, result);
  }
  return result as T;
}

const dismissedKey = (roomId: string) => `folio.promptJob.dismissed.${roomId}`;

function wasDismissed(roomId: string, id: string) {
  try { return localStorage.getItem(dismissedKey(roomId)) === id; } catch { return false; }
}

function describe(job: ServerPromptJob): Pick<BackgroundPromptJob, "progress" | "label"> {
  const count = job.promptCount || 0;
  switch (job.phase) {
    case "activating": return { progress: 18, label: "Đang kích hoạt hồ sơ…" };
    case "generating": return {
      progress: typeof job.progress === "number" ? job.progress : 45,
      label: job.statusLabel || `Đang sinh câu hỏi cho ${job.topics.length} chủ đề…`,
    };
    case "deduping": return { progress: 80, label: count ? `Đang lọc trùng ${count} câu hỏi…` : "Đang lọc trùng câu hỏi…" };
    case "done": return { progress: 100, label: count ? `Đã lưu ${count} câu hỏi` : "Đã lưu bộ câu hỏi" };
    case "needs_review": return { progress: 100, label: "Cần rà soát lọc trùng" };
    default: return { progress: 100, label: "Sinh câu hỏi bị gián đoạn" };
  }
}

function applyServerJob(roomId: string, job: ServerPromptJob) {
  const before = jobs.get(roomId);
  const next: BackgroundPromptJob = {
    roomId, id: job.id, profile: job.profile, topics: job.topics, reuse: job.reuse, phase: job.phase, ...describe(job),
    promptCount: job.promptCount, inputKey: job.inputKey, error: job.error, failure: job.failure,
  };
  setJob(roomId, next);
  if (isBackgroundPromptRunning(next)) {
    schedulePoll(roomId);
  } else if (isBackgroundPromptRunning(before) && job.inputKey) {
    window.dispatchEvent(new CustomEvent("folio:prompts-updated", {
      detail: { roomId, inputKey: job.inputKey, topics: job.topics },
    }));
  }
}

function schedulePoll(roomId: string) {
  window.clearTimeout(polls.get(roomId));
  polls.set(roomId, window.setTimeout(() => void poll(roomId), POLL_MS));
}

async function poll(roomId: string) {
  const current = jobs.get(roomId);
  if (!current?.id || !isBackgroundPromptRunning(current)) return;
  try {
    const { job } = await scopedRoomFetch<{ job: ServerPromptJob | null }>(roomId, "/prompt-jobs/latest");
    // A retry or dismissal may have replaced the job while this request was in flight.
    if (jobs.get(roomId)?.id !== current.id) return;
    if (job) applyServerJob(roomId, job);
    else if (jobs.delete(roomId)) notify();
  } catch (cause) {
    if (jobs.get(roomId)?.id !== current.id) return;
    // Signed out or no longer a member. Anything else is a lost connection: the server keeps working.
    if (cause instanceof ApiError && [401, 403, 404].includes(cause.status)) {
      setJob(roomId, { ...current, phase: "error", label: "Không theo dõi được tiến độ", error: cause.message });
      return;
    }
    schedulePoll(roomId);
  }
}

/** Pick up a run that was started before this page was loaded. */
async function loadLatest(roomId: string) {
  if (loadedRooms.has(roomId) || jobs.has(roomId)) return;
  loadedRooms.add(roomId);
  try {
    const { job } = await scopedRoomFetch<{ job: ServerPromptJob | null }>(roomId, "/prompt-jobs/latest");
    if (!job || jobs.has(roomId)) return;
    const running = !["done", "needs_review", "error"].includes(job.phase);
    const recentFailure = job.phase === "error" && !wasDismissed(roomId, job.id) &&
      Date.now() - Date.parse(job.updatedAt) < FAILURE_SHOWN_MS;
    // A finished set is already in the saved list.
    if (running || recentFailure) applyServerJob(roomId, job);
  } catch {
    loadedRooms.delete(roomId); // Read again the next time a page asks for it.
  }
}

export async function startBackgroundPromptJob({ roomId, profile, topics, activate = false, reuse }: {
  roomId: string;
  profile: ProfileRef;
  topics: string[];
  reuse?: ReuseQuestions;
  /** Apply the profile to the newsroom first (new newsroom). */
  activate?: boolean;
}) {
  const local: BackgroundPromptJob = {
    roomId, profile: { id: profile.id, version: profile.version }, topics, activate, reuse,
    phase: "activating", progress: 12, label: "Đang chuẩn bị sinh câu hỏi…",
  };
  loadedRooms.add(roomId);
  setJob(roomId, local);
  try {
    const { job } = await scopedRoomFetch<{ job: ServerPromptJob }>(
      roomId,
      `/brand-profiles/${encodeURIComponent(profile.id)}/versions/${profile.version}/prompt-jobs`,
      { method: "POST", body: JSON.stringify({ topics, activate, ...(reuse ? { reuse } : {}) }) },
    );
    applyServerJob(roomId, job);
  } catch (cause) {
    setJob(roomId, {
      ...local, phase: "error", progress: 100, label: "Sinh câu hỏi bị gián đoạn",
      error: extractMessage(cause, "Chưa bắt đầu được việc sinh bộ câu hỏi."),
    });
  }
}

export function retryBackgroundPromptJob(roomId: string) {
  const current = jobs.get(roomId);
  if (!current || isBackgroundPromptRunning(current)) return;
  void startBackgroundPromptJob({ roomId, profile: current.profile, topics: current.topics, activate: current.activate, reuse: current.reuse });
}

export function dismissBackgroundPromptJob(roomId: string) {
  const id = jobs.get(roomId)?.id;
  if (id) try { localStorage.setItem(dismissedKey(roomId), id); } catch { /* Storage may be disabled. */ }
  if (jobs.delete(roomId)) notify();
}

export function isBackgroundPromptRunning(job: BackgroundPromptJob | undefined): boolean {
  return !!job && (job.phase === "activating" || job.phase === "generating" || job.phase === "deduping");
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useBackgroundPromptJob(roomId?: string): BackgroundPromptJob | undefined {
  useEffect(() => { if (roomId) void loadLatest(roomId); }, [roomId]);
  return useSyncExternalStore(
    subscribe,
    () => (roomId ? jobs.get(roomId) : undefined),
    () => undefined,
  );
}
