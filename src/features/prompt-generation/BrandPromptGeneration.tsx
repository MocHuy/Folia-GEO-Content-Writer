import type { ReactNode } from "react";
import { post } from "../../api";
import type { BrandProfile } from "../brand-brief/types";
import PromptGenerationPanel from "./PromptGenerationPanel";
import { AI_TOPIC_SUGGESTION_COUNT } from "./types";
import type { PromptGenerator, PromptHandoff, PromptResult, PromptSet, ReusablePromptSet } from "./types";

export function savePromptInput(brand: BrandProfile, promptSet: PromptSet, setName?: string) {
  return post<{ key: string }>("/b04/inputs", {
    brand,
    prompt_set: promptSet,
    origin: "user_supplied",
    ...(setName ? { set_name: setName } : {}),
  });
}

// The server runs generation, saving and dedup as one job; handoff.start begins it.
const generate: PromptGenerator = async () => {
  throw new Error("Việc sinh câu hỏi chạy trên máy chủ.");
};

/** Topics of the sets already saved, so AI suggestions for a new set do not repeat them. */
function suggestTopicsFor(existingTopics: string[]) {
  return async (profile: BrandProfile): Promise<string[]> => {
    const attrs = profile.attributes;
    const result = await post<{ topics?: string[] }>("/newsrooms/suggest-topics", {
      brand: {
        name: attrs.name || "",
        description: attrs.description || "",
        audience: attrs.audience || "",
        voice: attrs.voice || "",
        products: attrs.products,
      },
      personas: attrs.personas.map(({ name, need }) => ({ name, need })),
      competitors: (attrs.competitors || []).map(c => c.name),
      existingTopics,
      suggestionCount: AI_TOPIC_SUGGESTION_COUNT,
    });
    return (result.topics || []).map(t => t.trim()).filter(Boolean).slice(0, AI_TOPIC_SUGGESTION_COUNT);
  };
}

export default function BrandPromptGeneration({ profile, handoff, initialResult, initialTopics, showTechnical = false, compactHeaderRight, existingSets = [], reuseSets, topicCounts, topicFilter, onTopicFilter }: {
  profile: BrandProfile;
  /** Saved sets of this profile: their topics are kept out of AI suggestions and flagged when repeated. */
  existingSets?: { label: string; topics: string[] }[];
  /** Questions per topic in the set that passed B04. */
  reuseSets?: ReusablePromptSet[];
  topicCounts?: Record<string, number>;
  topicFilter?: string;
  onTopicFilter?: (topic: string) => void;
  handoff: PromptHandoff;
  initialResult?: PromptResult;
  initialTopics?: string[];
  showTechnical?: boolean;
  compactHeaderRight?: ReactNode;
}) {
  return <section className="prompt-generation brand-prompt-generation" aria-labelledby="brand-prompt-title">
    <h2 id="brand-prompt-title" className="sr-only">Sinh bộ câu hỏi</h2>
    <PromptGenerationPanel brand={profile} generate={generate} mode="provider" handoff={handoff}
      initialResult={initialResult} initialTopics={initialTopics} suggestTopics={suggestTopicsFor([...new Set(existingSets.flatMap(item => item.topics))])}
      existingSets={existingSets} reuseSets={reuseSets} topicCounts={topicCounts}
      topicFilter={topicFilter} onTopicFilter={onTopicFilter}
      showTechnical={showTechnical} compactHeaderRight={compactHeaderRight} />
  </section>;
}
