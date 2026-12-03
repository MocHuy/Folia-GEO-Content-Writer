import { useCallback, useEffect, useRef, useState } from "react";
import { ChartNoAxesColumnIncreasing, FileText, Layers, ListChecks, CheckCircle2, Loader2 } from "lucide-react";
import { api, post } from "../api";
import { PageHeading } from "../components";
import BriefAnalysisPanel from "../features/brand-brief/BriefAnalysisPanel";
import NewsroomBrandProfile from "../features/brand-brief/NewsroomBrandProfile";
import BrandProfileEdit from "../features/brand-brief/BrandProfileEdit";
import type { BrandFields } from "../features/brand-brief/BrandFieldsEditor";
import type { NewsroomBrand } from "../features/brand-brief/NewsroomBrandProfile";
import type { BrandProfile, BriefAnalysisResult, BriefAnalyzer } from "../features/brand-brief/types";
import BrandPromptGeneration, { savePromptInput } from "../features/prompt-generation/BrandPromptGeneration";
import type { PromptResult, PromptSet, SavedPromptInput } from "../features/prompt-generation/types";
import PromptDedup from "./PromptDedup";
import VisibilityPanel from "../features/visibility/VisibilityPanel";
import "./brand-workflow.css";

const steps = [
  { label: "Hồ sơ", Icon: FileText },
  { label: "Tạo câu hỏi", Icon: ListChecks },
  { label: "Lọc trùng", Icon: Layers },
];
const analyze: BriefAnalyzer = (brief, previous) => post<BriefAnalysisResult>(
  "/brand-profiles/analyze",
  previous ? { brief, profileId: previous.id, expectedVersion: previous.version } : { brief },
);

function isReady(brand: BrandProfile) {
  return !!brand.attributes.name && brand.attributes.personas.length > 0 &&
    !brand.missing_info.some(field => field === "name" || field === "personas") && !brand.errors.length;
}

function restorePrompt(input: SavedPromptInput): PromptResult {
  const { prompt_set: prompts } = input;
  const counts: Record<string, number> = {};
  for (const prompt of prompts.prompts) counts[prompt.intent] = (counts[prompt.intent] ?? 0) + 1;
  const mentions = prompts.prompts.filter(prompt => prompt.mentions_brand).length;
  return {
    prompt_set: prompts, savedInputKey: input.key, origin: "provider", attempts: 0, repairs: 0,
    report: {
      passed: true, issues: [], total: prompts.prompts.length, intent_counts: counts,
      brand_mention_count: mentions, brand_mention_ratio: mentions / prompts.prompts.length,
      semantic_quality: "not_evaluated", semantic_dedup: "not_run",
    },
  };
}

export default function BrandWorkflow({ resumeKey, onApplied, onDirtyChange }: {
  resumeKey: string;
  onApplied: () => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [step, setStep] = useState(0);
  const [phase, setPhase] = useState("idle");
  const onDedupState = useCallback((state: string) => setPhase(state), []);
  const stepNavigation = useRef<HTMLOListElement>(null);

  const [profile, setProfile] = useState<BrandProfile>();
  const [briefProfile, setBriefProfile] = useState<BrandProfile | null>();
  const [candidate, setCandidate] = useState<PromptResult>();
  const [restoredPrompt, setRestoredPrompt] = useState<PromptResult>();
  const [input, setInput] = useState<{ key: string; promptSet: PromptSet }>();
  const [handoffPending, setHandoffPending] = useState(false);
  const [handoffError, setHandoffError] = useState("");
  const transferLock = useRef(false);
  const inputKey = input?.key ?? "";
  const [measurement, setMeasurement] = useState(false);
  const [measurementInput, setMeasurementInput] = useState("");

  const [restoredBrief, setRestoredBrief] = useState<BriefAnalysisResult>();
  const [restoring, setRestoring] = useState(true);
  const savedProfile = restoredBrief?.profile;
  const [loadError, setLoadError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [workspace, setWorkspace] = useState<NewsroomBrand>();
  const [newBrief, setNewBrief] = useState(false);
  const [editingWorkspace, setEditingWorkspace] = useState(false);
  const [editingVersion, setEditingVersion] = useState<BrandProfile>();
  const versionEditButton = useRef<HTMLButtonElement>(null);
  const editing = editingWorkspace || !!editingVersion;
  const [usingProfile, setUsingProfile] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [profileNotice, setProfileNotice] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function restore() {
      const { signal } = controller;
      try {
        const { items, active } = await api<{
          items: Pick<BrandProfile, "id" | "version">[];
          active?: Pick<BrandProfile, "id" | "version"> | null;
        }>(
          "/brand-profiles", { signal },
        );
        const latest = items.at(-1);
        if (signal.aborted) return;
        if (!latest) {
          const current = await api<NewsroomBrand>("/brand-profiles/from-workspace", { signal });
          if (!signal.aborted) setWorkspace(current);
          return;
        }
        const record = await api<{
          profile: BrandProfile; profileHash: string; origin: string;
          analysis?: Partial<Pick<BriefAnalysisResult, "suggestions" | "attempts" | "repairs" | "manualEdit">> | null;
        }>(`/brand-profiles/${encodeURIComponent(latest.id)}/versions/${latest.version}`, { signal });
        if (signal.aborted) return;
        const brand = record.profile;
        setRestoredBrief({
          origin: record.origin === "fixture" ? "fixture" : record.origin === "user" ? "user" : "provider",
          manualEdit: record.analysis?.manualEdit,
          suggestions: record.analysis?.suggestions ?? [], attempts: record.analysis?.attempts ?? 0,
          repairs: record.analysis?.repairs ?? 0, profile: brand,
          saved: { id: brand.id, version: brand.version, profileHash: record.profileHash },
        });

        // A manual candidate not yet in use must reopen on Hồ sơ, not resume prompts for it.
        if (record.analysis?.manualEdit && (active?.id !== brand.id || active.version !== brand.version)) return;

        let view: string | null = null;
        try { view = sessionStorage.getItem(resumeKey); } catch { /* Storage may be disabled. */ }
        if (view === "measure") setMeasurement(true);
        if (!isReady(brand)) return;
        setProfile(brand);
        if (view === "1") setStep(1);

        const inputs = await api<SavedPromptInput[]>("/b04/inputs", { signal });
        if (signal.aborted) return;
        const saved = inputs.find(item => item.origin === "user_supplied" && !item.review_of &&
          item.prompt_set.version === 1 && item.prompt_set.brand_profile.id === brand.id &&
          item.prompt_set.brand_profile.version === brand.version);
        if (saved) {
          setInput({ key: saved.key, promptSet: saved.prompt_set });
          setRestoredPrompt(restorePrompt(saved));
          if (view === "2") setStep(2);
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

  useEffect(() => {
    if (restoring || loadError) return;
    try { sessionStorage.setItem(resumeKey, measurement ? "measure" : String(step)); }
    catch { /* Storage may be disabled. */ }
  }, [loadError, measurement, restoring, resumeKey, step]);

  const readyProfile = briefProfile ?? (briefProfile === undefined && savedProfile && isReady(savedProfile)
    ? savedProfile : undefined);

  const awaitingUse = !!(restoredBrief?.manualEdit &&
    (profile?.id !== restoredBrief.profile.id || profile.version !== restoredBrief.profile.version));
  const current = step === 0 ? briefProfile ?? savedProfile ?? profile : profile ?? savedProfile;
  const brandName = current?.attributes.name || workspace?.brand.name;


  const canOpenDedup = (step === 1 && !!candidate) || Boolean(inputKey && (step !== 0 ||
    (readyProfile && readyProfile.id === profile?.id && readyProfile.version === profile.version)));

  function goToStep(next: number) {
    setStep(next);
    stepNavigation.current?.scrollIntoView({ block: "nearest" });
    stepNavigation.current?.focus({ preventScroll: true });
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
    setProfileNotice(`Đã lưu bản v${result.profile.version}. Bấm Dùng hồ sơ này để áp dụng.`);
    finishVersionEdit();
  }

  async function useProfile(value: BrandProfile) {
    if (usingProfile) return;
    setUsingProfile(true);
    setProfileError("");
    setProfileNotice("");
    try {
      const path = "/brand-profiles/" + encodeURIComponent(value.id) + "/versions/" + value.version;
      const preview = await api<{ canActivate: boolean; baseBrandHash: string }>(path + "/preview");
      if (preview.canActivate) {
        await post(path + "/activate", { confirm: true, expectedBrandHash: preview.baseBrandHash });
        await onApplied();
      } else {
        setProfileNotice("Hồ sơ đủ để sinh câu hỏi. Bổ sung giới thiệu, khách hàng mục tiêu và giọng thương hiệu để áp dụng cho bài viết.");
      }
      selectProfile(value);
    } catch (cause) {
      setProfileError(cause instanceof Error ? cause.message : "Chưa áp dụng được hồ sơ.");
    } finally {
      setUsingProfile(false);
    }
  }

  function selectProfile(value: BrandProfile) {
    if (profile?.id !== value.id || profile.version !== value.version) {
      setPhase("idle");
      setProfile(value);
      setCandidate(undefined);
      setRestoredPrompt(undefined);
      setInput(undefined);
      setHandoffError("");
      setMeasurementInput("");
    }
    goToStep(1);
  }

  const onResultChange = useCallback((result: PromptResult | undefined) => {
    setCandidate(result);
    setHandoffError("");
    if (result?.savedInputKey) {
      setInput({ key: result.savedInputKey, promptSet: result.prompt_set });
      setMeasurementInput("");
    }
  }, []);

  async function openDedup() {
    if (transferLock.current || !profile || !candidate) return;
    if (input?.promptSet === candidate.prompt_set) {
      goToStep(2);
      return;
    }
    transferLock.current = true;
    setHandoffPending(true);
    setHandoffError("");
    try {
      const saved = await savePromptInput(profile, candidate.prompt_set);
      setInput({ key: saved.key, promptSet: candidate.prompt_set });
      setMeasurementInput("");
      goToStep(2);
    } catch (cause) {
      setHandoffError(cause instanceof Error ? cause.message : "Không lưu được bộ câu hỏi.");
    } finally {
      transferLock.current = false;
      setHandoffPending(false);
    }
  }

  async function generateAndFilter(result: PromptResult) {
    if (!profile || transferLock.current) return;
    transferLock.current = true;
    setHandoffPending(true);
    setHandoffError("");
    setPhase("filtering");
    try {
      const key = result.savedInputKey || (await savePromptInput(profile, result.prompt_set)).key;
      setInput({ key, promptSet: result.prompt_set });
      setMeasurementInput("");
      goToStep(2);
      const config = await api<{ workflow_revision: string }>("/b04/config");
      const run = await post<{ status: string }>("/b04/runs", { input_key: key,
        request_id: "integrated-" + key.replace(/[^A-Za-z0-9-]/g, "-").slice(0, 60), max_refills: 3, refill_policy: "automatic",
        workflow_revision: config.workflow_revision, confirm_provider: true });
      setPhase(run.status);
    } catch (cause) {
      setPhase("failed");
      setHandoffError(cause instanceof Error ? cause.message : "Chưa hoàn tất lọc trùng. Bạn có thể tiếp tục từ tập đã lưu.");
    } finally {
      transferLock.current = false;
      setHandoffPending(false);
    }
  }

  if (restoring) return <p role="status">Đang tải tiến độ thương hiệu đã lưu…</p>;

  return <section className="brand-workflow" aria-label="Thương hiệu">
    <PageHeading title="Thương hiệu" />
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
    {profileNotice && <p role="status" className="brief-notice">{profileNotice}</p>}
    <nav className="brand-workflow-nav" aria-label="Phân mục thương hiệu">
      <button type="button" aria-pressed={!measurement} onClick={() => setMeasurement(false)}><FileText size={16} aria-hidden="true" />Hồ sơ và câu hỏi</button>
      <button type="button" aria-pressed={measurement} disabled={editing || awaitingUse || handoffPending || phase === "generating"} onClick={() => setMeasurement(true)}><ChartNoAxesColumnIncreasing size={16} aria-hidden="true" />Đo độ hiện diện</button>
    </nav>
    {measurement && <VisibilityPanel inputKey={measurementInput || inputKey}
      profile={briefProfile ?? profile ?? savedProfile} onPrompts={() => setMeasurement(false)} />}
    <div hidden={measurement} className="brand-workflow-layout">
      <aside className="brand-workflow-sidebar" aria-label="Tiến độ tạo bộ câu hỏi">
      {brandName && <p className="brand-progress-meta">
        <strong>{brandName}</strong>
      </p>}
      <ol ref={stepNavigation} tabIndex={-1} className="brand-workflow-steps" aria-label="Tiến độ tạo bộ câu hỏi">
        {steps.map(({ label, Icon }, index) => {
          const available = index === 0 || (!awaitingUse && (
            (index === 1 && (step === 2 || !!readyProfile)) || (index === 2 && canOpenDedup)
          ));
          return <li key={label}>
            <button type="button" aria-current={index === step ? "step" : undefined}
              disabled={usingProfile || phase === "generating" || handoffPending || (index !== step && (editing || !available))} onClick={() => {
                if (index === step) return;
                if (index === 1 && step === 0 && readyProfile) void useProfile(readyProfile);
                else if (index === 2 && step === 1 && candidate) void openDedup();
                else goToStep(index);
              }}>
              <span className="brand-step-icon"><Icon size={19} aria-hidden="true" /></span>
              <span>{label}</span>
              {index < step && <CheckCircle2 size={16} className="brand-step-arrow" aria-label="Đã thực hiện" />}
            </button>
          </li>;
        })}
      </ol>
      <div className="brand-progress-status" role="status" aria-live="polite">
        {(["generating", "filtering", "pending"].includes(phase) || handoffPending) && <Loader2 size={17} className="spin" aria-hidden="true" />}
        <strong>{phase === "generating" ? "Đang sinh và kiểm tra câu hỏi" : phase === "filtering" || phase === "pending" ? "Đang lọc trùng và bổ sung nếu thiếu" : phase === "passed" ? "Bộ câu hỏi đã được lưu" : phase === "needs_review" ? "Cần bạn rà soát các cặp câu" : phase === "failed" || phase === "not_passed" ? "Cần xử lý trước khi lưu" : step === 0 ? "Xác nhận hồ sơ để bắt đầu" : "Nhập chủ đề để tạo bộ câu hỏi"}</strong>
        <p>{phase === "passed" ? "Đã đạt kiểm tra quy tắc và lọc trùng. Có thể chuyển sang đo độ hiện diện." : "Kiểm tra quy tắc và lọc trùng tự chạy sau khi tạo câu hỏi."}</p>
      </div>
      </aside>
      <div className="brand-workflow-content">
      {handoffError && <p role="alert" className="error-inline">{handoffError}</p>}
      <div className="brand-workflow-panel" hidden={step !== 0}>
        {workspace && !restoredBrief && !newBrief
          ? <NewsroomBrandProfile workspace={workspace} onBrief={() => setNewBrief(true)}
              onEditChange={setEditingWorkspace} onDirtyChange={onDirtyChange} onUpdate={updateWorkspaceBrand}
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
                usingProfile={usingProfile} onReadyProfileChange={setBriefProfile}
                onEdit={result => setEditingVersion(result.profile)} editButtonRef={versionEditButton} />
            </div>
          </>}
      </div>
      {profile && <div className="brand-workflow-panel" hidden={step !== 1}>
        <BrandPromptGeneration key={`${profile.id}/${profile.version}`} profile={profile}
          initialResult={restoredPrompt}
          handoff={{ integrated: true, onGenerated: generateAndFilter, onProgress: setPhase,
            onResultChange, open: openDedup, pending: handoffPending, error: handoffError,
            savedSet: input?.promptSet }} />
      </div>}
      {inputKey && <div className="brand-workflow-filter" hidden={step !== 2}>
        <PromptDedup key={inputKey + "/" + String(handoffPending)} readOnly={false} inputKey={inputKey} onState={onDedupState} onMeasure={key => {
          setMeasurementInput(key);
          setMeasurement(true);
          stepNavigation.current?.scrollIntoView({ block: "nearest" });
        }} />
      </div>}
      </div>
    </div>
  </section>;
}
