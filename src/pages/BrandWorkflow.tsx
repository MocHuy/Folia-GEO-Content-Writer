import { useEffect, useRef, useState } from "react";
import { ArrowRight, FileText, Layers, ListChecks } from "lucide-react";
import { api, post } from "../api";
import BriefAnalysisPanel from "../features/brand-brief/BriefAnalysisPanel";
import type { BrandProfile, BriefAnalysisResult, BriefAnalyzer } from "../features/brand-brief/types";
import BrandPromptGeneration from "../features/prompt-generation/BrandPromptGeneration";
import type { PromptResult } from "../features/prompt-generation/types";
import PromptDedup from "./PromptDedup";
import "./brand-workflow.css";

const steps = [
  { label: "Hồ sơ thương hiệu", Icon: FileText },
  { label: "Tạo câu hỏi", Icon: ListChecks },
  { label: "Lọc trùng", Icon: Layers },
];
const analyze: BriefAnalyzer = (brief, previous) => post<BriefAnalysisResult>(
  "/brand-profiles/analyze",
  previous ? { brief, profileId: previous.id, expectedVersion: previous.version } : { brief },
);

export default function BrandWorkflow() {
  const [step, setStep] = useState(0);
  const stepNavigation = useRef<HTMLOListElement>(null);

  const [profile, setProfile] = useState<BrandProfile>();
  const [briefProfile, setBriefProfile] = useState<BrandProfile | null>();
  const [inputKey, setInputKey] = useState("");

  const [savedProfile, setSavedProfile] = useState<BrandProfile>();
  const [loadError, setLoadError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function loadLatestProfile() {
      try {
        // The API returns versions in insertion order for the current newsroom.
        const { items } = await api<{ items: Pick<BrandProfile, "id" | "version">[] }>(
          "/brand-profiles", { signal: controller.signal },
        );
        const latest = items.at(-1);
        if (!latest || controller.signal.aborted) return;
        const { profile } = await api<{ profile: BrandProfile }>(
          `/brand-profiles/${encodeURIComponent(latest.id)}/versions/${latest.version}`,
          { signal: controller.signal },
        );
        if (!controller.signal.aborted) setSavedProfile(profile);
      } catch (error) {
        if (!controller.signal.aborted) {
          setLoadError(error instanceof Error ? error.message : "Chưa tải được hồ sơ đã lưu.");
        }
      }
    }
    void loadLatestProfile();
    return () => controller.abort();
  }, [loadAttempt]);

  const resumableProfile = briefProfile === undefined ? savedProfile : undefined;
  const readyProfile = briefProfile ?? (resumableProfile &&
    resumableProfile.attributes.name && resumableProfile.attributes.personas.length > 0 &&
    !resumableProfile.missing_info.some(field => field === "name" || field === "personas") &&
    !resumableProfile.errors.length ? resumableProfile : undefined);

  const canOpenDedup = Boolean(inputKey && (step !== 0 ||
    (readyProfile && readyProfile.id === profile?.id && readyProfile.version === profile.version)));

  function goToStep(next: number) {
    setStep(next);
    stepNavigation.current?.scrollIntoView({ block: "nearest" });
    stepNavigation.current?.focus({ preventScroll: true });
  }

  function useProfile(value: BrandProfile) {
    setProfile(value);
    if (profile?.id !== value.id || profile.version !== value.version) {
      setInputKey("");
    }
    goToStep(1);
  }

  async function usePromptSet(brand: BrandProfile, promptSet: PromptResult["prompt_set"]) {
    const saved = await post<{ key: string }>("/b04/inputs", {
      brand, prompt_set: promptSet, origin: "user_supplied",
    });
    setInputKey(saved.key);
    goToStep(2);
  }

  return <section className="brand-workflow" aria-label="Thương hiệu">
    <ol ref={stepNavigation} tabIndex={-1} className="brand-workflow-steps" aria-label="Tiến độ tạo bộ câu hỏi">
      {steps.map(({ label, Icon }, index) => {
        const available = index === 0 || (index === 1 && (step === 2 || !!readyProfile)) || (index === 2 && canOpenDedup);
        return <li key={label}>
          <button type="button" aria-current={index === step ? "step" : undefined}
            disabled={index !== step && !available} onClick={() => {
              if (index === step) return;
              if (index === 1 && step === 0 && readyProfile) useProfile(readyProfile);
              else goToStep(index);
            }}>
            <span className="brand-step-icon"><Icon size={19} aria-hidden="true" /></span>
            <span>{label}</span>
            {index < steps.length - 1 && <ArrowRight size={14} className="brand-step-arrow" aria-hidden="true" />}
          </button>
        </li>;
      })}
    </ol>
    <div className="brand-workflow-panel" hidden={step !== 0}>
      {resumableProfile && <p className="brand-saved-profile">
        Hồ sơ đã lưu · {resumableProfile.attributes.name || "Chưa có tên thương hiệu"} · v{resumableProfile.version}
        {!readyProfile && " · Bổ sung tên thương hiệu và chân dung khách hàng trước khi tạo câu hỏi."}
      </p>}
      {briefProfile === undefined && loadError && <div>
        <p role="alert">{loadError}</p>
        <button type="button" className="button button-secondary" onClick={() => {
          setLoadError("");
          setLoadAttempt(attempt => attempt + 1);
        }}>Thử tải lại hồ sơ</button>
      </div>}
      <BriefAnalysisPanel analyze={analyze} mode="provider" onUseProfile={useProfile}
        onReadyProfileChange={setBriefProfile} />
    </div>
    {profile && <div className="brand-workflow-panel" hidden={step !== 1}>
      <BrandPromptGeneration key={`${profile.id}/${profile.version}`} profile={profile} onUsePromptSet={usePromptSet} />
    </div>}
    {inputKey && <div className="brand-workflow-filter" hidden={step !== 2}>
      <PromptDedup readOnly={false} inputKey={inputKey} />
    </div>}
  </section>;
}
