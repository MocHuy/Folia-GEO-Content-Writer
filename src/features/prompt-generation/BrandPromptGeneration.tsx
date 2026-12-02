import { ListChecks } from "lucide-react";
import { ApiError, post } from "../../api";
import type { BrandProfile } from "../brand-brief/types";
import PromptGenerationPanel from "./PromptGenerationPanel";
import type { PromptFailure, PromptGenerator, PromptHandoff, PromptResult, PromptSet } from "./types";

type ProfileRef = Pick<BrandProfile, "id" | "version">;

const versionPath = ({ id, version }: ProfileRef) =>
  `/brand-profiles/${encodeURIComponent(id)}/versions/${version}`;

export function savePromptInput(brand: BrandProfile, promptSet: PromptSet) {
  return post<{ key: string }>("/b04/inputs", { brand, prompt_set: promptSet, origin: "user_supplied" });
}

const generate: PromptGenerator = async (profile, topics) => {
  try {
    const result = await post<PromptResult>(`${versionPath(profile)}/prompts`, { topics });
    const reference = result.prompt_set.brand_profile;
    if (!result.report.passed || result.origin !== "provider" ||
        reference.id !== profile.id || reference.version !== profile.version) return result;
    try {
      const saved = await savePromptInput(profile, result.prompt_set);
      return { ...result, savedInputKey: saved.key };
    } catch (cause) {
      const detail = cause instanceof Error ? cause.message : "Lần lưu tự động gặp lỗi.";
      return { ...result, saveError: detail };
    }
  } catch (cause) {
    if (cause instanceof ApiError && cause.payload && typeof cause.payload === "object" &&
        "attempts" in cause.payload && "error" in cause.payload) {
      return cause.payload as PromptFailure;
    }
    throw cause;
  }
};

export default function BrandPromptGeneration({ profile, handoff, initialResult }: {
  profile: BrandProfile;
  handoff: PromptHandoff;
  initialResult?: PromptResult;
}) {
  return <section className="prompt-generation brand-prompt-generation" aria-labelledby="brand-prompt-title">
    <h2 id="brand-prompt-title"><ListChecks size={20} aria-hidden="true" />Sinh tập câu hỏi</h2>
    <PromptGenerationPanel brand={profile} generate={generate} mode="provider" handoff={handoff} initialResult={initialResult} />
  </section>;
}
