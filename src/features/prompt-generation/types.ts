import type { BrandProfile } from "../brand-brief/types";

export type Intent = "informational" | "navigational" | "commercial" | "transactional";
export interface Prompt {
  id: string; text: string; intent: Intent; topic: string; persona: string;
  keywords: string[]; mentions_brand: boolean;
}
export interface RuleIssue { code: string; path: string; prompt_id?: string }
export interface RuleReport {
  passed: boolean;
  issues: RuleIssue[];
  total?: number | null;
  intent_counts?: Record<string, number> | null;
  brand_mention_count?: number | null;
  brand_mention_ratio?: number | null;
  detected_mentions?: { index: number; prompt_id: string; mentions_brand: boolean }[];
  semantic_quality: string;
  semantic_dedup: string;
}
export interface PromptResult {
  prompt_set: {
    schema_version: string; id: string; version: number;
    brand_profile: { id: string; version: number }; topics: string[]; prompts: Prompt[];
    errors: { code: string; stage: string; message: string; retryable: boolean }[];
  };
  origin: "fixture" | "provider";
  attempts: number; repairs: number; report: RuleReport;
}
export interface PromptFailure {
  error: { code: string; message: string; issues: RuleIssue[];
    clarification_questions: { field: string; question: string }[] };
  attempts: number; repairs: number; report: RuleReport | null;
}
export type PromptGenerator = (brand: BrandProfile, topics: string[]) => Promise<PromptResult | PromptFailure>;
