/** Kiểu dữ liệu của GET /api/admin/evaluations/brand-model (UC-01 và UC-07). */

/** Câu B04 tự bỏ khi bộ rà cặp kết luận cùng câu trả lời và đã hết lượt viết lại. */
export type AutoDropped = { id:string; text:string; intent:string; kept_id:string; kept_text:string; similarity:number|null; reviewer_reason?:string|null; reason:string };

/** Một tình huống UC01 do backend dựng (brand_scenario_details.run_case_details). */
export type ScenarioDetail = {
 auto_dropped?:AutoDropped[];
 id:string; available:boolean;
 input:{brief:string;topics:string[]}; checks:{id:string;title:string;expected:string;evidence?:string;passed:boolean|null}[];
 warnings:string[];reasons:{code:string;path:string;message:string}[];
 profile:{attributes:Record<string,unknown>;missing_info:string[];clarification_questions:{field:string;question:string}[];
 provenance:{path:string;quote:string;start:number;end:number;matched?:boolean}[]};
 prompts:{id:string;text:string;intent:string;persona?:string;topic?:string}[]; final_available:boolean;
 summary:{max_similarity:number|null;checked_pairs:number|null};
 trace:{event:string;phase?:string;attempt?:number;count?:number}[];
};

export type BenchmarkCase = { case_id: string; status: string; text?: string; expected?: unknown; predicted?: unknown;
  rationale?: string | null; checks?: Record<string, boolean>; annotations?: { start: number; end: number; entity: string }[] };
type Score = {
  status: string; measurement_kind: string; submitted: number; total: number;
  threshold_met: boolean | null; primary_metric_eligible: boolean;
  peer_review: { status: string; reviewer: string | null };
  metrics: Record<string, { correct: number; total: number; accuracy: number | null }>;
  recording: { model?: string | null; recorded_at?: string | null; logical_calls: number | null; usage: Record<string, { total: number | null; complete: boolean }> };
  confusion_matrix?: Record<string, Record<string, number>>;
  cases: BenchmarkCase[];
};
export type BrandAcceptanceReport = {
  uc01: Score; uc07: Score;
  mini_web: { ready: boolean; real: number; traps: number; issues: string[] };
  required_scenarios: { uc: string; id: string; status: string }[];
};
export type BrandEvaluationStatus = {
  campaign?: { id: string; state: string; phase: string; intent_completed: number; scenarios_completed: number; scenarios_passed: number;
    token_budget: number | null; charged_tokens: number; error: string | null; scenarios: {id:string;status:string}[] } | null;
  /** Lượt nghiệm thu UC-07 chạy từ trang web gần nhất. */
  uc07_campaign?: { id: string; state: string; phase: "scenarios" | "labels"; scenarios_completed: number; labels_completed: number;
    token_budget: number; charged_tokens: number; error: string | null } | null;
  outdated?: Record<string, boolean>;
  model: string | null; unavailable: string | null; report: BrandAcceptanceReport;
  progress: { suite: string; phase?: string; completed: number; total: number } | null;
};
