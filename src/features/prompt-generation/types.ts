import type { BrandProfile } from "../brand-brief/types";

export const AI_TOPIC_SUGGESTION_COUNT = 5;

export type Intent = "informational" | "navigational" | "commercial" | "transactional";
export const intentLabels: Record<Intent, string> = {
  informational: "Tìm hiểu",
  navigational: "Điều hướng",
  commercial: "Cân nhắc mua",
  transactional: "Giao dịch",
};

export interface Prompt {
  id: string; text: string; intent: Intent; topic: string; persona: string;
  keywords: string[]; mentions_brand: boolean;
}
export interface RuleIssue { code: string; path: string; prompt_id?: string;
  expected?: string | number; actual?: string | number }
export interface RuleReport {
  intent_diagnostics?: { index: number; prompt_id: string; text: string; reason: string; expected_intent: string; observed_intent: string }[];
  passed: boolean;
  issues: RuleIssue[];
  total?: number | null;
  intent_counts?: Record<string, number> | null;
  brand_mention_count?: number | null;
  brand_mention_ratio?: number | null;
  detected_mentions?: { index: number; prompt_id: string; mentions_brand: boolean }[];
  semantic_quality: string;
  semantic_dedup: string;
  /** Model-assisted review of the last attempt; reason is empty when every criterion passed. */
  quality_review?: { judgments: { id: string; reason?: string }[] } | null;
  /** Why the intent review call failed, one code per try (e.g. timeout_read). */
  intent_review_causes?: string[];
}
export interface PromptSet {
    schema_version: string; id: string; version: number;
    brand_profile: { id: string; version: number }; topics: string[]; prompts: Prompt[];
    errors: { code: string; stage: string; message: string; retryable: boolean }[];
}
export interface SavedPromptInput {
  refills_used?: number;
  key: string;
  brand: BrandProfile;
  prompt_set: PromptSet;
  origin: string;
  /** Name the user gave the whole set; absent means the topics label it. */
  set_name?: string;
  /** Set id the user created, when this input is a reviewed copy of it. */
  set_root?: string;
  review_of?: string;
  manual_ids?: string[];
  review_issues?: RuleIssue[];
}

export type ReuseQuestions = { sourceKey: string; promptIds: string[] };
export type ReusablePromptSet = { key: string; label: string; promptSet: PromptSet };

export interface PromptHandoff {
  integrated?: boolean;
  /** A set is saved and shown by Lọc trùng below: fold the topic form to one line, hide the pre-dedup table. */
  collapsed?: boolean;
  /** Starts the server job that generates, saves and dedups; the panel then only waits for it. */
  start?: (topics: string[], reuse?: ReuseQuestions) => void;
  /** Why the last server job failed, with the rejected questions. */
  failure?: PromptFailure;
  onProgress?: (phase: string) => void;
  onResultChange: (result: PromptResult | undefined) => void;
  savedSet?: PromptSet;
  open: () => void;
  pending: boolean;
  backgroundBusy?: boolean;
  error: string;
}

export interface PromptResult {
  prompt_set: PromptSet;
  origin: "fixture" | "provider";
  attempts: number; repairs: number; report: RuleReport;
  planning?: { calls: number; review_calls?: number; usage?: unknown };
  intent_review?: { calls: number };
  savedInputKey?: string;
  saveError?: string;
  suggestedSetName?: string;
}
export interface PromptFailure {
  error: { code: string; message: string; issues: RuleIssue[];
    clarification_questions: { field: string; question: string }[] };
  attempts: number; repairs: number; report: RuleReport | null;
  /** Rows of the last attempt; not saved, shown only to explain the issues. */
  candidate_prompt_set?: { prompts: Prompt[] } | null;
}
export type PromptGenerator = (brand: BrandProfile, topics: string[]) => Promise<PromptResult | PromptFailure>;

export interface SemanticDedupResult {
  status: "passed" | "not_passed" | "failed" | "needs_review";
  prompt_set: PromptSet | null;
  input_ref: { id: string; version: number } | null;
  proposed_ref: { id: string; version: number } | null;
  candidate_prompts: Prompt[];
  comparison_prompts?: Prompt[];
  report: {
    manual_check?: { accepted: boolean; error: { code: string } | null;
      judgments: ({ id: string } & Record<string, string>)[]; // ui-lint-ignore: TypeScript intersection, not display text.
      nearest: { id: string; text: string; similarity: number }[] };
    threshold: number; kept_ids: string[]; issues: RuleIssue[]; rules: RuleReport | null;
    compared_count?: number;
    embedding_model: { provider: string; name: string; revision: string | null } | null;
    embedding_origin: "fixture" | "client";
    embedding_calls: number; generator_calls: number;
    review_calls?: number; reviews?: {
      round: number; accepted_ids?: string[]; quality_accepted_ids?: string[]; duplicate_ids?: string[]; rejected_ids?: string[]; uncertain_ids?: string[];
    }[];
    pair_review_calls?: number;
    pair_reviews?: { round: number; status: string; calls: number;
      judgments: unknown[]; missing_pairs?: unknown[]; shortlisted_count?: number;
      error?: { code: string; http_status: number | null; batch_size: number; schema_issues?: { code: string; path: string; keyword: string }[] } | null }[];
    final_pairs: { checked_pairs: number; max_similarity: number | null; all_pairs_below_threshold: boolean;
      protected_pairs?: { left_id: string; right_id: string; similarity: number }[];
      review_pair_count?: number;
      review_pairs?: { left_id: string; right_id: string; similarity: number; reason: string }[];
      semantic_decisions?: { left_id: string; right_id: string; similarity: number;
        verdict: "same_answer" | "different_answers" | "uncertain"; reason: string }[];
      unreviewed_pair_count?: number;
    } | null;
    rounds: { round: number; kept_ids: string[];
      removed: { kept_id: string; dropped_id: string; similarity: number; reason?: string; explanation?: string }[] }[];
  };
}
export type SemanticDeduplicator = (brand: BrandProfile, promptSet: PromptSet) => Promise<SemanticDedupResult>;
