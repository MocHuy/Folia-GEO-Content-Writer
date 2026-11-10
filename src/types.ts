export type Status =
  | "draft"
  | "researching"
  | "writing"
  | "checking"
  | "review"
  | "published"
  | "rejected"
  | "failed";
export type Page =
  | "prompt-dedup"
  | "articles"
  | "knowledge"
  | "brand"
  | "visibility"
  | "activity"
  | "users"
  | "preview"
  | "profile";
export type TrustTier = "A" | "B" | "C";

export interface SourceVersionSummary {
  version: number;
  snapshotId: string;
  contentHash: string;
  capturedAt: string;
}

export interface ExtractionQuality {
  rawCounts?: {
    tables: number;
    headings: number;
    lists: number;
    images: number;
  };
  extractedCounts?: {
    tables: number;
    headings: number;
    lists: number;
    captions: number;
  };
  textChars?: number;
  textRatio?: number;
  usedMainContent?: boolean;
  warnings?: string[];
  lossWarnings?: string[];
}

export interface SourceRawHtml {
  hash: string;
  path: string;
  bytes: number;
}

export interface SourceFetchStats {
  attemptCount: number;
  lastAttemptAt: string;
  lastOutcome: string;
}

export interface EvidenceChunk {
  id: string;
  sourceId: string;
  snapshotId: string;
  startOffset: number;
  endOffset: number;
  quote: string;
  trustTier?: TrustTier | null;
  headingPath?: string[];
  paraIndex?: number;
  metadata?: Record<string, unknown>;
}

export interface Source {
  chunks?: { id: string; quote: string; security?: { suspicious: boolean } }[];
  id: string;
  title: string;
  collection: string;
  domain: string;
  originalUrl: string | null;
  requestedUrl?: string | null;
  finalUrl?: string | null;
  origin: string;
  trustTier?: TrustTier | null;
  fetchedAt?: string;
  publishedAt?: string | null;
  usageBasis?: string;
  license?: string;
  snapshotId?: string;
  currentSnapshotId?: string;
  contentHash?: string;
  snapshotCount?: number;
  duplicateOf?: string | null;
  versions?: SourceVersionSummary[];
  rawHtml?: SourceRawHtml | null;
  extraction?: ExtractionQuality;
  fetchStats?: SourceFetchStats;
  security?: { suspicious: boolean; reasons: string[] };
  updatedAt: string;
  content: string;
}
export interface Section {
  id?: string;
  level?: 2 | 3;
  format?: "paragraph" | "list" | "steps" | "table";
  targetPromptIds?: string[];
  heading: string;
  paragraphs: string[];
  list?: string[];
  table?: string[][];
}
export interface ClaimLocation {
  heading: string;
  paragraphIndex: number;
  sentenceIndex: number;
  path: string;
  charOffset?: [number, number];
}

export interface ClaimEvidenceItem {
  chunkId: string;
  sourceId: string;
  snapshotId: string;
  originalUrl?: string | null;
  domain: string;
  trustTier?: TrustTier | null;
  quote: string;
  startOffset: number;
  endOffset: number;
  relevanceScore?: number;
  entailmentStatus?: "entails" | "refutes" | "neutral";
}

export interface Claim {
  id: string;
  unitId?: string;
  claimType?: "numerical" | "quantitative" | "comparative" | "qualitative";
  text: string;
  verdict: "supported" | "contradicted" | "unverifiable";
  abstainReason?:
    | "no_relevant_sources"
    | "low_retrieval_confidence"
    | "insufficient_evidence_density"
    | "tier_insufficient"
    | "untrusted_evidence"
    | null;
  action?: "keep" | "rewrite" | "remove";
  suggestedCorrection?: string | null;
  statusChange?: "resolved" | "persisting_issue" | "new_claim";
  sourceId: string | null;
  quote: string;
  checked?: boolean;
  explanation?: string;
  evidenceIds?: string[];
  evidence?: ClaimEvidenceItem[];
  importance?: "important" | "minor";
  location?: ClaimLocation;
  checks?: {
    subject: boolean;
    predicate: boolean;
    quantity: boolean;
    scope: boolean;
  };
}
export interface Verification {
  id: string;
  mode: "ai" | "demo-fixture";
  contentHash: string;
  contentVersion: number;
  evidenceHash: string;
  complete: boolean;
  phase: "extracting" | "checking" | "complete" | "incomplete";
  round?: number;
  units: { id: string; path: string; category: string }[];
  classifications: Record<string, { kind: string; claimIds: string[] }>;
  claims: Claim[];
  uncheckedReason?: string;
  summary?: {
    totalClaims: number;
    supported: number;
    contradicted: number;
    unverifiable: number;
    numericalClaims: number;
    passGate: boolean;
    score?: number;
    issues?: string[];
  };
}
export interface Trace {
  id: string;
  at: string;
  node: string;
  message: string;
  kind: string;
}
export interface Article {
  writerMissingInfo?: string[];
  citations?: Citation[];
  targetPrompts?: { id: string; text: string }[];
  targetPromptsOrigin?: "selected" | "topic";
  metaDescription?: string;
  secondaryKeywords?: string[];
  outline?: OutlinePlan;
  editorReview?: EditorReview;
  writerValidation?: WriterValidation;
  researchMode?: "web" | "library";
  engine?: "ai" | "demo";
  model?: string;
  evidenceSources?: Source[];
  validationIssues?: string[];
  lastError?: string;
  review?: { score: number; summary: string; issues: string[] };
  verification?: Verification | null;
  verificationHistory?: Verification[];
  contentVersion?: number;
  contentHash?: string;
  approvalReasons?: string[];
  approvalCurrent?: boolean;
  llmCalls?: {
    node: string;
    model: string;
    totalTokens: number;
    inputTokens: number;
    outputTokens: number;
    latencyMs: number;
  }[];
  id: string;
  title: string;
  keyword: string;
  intent: string;
  status: Status;
  score: number | null;
  content: Section[];
  excerpt: string;
  wordCount: number;
  createdAt: string;
  updatedAt: string;
  author: string;
  aiDisclosure: boolean;
  progress: number;
  sourceIds: string[];
  claims: Claim[];
  trace: Trace[];
}
export interface Citation {
  sourceId: string;
  chunkId: string;
  location: string;
}
export interface OutlinePlan {
  title: string;
  meta_description: string;
  primary_keyword: string;
  secondary_keywords: string[];
  target_prompts: { id: string; text: string }[];
  sections: {
    id: string;
    heading: string;
    level: number;
    answer_first: string;
    points: string[];
    format: string;
    needs_citation: boolean;
    target_prompt_ids: string[];
  }[];
  faq: { question: string; target_prompt_ids: string[] }[];
}
export interface EditorItem {
  rule_id: string;
  group: "seo" | "geo" | "brand" | "compliance";
  passed: boolean;
  method: "rule" | "llm";
  location: string;
  message: string;
  suggestion: string;
}
export interface EditorReview {
  id: string;
  revisionId: string;
  contentHash: string;
  rubricVersion: string;
  score: number;
  verdict: "pass" | "revise" | "fail";
  method: string;
  compliance: boolean;
  items: EditorItem[];
}
export interface WriterValidation {
  contentHash: string;
  wordCount: number;
  passed: boolean;
  issues: {
    rule_id: string;
    severity: "error" | "warning";
    group: string;
    location: string;
    message: string;
    suggestion: string;
  }[];
  similarity: {
    ratio: number;
    threshold: number;
    passed: boolean;
    complete: boolean;
    matches: { kind: string; id: string; location: string; text: string }[];
  };
}
export interface Brand {
  name: string;
  tagline: string;
  description: string;
  audience: string;
  voice: string;
  forbidden: string;
  personas?: { name: string; need: string }[];
  competitors?: { name: string; aliases: string[]; note?: string }[];
  approvedClaims?: { claim: string; evidenceId: string }[];
  products: { name: string; detail: string; price: string }[];
}
export interface Measurement {
  id: string;
  at: string;
  mode: string;
  total: number;
  repeats: number;
  before: number;
  after: number;
  rate: number;
  publishedCount: number;
  rows: {
    id: string;
    prompt: string;
    before: number;
    after: number;
    citations: string[];
  }[];
}
export interface Workspace {
  research?: ResearchStatus | null;
  brand: Brand;
  sources: Source[];
  articles: Article[];
  measurements: Measurement[];
  mode: "demo" | "ai-enabled";
  ai?: {
    configured: boolean;
    provider: string | null;
    model: string | null;
    models: string[];
  };
}

export interface DomainStatsItem {
  attempts: number;
  success: number;
  failure: number;
  cacheHit: number;
  retries: number;
  statusCodes: Record<string, number>;
  errorCodes: Record<string, number>;
  failureStages: Record<string, number>;
}

export interface FetchFailureItem {
  fetchCallId: string;
  requestedUrl: string;
  finalUrl: string | null;
  domain: string;
  attempt: number;
  failureStage: string;
  outcome: string;
  errorCode: string;
  errorMessage: string;
  httpStatus: number | null;
  retryable: boolean;
  durationMs: number;
  timestamp: string;
}

export interface ResearchStatus {
  configured: boolean;
  provider: string;
  canFetch: boolean;
  allowedDomains: string[];
  maxResults: number;
  domainTiers?: Record<string, string>;
  recentFailures?: FetchFailureItem[];
  domainStats?: Record<string, DomainStatsItem>;
}
