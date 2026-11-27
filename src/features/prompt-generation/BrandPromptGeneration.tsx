import { ListChecks } from "lucide-react";
import { ApiError, post } from "../../api";
import type { BrandProfile } from "../brand-brief/types";
import PromptGenerationPanel from "./PromptGenerationPanel";
import type { PromptFailure, PromptGenerator, PromptResult } from "./types";

type ProfileRef = Pick<BrandProfile, "id" | "version">;

const versionPath = ({ id, version }: ProfileRef) =>
  `/brand-profiles/${encodeURIComponent(id)}/versions/${version}`;

const generate: PromptGenerator = async (profile, topics) => {
  try {
    return await post<PromptResult>(`${versionPath(profile)}/prompts`, { topics });
  } catch (cause) {
    if (cause instanceof ApiError && cause.payload && typeof cause.payload === "object" &&
        "attempts" in cause.payload && "error" in cause.payload) {
      return cause.payload as PromptFailure;
    }
    throw cause;
  }
};

export default function BrandPromptGeneration({ profile, onUsePromptSet }: {
  profile: BrandProfile;
  onUsePromptSet?: (profile: BrandProfile, promptSet: PromptResult["prompt_set"]) => Promise<void>;
}) {
  return <section className="prompt-generation brand-prompt-generation" aria-labelledby="brand-prompt-title">
    <h2 id="brand-prompt-title"><ListChecks size={20} aria-hidden="true" />Sinh tập câu hỏi</h2>
    <PromptGenerationPanel brand={profile} generate={generate} mode="provider" onUsePromptSet={onUsePromptSet} />
  </section>;
}
