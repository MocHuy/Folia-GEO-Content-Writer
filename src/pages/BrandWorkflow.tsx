import { useCallback, useEffect, useRef, useState } from "react";
import { Check, CircleAlert, Loader2, Pencil, Plus, Sparkles } from "lucide-react";
import { api, currentNewsroomId, post } from "../api";
import { PageHeading } from "../components";
import BriefAnalysisPanel from "../features/brand-brief/BriefAnalysisPanel";
import NewsroomBrandProfile from "../features/brand-brief/NewsroomBrandProfile";
import BrandProfileEdit from "../features/brand-brief/BrandProfileEdit";
import type { BrandFields } from "../features/brand-brief/BrandFieldsEditor";
import type { NewsroomBrand } from "../features/brand-brief/NewsroomBrandProfile";
import type { BrandProfile, BriefAnalysisResult, BriefAnalyzer, ProfileSource } from "../features/brand-brief/types";
import { fieldLabels, profileSource, profileSourceLabels } from "../features/brand-brief/types";
import PromptSetPicker from "../features/prompt-generation/PromptSetPicker";
import BrandPromptGeneration, { savePromptInput } from "../features/prompt-generation/BrandPromptGeneration";
import {
  dismissBackgroundPromptJob,
  isBackgroundPromptRunning,
  retryBackgroundPromptJob,
  startBackgroundPromptJob,
  useBackgroundPromptJob,
} from "../features/prompt-generation/backgroundPromptJob";
import PromptGenerationPanel from "../features/prompt-generation/PromptGenerationPanel";
import type { PromptResult, PromptSet, ReuseQuestions, ReusablePromptSet, SavedPromptInput } from "../features/prompt-generation/types";
import PromptDedup from "./PromptDedup";
import VisibilityPanel from "../features/visibility/VisibilityPanel";
import "./brand-workflow.css";

export type BrandView = "profile" | "questions" | "measure";

type ProfileRef = Pick<BrandProfile, "id" | "version">;
interface ListedProfile extends ProfileRef { source?: ProfileSource }
const PROFILE_SOURCES: ProfileSource[] = ["newsroom", "brief"];

type StepState = "todo" | "active" | "done" | "attention";
const stepStateText: Record<StepState, string> = {
  todo: "chưa bắt đầu", active: "đang chạy", done: "đã xong", attention: "cần xử lý",
};
type SavedSet = { key: string; promptSet: PromptSet; status: string; name?: string; reusable?: ReusablePromptSet };
const SET_NAME_LIMIT = 80;
const CLAUSE_SPLIT_RE = /\s+(?:và|cho|để|với)\s+|[,;:]\s*/i;
function shortTopicSetLabel(topics: string[], fallbackNumber?: number) {
  const cleaned = topics.map(t => t.trim().replace(/\s+/g, " ")).filter(Boolean);
  const fallback = fallbackNumber ? `Bộ câu hỏi ${fallbackNumber}` : "Bộ câu hỏi trọng tâm";
  if (!cleaned.length) return fallback;
  const [first, ...rest] = cleaned;
  if (!rest.length && first.length <= 38) return first;
  const clause = first.split(CLAUSE_SPLIT_RE)[0]?.replace(/[,;:-]+$/, "").trim() || "";
  if (clause.length >= 6 && clause.length <= 28) {
    return rest.length > 0 ? `${clause} (+${rest.length} chủ đề)` : clause;
  }
  return fallback;
}
const setLabel = (item: SavedSet) => item.name || shortTopicSetLabel(item.promptSet.topics);
// The server keeps one set per topic combination; this mirrors its grouping.
const topicKey = (topics: string[]) => [...new Set(topics.map(topic => topic.split(/\s+/).filter(Boolean).join(" ").toLowerCase()))].sort().join("|");
const setStatusLabels: Record<string, string> = {
  passed: "Đã lưu", needs_review: "Cần rà soát", not_passed: "Cần xử lý", failed: "Cần xử lý",
  pending: "Đang lọc trùng", filtering: "Đang lọc trùng", idle: "Chưa lọc trùng",
};
/** Questions can use a profile the Writer cannot: name what is missing for articles. */
function writerNotice(missing: string[] = ["description", "audience", "voice"]) {
  const names = missing.map(key => (fieldLabels[key] || key).toLocaleLowerCase("vi"));
  const list = names.length > 1 ? `${names.slice(0, -1).join(", ")} và ${names.at(-1)}` : names[0];
  return `Hồ sơ đủ để sinh câu hỏi. Bổ sung ${list} ở trang Thương hiệu để dùng hồ sơ này cho bài viết.`;
}
const viewOnly = async (): Promise<never> => { throw new Error("Chỉ xem bộ câu hỏi đã lưu."); };
const viewTitles: Record<BrandView, string> = {
  profile: "Thương hiệu", questions: "Câu hỏi khách hàng", measure: "Đo độ hiện diện",
};
const analyze: BriefAnalyzer = (brief, previous) => post<BriefAnalysisResult>(
  "/brand-profiles/analyze",
  previous ? { brief, profileId: previous.id, expectedVersion: previous.version } : { brief },
);

function isReady(brand: BrandProfile) {
  return !!brand.attributes.name && brand.attributes.personas.length > 0 &&
    !brand.missing_info.some(field => field === "name" || field === "personas") && !brand.errors.length;
}

function restorePrompt(input: SavedPromptInput): PromptResult {
  return resultFromSet(input.prompt_set, input.key);
}

function resultFromSet(prompts: PromptSet, key: string): PromptResult {
  const counts: Record<string, number> = {};
  for (const prompt of prompts.prompts) counts[prompt.intent] = (counts[prompt.intent] ?? 0) + 1;
  const mentions = prompts.prompts.filter(prompt => prompt.mentions_brand).length;
  return {
    prompt_set: prompts, savedInputKey: key, origin: "provider", attempts: 0, repairs: 0,
    report: {
      passed: true, issues: [], total: prompts.prompts.length, intent_counts: counts,
      brand_mention_count: mentions, brand_mention_ratio: mentions / prompts.prompts.length,
      semantic_quality: "not_evaluated", semantic_dedup: "not_run",
    },
  };
}

export default function BrandWorkflow({ resumeKey, view, onNavigate, onApplied, onDirtyChange, onOpenSources, onOpenArticles, isAdmin = false }: {
  resumeKey: string;
  view: BrandView;
  onNavigate: (view: BrandView) => void;
  onApplied: () => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
  onOpenSources?: () => void;
  onOpenArticles?: () => void;
  isAdmin?: boolean;
}) {
  // Câu hỏi khách hàng is one page: generation (genPhase) then dedup (phase) of the saved set.
  const [genPhase, setGenPhase] = useState("idle");
  const [phase, setPhase] = useState("idle");
  const [topicCounts, setTopicCounts] = useState<Record<string, number>>();
  // Topic chosen by clicking a topic chip or the table's topic filter; both stay in step.
  const [topicFilter, setTopicFilter] = useState("");
  const onDedupState = useCallback((state: string, _key?: string, counts?: Record<string, number>) => {
    setPhase(state);
    setTopicCounts(counts);
  }, []);
  const progressList = useRef<HTMLOListElement>(null);

  const [profile, setProfile] = useState<BrandProfile>();
  const [briefProfile, setBriefProfile] = useState<BrandProfile | null>();
  const [candidate, setCandidate] = useState<PromptResult>();
  const [restoredPrompt, setRestoredPrompt] = useState<PromptResult>();
  const [input, setInput] = useState<{ key: string; promptSet: PromptSet }>();
  useEffect(() => { setTopicFilter(""); }, [input?.key]);
  // The page opens on the latest set; the set's name opens the list of the older ones.
  const [sets, setSets] = useState<SavedSet[]>([]);
  const setsRef = useRef(sets);
  setsRef.current = sets;
  const [creating, setCreating] = useState(false);
  const [panelKey, setPanelKey] = useState(0);
  // Rename acts on the current set, inline in the set row.
  const [setEdit, setSetEdit] = useState<{ kind: "rename"; value: string }>();
  const [setSaving, setSetSaving] = useState(false);
  const [setSuggesting, setSetSuggesting] = useState(false);
  const [setError, setSetError] = useState("");
  const [replacedNote, setReplacedNote] = useState("");
  const setRow = useRef<HTMLDivElement>(null);
  const [handoffPending, setHandoffPending] = useState(false);
  const [handoffError, setHandoffError] = useState("");
  const transferLock = useRef(false);
  const inputKey = input?.key ?? "";
  const inputKeyRef = useRef(inputKey);
  inputKeyRef.current = inputKey;
  // The set a finished run wrote, opened by its key: the newest saved set may be another one.
  const wantedKey = useRef("");

  const [restoredBrief, setRestoredBrief] = useState<BriefAnalysisResult>();
  const [restoring, setRestoring] = useState(true);
  // The latest profile of each source, the one on screen, and the one articles use.
  const [stored, setStored] = useState<Partial<Record<ProfileSource, ProfileRef>>>({});
  const [shown, setShown] = useState<ProfileSource>();
  const shownRef = useRef<ProfileSource>(undefined);
  const [inUse, setInUse] = useState<ProfileRef | null>();
  const onSavedProfile = useCallback((saved: BrandProfile) => {
    const source = profileSource(saved);
    shownRef.current = source;
    setShown(source);
    setStored(current => ({ ...current, [source]: { id: saved.id, version: saved.version } }));
  }, []);
  const savedProfile = restoredBrief?.profile;
  const [loadError, setLoadError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [workspace, setWorkspace] = useState<NewsroomBrand>();
  const [newBrief, setNewBrief] = useState(false);
  const [editingVersion, setEditingVersion] = useState<BrandProfile>();
  const versionEditButton = useRef<HTMLButtonElement>(null);
  const [usingProfile, setUsingProfile] = useState(false);
  const [confirmedProfile, setConfirmedProfile] = useState<Pick<BrandProfile, "id" | "version">>();
  const [profileError, setProfileError] = useState("");
  const [profileNotice, setProfileNotice] = useState("");
  const [onboardingTopics, setOnboardingTopics] = useState<string[]>([]);

  const activeRoomId = currentNewsroomId();
  const bgPromptJob = useBackgroundPromptJob(activeRoomId);
  const bgPromptRunning = isBackgroundPromptRunning(bgPromptJob);
  // The sidebar says "Cần rà soát" about this run, so the page opens on its set.
  const reviewKey = useRef<string>(undefined);
  reviewKey.current = bgPromptJob?.phase === "needs_review" ? bgPromptJob.inputKey : undefined;

  useEffect(() => {
    const onUpdated = (event: Event) => {
      const detail = (event as CustomEvent<{ roomId?: string; inputKey?: string; topics?: string[] }>).detail;
      if (!detail?.roomId || detail.roomId === activeRoomId) {
        if (detail?.inputKey) {
          // Open the new set; the server already replaced the older one with the same topics.
          wantedKey.current = detail.inputKey;
          const group = topicKey(detail.topics ?? []);
          const replaced = setsRef.current.find(item => item.key !== detail.inputKey && topicKey(item.promptSet.topics) === group);
          setReplacedNote(replaced ? `Đã thay bộ cũ “${setLabel(replaced)}” vì cùng chủ đề.` : "");
          setCreating(false);
          setCandidate(undefined);
          setHandoffError("");
        }
        setLoadAttempt(value => value + 1);
        void onApplied().catch(() => {});
      }
    };
    window.addEventListener("folio:prompts-updated", onUpdated);
    return () => window.removeEventListener("folio:prompts-updated", onUpdated);
  }, [activeRoomId, onApplied]);

  useEffect(() => {
    if (view === "questions" && bgPromptJob?.phase === "done" && sets.length > 0) {
      dismissBackgroundPromptJob(activeRoomId);
    }
  }, [activeRoomId, bgPromptJob?.phase, sets.length, view]);

  useEffect(() => {
    const controller = new AbortController();
    async function restore() {
      const { signal } = controller;
      try {
        const { items, active } = await api<{
          items: ListedProfile[];
          active?: ProfileRef | null;
        }>(
          "/brand-profiles", { signal },
        );
        if (signal.aborted) return;
        const latestOf = (source?: ProfileSource) => source && items.filter(item => item.source === source).at(-1);
        const activeSource = active ? items.find(item => item.id === active.id && item.version === active.version)?.source : undefined;
        let remembered: string | null = null;
        try { remembered = sessionStorage.getItem(resumeKey + ".source"); } catch { /* Storage may be disabled. */ }
        const chosen = PROFILE_SOURCES.find(source => source === remembered);
        // Reopening the page shows the profile in use, so trying a brief never pushes it aside.
        const latest = latestOf(shownRef.current) ?? latestOf(chosen) ?? latestOf(activeSource) ?? items.at(-1);
        setInUse(active ?? null);
        setStored(Object.fromEntries(PROFILE_SOURCES.flatMap(source => {
          const item = latestOf(source);
          return item ? [[source, { id: item.id, version: item.version }]] : [];
        })));
        setConfirmedProfile(active ?? undefined);
        if (!latest) {
          const current = await api<NewsroomBrand>("/brand-profiles/from-workspace", { signal });
          if (!signal.aborted) setWorkspace(current);
          return;
        }
        const record = await api<{
          profile: BrandProfile; profileHash: string; origin: string;
          analysis?: (Partial<Pick<BriefAnalysisResult, "suggestions" | "attempts" | "repairs" | "manualEdit" | "unreadFields">> & { onboardingTopics?: string[] }) | null; // ui-lint-ignore: TypeScript intersection, not display text.
        }>(`/brand-profiles/${encodeURIComponent(latest.id)}/versions/${latest.version}`, { signal });
        if (signal.aborted) return;
        const brand = record.profile;
        const savedTopics = Array.isArray(record.analysis?.onboardingTopics)
          ? record.analysis.onboardingTopics.map(t => String(t).trim()).filter(Boolean).slice(0, 3)
          : [];
        setOnboardingTopics(savedTopics);
        setRestoredBrief({
          origin: record.origin === "fixture" ? "fixture" : record.origin === "user" ? "user" : "provider",
          manualEdit: record.analysis?.manualEdit,
          suggestions: record.analysis?.suggestions ?? [], attempts: record.analysis?.attempts ?? 0,
          repairs: record.analysis?.repairs ?? 0, unreadFields: record.analysis?.unreadFields, profile: brand,
          saved: { id: brand.id, version: brand.version, profileHash: record.profileHash },
        });

        if (!isReady(brand)) return;

        const [inputs, runs] = await Promise.all([
          api<SavedPromptInput[]>("/b04/inputs", { signal }),
          api<{ status: string; output_key?: string | null; input?: { prompt_set?: { id: string } } }[]>("/b04/runs", { signal }),
        ]);
        if (signal.aborted) return;
        const mine = inputs.filter(item => item.origin === "user_supplied" && !item.review_of &&
          item.prompt_set.version === 1 && item.prompt_set.brand_profile.id === brand.id &&
          item.prompt_set.brand_profile.version === brand.version);
        // A manual candidate never used before must reopen on Hồ sơ, not start prompts for it.
        if (record.analysis?.manualEdit && !mine.length && (active?.id !== brand.id || active.version !== brand.version)) return;
        setProfile(brand);
        // Reviews save under new set ids that point back to the set the user created.
        const rootOf = new Map(inputs.map(item => [item.prompt_set.id, item.set_root ?? item.prompt_set.id]));
        const setOf = (id?: string) => id ? rootOf.get(id) ?? id : undefined;
        setSets(mine.map(item => {
          const relevant = runs.filter(run => setOf(run.input?.prompt_set?.id) === item.prompt_set.id);
          const finished = relevant.find(run => run.status === "passed" && run.output_key);
          const snapshot = inputs.find(row => row.key === finished?.output_key);
          const set: SavedSet = { key: item.key, promptSet: item.prompt_set, name: item.set_name, status: relevant[0]?.status ?? "idle" };
          if (snapshot) set.reusable = { key: snapshot.key, label: setLabel(set), promptSet: snapshot.prompt_set };
          return set;
        }));
        // /b04/inputs returns newest first. An older set opens only for a reason: a run just wrote it, it is the one on
        // screen while the page reads its data again, or its review is what the person came for. A key may be that of a
        // reviewed version, so it is followed back to the set the user created.
        const savedAs = (key?: string) => {
          const id = key && setOf(inputs.find(item => item.key === key)?.prompt_set.id);
          return id ? mine.find(item => item.prompt_set.id === id) : undefined;
        };
        const saved = savedAs(wantedKey.current) ?? savedAs(inputKeyRef.current) ?? savedAs(reviewKey.current) ?? mine[0];
        wantedKey.current = "";
        if (saved) {
          setInput({ key: saved.key, promptSet: saved.prompt_set });
          setRestoredPrompt(restorePrompt(saved));
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          setLoadError(error instanceof Error ? error.message : "Chưa tải được tiến độ đã lưu.");
        }
      } finally {
        if (!controller.signal.aborted) setRestoring(false);
      }
    }
    void restore();
    return () => controller.abort();
  }, [loadAttempt, resumeKey]);

  const readyProfile = briefProfile ?? (briefProfile === undefined && savedProfile && isReady(savedProfile)
    ? savedProfile : undefined);

  const awaitingUse = !!(restoredBrief?.manualEdit &&
    (profile?.id !== restoredBrief.profile.id || profile.version !== restoredBrief.profile.version));

  // Remembered only for a profile that cannot be applied to articles, so a reload still opens it.
  function rememberSource(source?: ProfileSource) {
    try {
      if (source) sessionStorage.setItem(resumeKey + ".source", source);
      else sessionStorage.removeItem(resumeKey + ".source");
    } catch { /* Storage may be disabled. */ }
  }

  function clearQuestions() {
    setPhase("idle");
    setGenPhase("idle");
    setCandidate(undefined);
    setRestoredPrompt(undefined);
    setInput(undefined);
    setSets([]);
    setCreating(false);
    setHandoffError("");
  }

  function showSource(source: ProfileSource) {
    if (source === shown) return;
    shownRef.current = source;
    setShown(source);
    clearQuestions();
    setProfile(undefined);
    setBriefProfile(undefined);
    setLoadError("");
    setProfileError("");
    setProfileNotice("");
    setRestoring(true);
    setLoadAttempt(value => value + 1);
  }

  function restoreSet(chosen: SavedSet) {
    setReplacedNote("");
    setSetEdit(undefined);
    setSetError("");
    setInput({ key: chosen.key, promptSet: chosen.promptSet });
    setRestoredPrompt(resultFromSet(chosen.promptSet, chosen.key));
    setCandidate(undefined);
    setCreating(false);
    setGenPhase("idle");
    setPhase(chosen.status);
    setHandoffError("");
    setPanelKey(value => value + 1);
  }

  function startNewSet() {
    setSetEdit(undefined);
    setSetError("");
    setReplacedNote("");
    setCreating(true);
    setInput(undefined);
    setRestoredPrompt(undefined);
    setCandidate(undefined);
    setGenPhase("idle");
    setPhase("idle");
    setHandoffError("");
    setPanelKey(value => value + 1);
  }

  const openSet = sets.find(item => item.key === inputKey);

  function focusSetRow() {
    requestAnimationFrame(() => setRow.current?.querySelector<HTMLElement>(".brand-sets-current, input")?.focus());
  }

  async function suggestSetName() {
    if (!openSet || setSaving || setSuggesting) return;
    setSetSuggesting(true);
    setSetError("");
    try {
      const res = await post<{ name?: string }>("/newsrooms/suggest-set-name", {
        brandName: profile?.attributes.name || "",
        topics: openSet.promptSet.topics,
      });
      if (res.name) {
        setSetEdit({ kind: "rename", value: res.name });
      }
    } catch (cause) {
      setSetError(cause instanceof Error ? cause.message : "AI chưa gợi ý được tên bộ câu hỏi.");
    } finally {
      setSetSuggesting(false);
    }
  }

  async function renameSet(value: string) {
    if (!openSet || setSaving) return;
    const name = value.trim().replace(/\s+/g, " ");
    if (name.length > SET_NAME_LIMIT) return setSetError(`Tên tối đa ${SET_NAME_LIMIT} ký tự.`);
    setSetSaving(true);
    setSetError("");
    try {
      const saved = await api<{ name: string | null }>("/b04/sets/" + encodeURIComponent(openSet.promptSet.id), {
        method: "PATCH", body: JSON.stringify({ name }),
      });
      setSets(current => current.map(item => item.promptSet.id === openSet.promptSet.id
        ? { ...item, name: saved.name ?? undefined } : item));
      setSetEdit(undefined);
      focusSetRow();
    } catch (cause) {
      setSetError(cause instanceof Error ? cause.message : "Chưa đổi được tên bộ câu hỏi.");
    } finally {
      setSetSaving(false);
    }
  }

  // The list shows each set's latest dedup state; the open set follows the live phase.
  useEffect(() => {
    if (!inputKey || !(phase in setStatusLabels)) return;
    setSets(current => current.map(item => item.key === inputKey && item.status !== phase ? { ...item, status: phase } : item));
  }, [inputKey, phase]);

  function showQuestions() {
    if (view !== "questions") onNavigate("questions");
    requestAnimationFrame(() => {
      progressList.current?.scrollIntoView({ block: "nearest" });
      progressList.current?.focus({ preventScroll: true });
    });
  }

  async function updateWorkspaceBrand(fields: BrandFields, expectedBrandHash: string) {
    const updated = await api<NewsroomBrand>("/brand", {
      method: "PUT", body: JSON.stringify({ ...fields, expectedBrandHash }),
    });
    setWorkspace(updated);
    setProfileError("");
    setProfileNotice("Đã lưu hồ sơ thương hiệu.");
    await Promise.all([
      api<NewsroomBrand>("/brand-profiles/from-workspace").then(setWorkspace).catch(() => {
        // The committed snapshot from PUT remains usable if reload fails.
      }),
      onApplied().catch(() => {
        setProfileNotice("Đã lưu hồ sơ thương hiệu. Chưa tải lại được dữ liệu bài viết.");
      }),
    ]);
  }

  function finishVersionEdit() {
    setEditingVersion(undefined);
    requestAnimationFrame(() => versionEditButton.current?.focus());
  }

  function saveEditedVersion(result: BriefAnalysisResult) {
    setRestoredBrief(result);
    setBriefProfile(undefined);
    setProfileError("");
    setProfileNotice("Đã lưu. Mở Câu hỏi khách hàng để áp dụng.");
    finishVersionEdit();
  }

  async function useProfile(value: BrandProfile) {
    if (usingProfile) return;
    setUsingProfile(true);
    setProfileError("");
    setProfileNotice("");
    try {
      const path = "/brand-profiles/" + encodeURIComponent(value.id) + "/versions/" + value.version;
      const preview = await api<{ canActivate: boolean; baseBrandHash: string; missingFields?: string[] }>(path + "/preview");
      if (preview.canActivate) {
        await post(path + "/activate", { confirm: true, expectedBrandHash: preview.baseBrandHash });
        setInUse({ id: value.id, version: value.version });
        rememberSource();
        await onApplied();
      } else {
        rememberSource(profileSource(value));
        setProfileNotice(writerNotice(preview.missingFields));
      }
      setConfirmedProfile({ id: value.id, version: value.version });
      selectProfile(value);
    } catch (cause) {
      setProfileError(cause instanceof Error ? cause.message : "Chưa áp dụng được hồ sơ.");
    } finally {
      setUsingProfile(false);
    }
  }

  function selectProfile(value: BrandProfile) {
    if (profile?.id !== value.id || profile.version !== value.version) {
      clearQuestions();
      setProfile(value);
    }
    showQuestions();
  }

  const onResultChange = useCallback((result: PromptResult | undefined) => {
    setCandidate(result);
    setHandoffError("");
    if (result?.savedInputKey) {
      setInput({ key: result.savedInputKey, promptSet: result.prompt_set });
    }
  }, []);

  async function openDedup() {
    if (transferLock.current || !profile || !candidate) return;
    if (input?.promptSet === candidate.prompt_set) {
      showQuestions();
      return;
    }
    transferLock.current = true;
    setHandoffPending(true);
    setHandoffError("");
    try {
      const saved = await savePromptInput(profile, candidate.prompt_set);
      setInput({ key: saved.key, promptSet: candidate.prompt_set });
      showQuestions();
    } catch (cause) {
      setHandoffError(cause instanceof Error ? cause.message : "Không lưu được bộ câu hỏi.");
    } finally {
      transferLock.current = false;
      setHandoffPending(false);
    }
  }

  function startGeneration(topics: string[], reuse?: ReuseQuestions) {
    if (!profile) return;
    setGenPhase("idle");
    setHandoffError("");
    setReplacedNote("");
    void startBackgroundPromptJob({ roomId: activeRoomId, profile, topics, reuse });
  }

  if (restoring) return <p role="status">Đang tải tiến độ thương hiệu đã lưu…</p>;

  const bgGenerating = bgPromptRunning && bgPromptJob?.phase !== "deduping";
  const bgDeduping = bgPromptRunning && bgPromptJob?.phase === "deduping";
  const generating = genPhase === "generating" || bgGenerating;
  const generationFailed = genPhase === "failed" || (!inputKey && bgPromptJob?.phase === "error");
  const filtering = !generating && (handoffPending || bgDeduping || phase === "filtering" || phase === "pending");
  const hasSet = !!inputKey && !generating;
  const dedupAttention = ["needs_review", "not_passed", "failed"].includes(phase);
  const passed = hasSet && !filtering && phase === "passed";
  const steps: { label: string; state: StepState }[] = [
    { label: "Sinh câu hỏi", state: generating ? "active" : hasSet || candidate || bgDeduping || generationFailed ? "done" : "todo" },
    { label: "Kiểm tra quy tắc", state: generationFailed ? "attention" : !generating && (hasSet || candidate || bgDeduping) ? "done" : "todo" },
    { label: "Lọc trùng", state: bgDeduping ? "active" : !hasSet ? "todo" : filtering ? "active" : passed ? "done" : dedupAttention ? "attention" : "todo" },
    { label: "Đã lưu", state: passed ? "done" : "todo" },
  ];
  const busyPhase = generating || filtering;
  const status = generating ? "Đang sinh và kiểm tra câu hỏi…"
    : generationFailed ? "Cần xử lý trước khi lưu"
    : filtering ? "Đang lọc trùng và bổ sung nếu thiếu…"
    : hasSet && phase === "needs_review" ? "Cần bạn rà soát các cặp câu"
    : hasSet && dedupAttention ? "Cần xử lý trước khi lưu" : "";
  const approvalCandidate = readyProfile && (!profile || awaitingUse ||
    confirmedProfile?.id !== readyProfile.id || confirmedProfile.version !== readyProfile.version) ? readyProfile : undefined;
  const original = input && (candidate?.prompt_set === input.promptSet ? candidate : resultFromSet(input.promptSet, input.key));

  return <section className="brand-workflow" aria-label={viewTitles[view]}>
    <PageHeading title={viewTitles[view]} />
    {loadError && <div>
      <p role="alert">{loadError}</p>
      <button type="button" className="button button-secondary" onClick={() => {
        setLoadError("");
        setRestoring(true);
        setLoadAttempt(attempt => attempt + 1);
      }}>Thử tải lại tiến độ</button>
    </div>}
    {usingProfile && <p role="status">Đang áp dụng hồ sơ cho tòa soạn…</p>}
    {profileError && <p role="alert" className="error-inline">{profileError}</p>}
    {profileNotice && view !== "measure" && <p role="status" className="brief-notice">{profileNotice}</p>}
    {view === "measure" && <VisibilityPanel inputKey={inputKey}
      profile={briefProfile ?? profile ?? savedProfile} onPrompts={() => onNavigate("questions")}
      onSources={onOpenSources} onArticles={onOpenArticles} />}

    <div className="brand-workflow-panel" hidden={view !== "profile"}>
      {stored.newsroom && stored.brief && !editingVersion && <div className="brand-source" role="group" aria-label="Hồ sơ đang xem">
        {PROFILE_SOURCES.map(source => {
          const item = stored[source]!;
          return <button key={source} type="button" aria-pressed={shown === source} disabled={usingProfile}
            onClick={() => showSource(source)}>{profileSourceLabels[source]}
            {inUse?.id === item.id && inUse.version === item.version && <span>Đang dùng</span>}</button>;
        })}
      </div>}
      {workspace && !restoredBrief && !newBrief
        ? <NewsroomBrandProfile workspace={workspace} onBrief={() => setNewBrief(true)}
            onDirtyChange={onDirtyChange} onUpdate={updateWorkspaceBrand}
            onSaved={async result => {
              setRestoredBrief(result);
              await useProfile(result.profile);
            }} />
        : <>
          {editingVersion && <BrandProfileEdit profile={editingVersion} onCancel={finishVersionEdit}
            onSaved={saveEditedVersion} onDirtyChange={onDirtyChange} />}
          <div hidden={!!editingVersion}>
            {workspace && !restoredBrief && <button type="button" className="button button-secondary"
              onClick={() => setNewBrief(false)}>Về hồ sơ tòa soạn</button>}
            <BriefAnalysisPanel key={restoredBrief ? `${restoredBrief.profile.id}/${restoredBrief.profile.version}` : "new"}
              analyze={analyze} mode="provider" initialResult={restoredBrief} onUseProfile={useProfile}
              usingProfile={usingProfile} showUseAction={false} onReadyProfileChange={setBriefProfile} onSavedProfile={onSavedProfile} hasBriefProfile={!!stored.brief}
              onEdit={result => setEditingVersion(result.profile)} editButtonRef={versionEditButton}
              clarify={(saved, attributes) => post<BriefAnalysisResult>(
                `/brand-profiles/${encodeURIComponent(saved.id)}/versions/${saved.version}/edit`, { attributes, source: "clarification" })} />
          </div>
        </>}
    </div>

    <div className="brand-questions" hidden={view !== "questions"}>
      {bgPromptJob && (bgPromptRunning || bgPromptJob.phase === "error") && (
        <div
          className={`brand-bg-job-banner${bgPromptJob.phase === "error" ? " is-error" : ""}`}
          role={bgPromptJob.phase === "error" ? "alert" : "status"}
          aria-live="polite"
        >
          <div className="brand-bg-job-head">
            <div className="brand-bg-job-copy">
              <strong>
                {bgPromptRunning && <Loader2 size={14} className="spin" aria-hidden="true" />}
                {bgPromptRunning
                  ? bgPromptJob.label
                  : "Sinh bộ câu hỏi ở nền gặp gián đoạn"}
              </strong>
              <p>
                {bgPromptRunning
                  ? `Chủ đề: ${bgPromptJob.topics.join(", ")}. Việc này chạy trên máy chủ nên bạn có thể tải lại trang hoặc làm việc ở mục khác.`
                  : bgPromptJob.error || "Chưa hoàn tất sinh bộ câu hỏi."}
              </p>
            </div>
            {bgPromptRunning ? (
              <span className="brand-bg-job-pct">{bgPromptJob.progress}%</span>
            ) : (
              <div className="brand-bg-job-actions">
                <button
                  type="button"
                  className="button button-primary"
                  onClick={() => retryBackgroundPromptJob(activeRoomId)}
                >
                  Thử lại
                </button>
                <button
                  type="button"
                  className="button button-secondary"
                  onClick={() => dismissBackgroundPromptJob(activeRoomId)}
                >
                  Đóng
                </button>
              </div>
            )}
          </div>
          {bgPromptRunning && (
            <div className="brand-bg-job-bar" aria-hidden="true">
              <span style={{ width: `${bgPromptJob.progress}%` }} />
            </div>
          )}
        </div>
      )}
      {approvalCandidate && <div className="brand-questions-empty">
        <p>Hồ sơ thương hiệu v{approvalCandidate.version} đã sẵn sàng. Xác nhận để dùng phiên bản này cho câu hỏi khách hàng.</p>
        <button type="button" className="button button-primary" disabled={usingProfile}
          onClick={() => void useProfile(approvalCandidate)}>Dùng hồ sơ này</button>
      </div>}
      {!profile || awaitingUse ? (!approvalCandidate && <div className="brand-questions-empty">
        <p>Cần một hồ sơ thương hiệu đã xác nhận trước khi sinh câu hỏi.</p>
        <button type="button" className="button button-secondary" onClick={() => onNavigate("profile")}>Mở hồ sơ thương hiệu</button>
      </div>) : (() => {
        const compactContext = !!inputKey && !generating && !handoffError;
        const unifiedSheet = compactContext && !creating;
        const progressAndStatus = <>
          <ol ref={progressList} tabIndex={-1} className="brand-progress" aria-label="Tiến trình tạo bộ câu hỏi">
            {steps.map(({ label, state }, index) => <li key={label} data-state={state}>
              <span className="brand-progress-mark" aria-hidden="true">
                {state === "done" ? <Check size={12} /> : state === "active" ? <Loader2 size={12} className="spin" />
                  : state === "attention" ? <CircleAlert size={12} /> : index + 1}
              </span>
              <span className="brand-progress-label">{label}</span>
              <span className="sr-only">: {stepStateText[state]}</span>
            </li>)}
          </ol>
          {status && (
            <div className="brand-questions-side">
              <p className={`brand-questions-status${passed ? " is-done" : ""}`} role="status" aria-live="polite">
                {busyPhase && <Loader2 size={14} className="spin" aria-hidden="true" />}{status}
              </p>
            </div>
          )}
        </>;
        return <>
          <div className={unifiedSheet ? "brand-questions-sheet" : "brand-questions-flow"}>
            {sets.length > 0 && <div className="brand-sets-wrap">
              {creating ? (
                <div className="brand-sets-creating-bar">
                  <div className="brand-sets-creating-copy">
                    <strong>Tạo bộ câu hỏi mới</strong>
                    <span>Bộ mới sẽ thay bộ hiện tại trên trang này. Kết quả các lần đo trước vẫn được giữ.</span>
                  </div>
                  <button type="button" className="button button-secondary" disabled={busyPhase}
                    onClick={() => restoreSet(sets[0])}>
                    Hủy tạo bộ mới
                  </button>
                </div>
              ) : (
                <div className="brand-sets" ref={setRow}>
                  {setEdit?.kind === "rename" ? <form className="brand-sets-rename" onSubmit={event => {
                      event.preventDefault();
                      void renameSet(setEdit.value);
                    }}>
                    <label className="brand-sets-picker is-inline">
                      <span>Tên bộ câu hỏi</span>
                      <input autoFocus value={setEdit.value} maxLength={SET_NAME_LIMIT} disabled={setSaving || setSuggesting}
                        placeholder={openSet ? shortTopicSetLabel(openSet.promptSet.topics) : "Ví dụ: Camera 200MP và sạc nhanh"}
                        onChange={event => setSetEdit({ kind: "rename", value: event.target.value })}
                        onKeyDown={event => { if (event.key === "Escape") { setSetEdit(undefined); focusSetRow(); } }} />
                    </label>
                    <button type="button" className="button button-secondary" disabled={setSaving || setSuggesting}
                      onClick={() => void suggestSetName()} title="Dùng AI tóm tắt chủ đề thành tên ngắn gọn">
                      {setSuggesting ? <Loader2 size={14} className="spin" aria-hidden="true" /> : <Sparkles size={14} aria-hidden="true" />}
                      {setSuggesting ? "Đang gợi ý…" : "Gợi ý AI"}
                    </button>
                    <button type="submit" className="button button-primary" disabled={setSaving || setSuggesting}>Lưu tên</button>
                    <button type="button" className="button button-secondary" disabled={setSaving || setSuggesting}
                      onClick={() => { setSetEdit(undefined); setSetError(""); focusSetRow(); }}>Hủy</button>
                  </form> : <>
                    <div className="brand-sets-left">
                      <PromptSetPicker value={inputKey} disabled={busyPhase || setSaving}
                        sets={sets.map(item => ({ key: item.key, label: setLabel(item), topics: item.promptSet.topics,
                          count: item.promptSet.prompts.length, status: item.status === "passed" ? undefined : setStatusLabels[item.status] }))}
                        onChange={key => { const chosen = sets.find(item => item.key === key); if (chosen) { restoreSet(chosen); focusSetRow(); } }} />
                      {openSet && <div className="brand-sets-tools">
                        <button type="button" className="brand-sets-tool" disabled={busyPhase || setSaving}
                          aria-label={`Đổi tên bộ ${setLabel(openSet)}`} title="Đổi tên bộ câu hỏi"
                          onClick={() => { setSetError(""); setSetEdit({ kind: "rename", value: openSet.name ?? "" }); }}>
                          <Pencil size={14} aria-hidden="true" /></button>
                      </div>}
                    </div>
                    <div className="brand-sets-actions">
                      <button type="button" className="button button-secondary" disabled={busyPhase || setSaving} onClick={startNewSet}>
                        <Plus size={15} aria-hidden="true" /> Tạo lại bộ câu hỏi
                      </button>
                    </div>
                  </>}
                </div>
              )}
              {setError && <p className="brand-sets-error" role="alert">{setError}</p>}
              {/* Said once the new set is saved, not while it is still being filtered. */}
              {!creating && replacedNote && passed && <p className="brand-sets-note" role="status">{replacedNote}</p>}
            </div>}
            <div className={`brand-questions-bar${compactContext ? " is-compact-context" : ""}`}>
              {compactContext ? (
                <div className="brand-workflow-panel brand-topics is-compact">
                  <BrandPromptGeneration key={`${profile.id}/${profile.version}/${panelKey}`} profile={profile}
                    initialResult={restoredPrompt}
                    initialTopics={input?.promptSet.topics ?? []}
                    showTechnical={isAdmin}
                    topicCounts={passed ? topicCounts : undefined}
                    topicFilter={passed ? topicFilter : undefined}
                    onTopicFilter={passed ? setTopicFilter : undefined}
                    compactHeaderRight={passed ? undefined : <div className="brand-compact-meta-right">{progressAndStatus}</div>}
                    handoff={{ integrated: true, collapsed: true, start: startGeneration, onProgress: setGenPhase,
                      onResultChange, open: openDedup, pending: handoffPending, error: handoffError,
                      savedSet: input?.promptSet }} />
                </div>
              ) : progressAndStatus}
            </div>
            {handoffError && <p role="alert" className="error-inline">{handoffError}</p>}
            {(!inputKey || generating || !!handoffError) && (
              <div className="brand-workflow-panel brand-topics">
                <BrandPromptGeneration key={`${profile.id}/${profile.version}/${panelKey}`} profile={profile}
                  initialResult={restoredPrompt}
                  initialTopics={!creating && sets.length === 0 ? (onboardingTopics.length > 0 ? onboardingTopics : (bgPromptJob?.topics ?? [])) : []}
                  showTechnical={isAdmin}
                  reuseSets={creating ? sets.flatMap(item => item.reusable ? [item.reusable] : []) : []}
                  existingSets={sets.filter(item => creating || item.key !== inputKey)
                    .map(item => ({ label: setLabel(item), topics: item.promptSet.topics }))}
                  handoff={{ integrated: true, collapsed: !!inputKey, start: startGeneration, onProgress: setGenPhase,
                    onResultChange, open: openDedup, pending: handoffPending, backgroundBusy: bgPromptRunning, error: handoffError,
                    failure: bgPromptJob?.phase === "error" ? bgPromptJob.failure : undefined,
                    savedSet: input?.promptSet }} />
              </div>
            )}
            {inputKey && !generating && <div className="brand-workflow-filter">
              <PromptDedup key={inputKey + "/" + String(handoffPending)} readOnly={false} inputKey={inputKey} onState={onDedupState} showTechnical={isAdmin}
                topicFilter={topicFilter} onTopicFilter={setTopicFilter} />
            </div>}
          </div>
          {original && !generating && !passed && <details className="brand-questions-origin">
            <summary>Bản trước lọc trùng: bộ câu hỏi v{original.prompt_set.version}, {original.prompt_set.prompts.length} câu</summary>
            <p>Bộ câu hỏi vừa sinh, đã đạt kiểm tra quy tắc, trước khi loại câu trùng nghĩa. Dùng để đối chiếu; bộ dùng để đo là bảng ở trên.</p>
            <PromptGenerationPanel brand={profile} generate={viewOnly} mode="provider" suppliedResult={original} />
          </details>}
        </>;
      })()}
    </div>
  </section>;
}
