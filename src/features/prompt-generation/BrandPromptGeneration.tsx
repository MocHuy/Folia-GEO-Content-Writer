import type { ReactNode } from "react";
import { ApiError, post } from "../../api";
import type { BrandProfile } from "../brand-brief/types";
import PromptGenerationPanel from "./PromptGenerationPanel";
import type { PromptFailure, PromptGenerator, PromptHandoff, PromptResult, PromptSet } from "./types";

type ProfileRef = Pick<BrandProfile, "id" | "version">;

const versionPath = ({ id, version }: ProfileRef) =>
  `/brand-profiles/${encodeURIComponent(id)}/versions/${version}`;

export function savePromptInput(brand: BrandProfile, promptSet: PromptSet, setName?: string) {
  return post<{ key: string }>("/b04/inputs", {
    brand,
    prompt_set: promptSet,
    origin: "user_supplied",
    ...(setName ? { set_name: setName } : {}),
  });
}

const generate: PromptGenerator = async (profile, topics) => {
  for (let attempt = 1; attempt <= 2; attempt += 1) {
    try {
      const result = await post<PromptResult>(`${versionPath(profile)}/prompts`, { topics });
      const reference = result.prompt_set.brand_profile;
      if (!result.report.passed || result.origin !== "provider" ||
          reference.id !== profile.id || reference.version !== profile.version) return result;
      try {
        const saved = await savePromptInput(profile, result.prompt_set, result.suggestedSetName);
        return { ...result, savedInputKey: saved.key };
      } catch (cause) {
        const detail = cause instanceof Error ? cause.message : "Lần lưu tự động gặp lỗi.";
        return { ...result, saveError: detail };
      }
    } catch (cause) {
      const isFailurePayload = cause instanceof ApiError && cause.payload && typeof cause.payload === "object" &&
        "attempts" in cause.payload && "error" in cause.payload;
      const canRetry = attempt === 1 && cause instanceof ApiError && cause.status === 502 &&
        (!isFailurePayload || Number((cause.payload as { attempts?: number }).attempts) > 0);
      if (canRetry) continue;
      if (isFailurePayload) {
        return cause.payload as PromptFailure;
      }
      throw cause;
    }
  }
  throw new Error("Chưa tạo được bộ câu hỏi. Vui lòng thử lại.");
};

async function suggestTopicsForProfile(profile: BrandProfile): Promise<string[]> {
  const attrs = profile.attributes;
  const result = await post<{ topics?: string[] }>("/newsrooms/suggest-topics", {
    brand: {
      name: attrs.name || "",
      description: attrs.description || "",
      audience: attrs.personas.map(p => p.name).join(", "),
      voice: attrs.voice || "",
    },
    personas: attrs.personas.map(({ name, need }) => ({ name, need })),
    competitors: (attrs.competitors || []).map(c => c.name),
  });
  return (result.topics || []).map(t => t.trim()).filter(Boolean).slice(0, 3);
}

export default function BrandPromptGeneration({ profile, handoff, initialResult, initialTopics, showTechnical = false, compactHeaderRight }: {
  profile: BrandProfile;
  handoff: PromptHandoff;
  initialResult?: PromptResult;
  initialTopics?: string[];
  showTechnical?: boolean;
  compactHeaderRight?: ReactNode;
}) {
  return <section className="prompt-generation brand-prompt-generation" aria-labelledby="brand-prompt-title">
    <h2 id="brand-prompt-title" className="sr-only">Sinh bộ câu hỏi</h2>
    <PromptGenerationPanel brand={profile} generate={generate} mode="provider" handoff={handoff}
      initialResult={initialResult} initialTopics={initialTopics} suggestTopics={suggestTopicsForProfile}
      showTechnical={showTechnical} compactHeaderRight={compactHeaderRight} />
  </section>;
}
