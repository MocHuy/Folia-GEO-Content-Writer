import type { NewsroomRole } from "./features/newsrooms/types";

export type AgentTiming = {
  runId: string;
  spans: [string, number, number][];
  active?: [string, number][];
};

export type Role = "admin" | "editor" | "writer" | "reviewer";
export type Status =
  | "draft"
  | "researching"
  | "writing"
  | "checking"
  | "review"
  | "published"
  | "rejected"
  | "paused_by_budget"
  | "failed_budget"
  | "failed";
export type Page =
  | "knowledge"
  | "brand-workflow"
  | "prompt-dedup"
  | "brand-visibility"
  | "articles"
  | "preview"
  | "profile";
export type AdminPage = "users" | "agents" | "usage" | "operations" | "errors" | "evaluations";
export type NavigationPage = Page | AdminPage | "home" | "newsrooms" | "collaboration";
export type TrustTier = "A" | "B" | "C";

export interface SourceVersionSummary {
  version: number;
  snapshotId: string;
  contentHash: string;
  capturedAt: string;
}

export interface ExtractionQuality {
  status?: "extracted" | "incomplete";
  reasons?: string[];
  textScope?: string;
  charset?: string;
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
  hash?: string;
  path?: string;
  bytes?: number;
  sha256?: string;
  sidecarPath?: string;
  byteSize?: number;
  storage?: string;
  kind?: string;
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
  effectiveTrustTier?: TrustTier | null;
  sourceCredibility?: SourceCredibility;
  id: string;
  title: string;
  author?: string | null;
  sourceUpdatedAt?: string | null;
  categories?: string[];
  sourceKind?: 'external_source' | 'brand_material';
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
  summaryOnly?: boolean;
  chunkCount?: number;
  currentSnapshotId?: string;
  contentHash?: string;
  textScope?: string;
  snapshotCount?: number;
  duplicateOf?: string | null;
  versions?: SourceVersionSummary[];
  rawHtml?: SourceRawHtml | null;
  extraction?: ExtractionQuality;
  fetchStats?: SourceFetchStats;
  security?: { suspicious: boolean; reasons?: string[] };
  updatedAt: string;
  content: string;
  chunks?: { id: string; quote: string; security?: { suspicious: boolean } }[];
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
  origin?: string;
  originalUrl?: string | null;
  domain?: string;
  trustTier?: TrustTier | null;
  quote: string;
  startOffset: number;
  endOffset: number;
  relevanceScore?: number;
  entailmentStatus?: "entails" | "refutes" | "neutral";
}

export interface Claim {
  reused?: boolean;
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
    | "citation_mismatch"
    | "evidence_conflict"
    | "time_scope_mismatch"
    | null;
  action?: "keep" | "rewrite" | "remove";
  suggestedCorrection?: string | null;
  statusChange?: "resolved" | "persisting_issue" | "new_claim";
  sourceId: string | null;
  quote: string;
  checked?: boolean;
  supervisorAccepted?: boolean;
  acceptedBy?: string | null;
  supervisorAcceptReason?: string | null;
  supervisorAcceptedAt?: string | null;
  explanation?: string;
  evidenceAssessment?: {
    method: string;
    metrics: Record<string, "pass" | "partial" | "fail" | "unknown">;
    items: { evidenceId: string; sourceId: string; quote: string; reason: string;
      relation: "entails" | "refutes" | "neutral"; tier: string | null;
      currency: "pass" | "fail" | "unknown"; publishedAt?: string | null }[];
  };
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
  mode?: "ai" | "demo-fixture";
  articleId?: string;
  headline?: string;
  contentHash: string;
  contentVersion?: number;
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

export interface ActivityPage {
  url: string;
  title?: string;
  status: "opening" | "read" | "unavailable" | "excluded";
  code?: string;
  reason?: string;
}

export interface SourceCredibility {
  errorCode?: string;
  cacheHit?: boolean;
  knownWeight?: number;
  attempts?: { attempt: number; repair: boolean; durationMs: number; status: string; code?: string;
    issues?: { criterion?: string; field?: string; issue?: string }[] }[];
  rubricVersion: string;
  sourceId: string;
  url: string;
  snapshotId?: string;
  summaryOnly?: boolean;
  chunkCount?: number;
  assessedAt: string;
  method: 'llm' | 'fixture' | 'unavailable';
  score: number | null;
  threshold: number;
  status: 'accepted' | 'rejected' | 'insufficient' | 'unavailable';
  reason: string;
  criteria: Partial<Record<'trust' | 'expertise' | 'authority' | 'experience' | 'transparency', {
    rating: number | null;
    reason: string;
    evidence: { field: string; quote: string }[];
  }>>;
}

export interface ResearchEvent {
  elapsedMs?: number;
  remainingMs?: number;
  searched?: number;
  assessmentCounts?: Record<string, number>;
  diagnostics?: {
    candidateChunks: number;
    coverage?: string;
    missingQuestions?: string[];
    chunks: { chunkId: string; question: string; retrievalScore?: number;
      scores: Record<string, number>; passedCredibility: boolean; relevanceAssessed: boolean;
      relevant: boolean | null; selected: boolean; questionIndexes: number[] }[];
  };
  sourceId?: string;
  sourceCredibility?: SourceCredibility;
  sourceType?: string | null;
  researchStage?: "discovery" | "allowlist";
  citations?: string;
  missingQuestions?: string[];
  phase: "answer" | "plan" | "query" | "domain" | "check" | "policy" | "fetch" | "credibility" | "selection" | "coverage" | "expansion" | "complete";
  status: string;
  message: string;
  at?: string;
  query?: string;
  queries?: string[];
  scope?: "free" | "allowlist";
  domains?: string[];
  candidates?: { url: string; domain?: string; title?: string }[];
  url?: string;
  domain?: string;
  title?: string;
  check?: string;
  code?: string;
  reason?: string;
  evidenceUrl?: string;
  trustTier?: string | null;
  organization?: string | null;
  categories?: string[];
  maxAssessments?: number;
  maxSearches?: number;
  timeBudgetSeconds?: number;
  targetDomains?: number;
  selectedDomains?: number;
  selectedSources?: number;
  pendingUrls?: number;
  stopReason?: string;
  coverage?: string;
}

export interface DraftPreview {
  title: string;
  excerpt: string;
  sections: Section[];
  sourceIds: string[];
}

export interface SupervisorSummary {
  state: "watching" | "analyzing" | "coordinating" | "escalated" | "ready" | "stale";
  llmCalls: number;
  maxLlmCalls: number;
  autoRevisions: number;
  maxAutoRevisions: number;
  interventions: number;
  lastSummary: string;
  evidenceSummary?: {
    total: number;
    supported: number;
    unverifiable: number;
    contradicted: number;
    citationMismatch: number;
    resolvedFromPrevious: number;
    removedDelta: number;
  } | null;
  metrics?: {
    totalLlmMs: number;
    inputTokens: number;
    outputTokens: number;
  };
}

export interface ActiveArticleActivity {
  agentTiming?: AgentTiming;
  verificationSnapshot?: { claims: Claim[] };
  claimIds?: string[];
  runningNodes?: string[];
  stopRequested?: boolean;
  supervisorState?: "watching" | "analyzing" | "coordinating" | "escalated" | "ready" | "stale";
  node: string;
  at: string;
  message: string;
  subject?: string;
  criterion?: string;
  batchCount?: number;
  model?: string;
  page?: ActivityPage;
  preview?: DraftPreview;
  sectionIds?: string[];
  location?: string;
  revising?: boolean;
  researchEvents?: Trace[];
}

export interface Trace {
  id: string;
  at: string;
  stage?: string;
  agent?: string;
  node?: string;
  message?: string;
  kind: string;
  model?: string;
  activityId?: string;
  supplementalRound?: number;
  recipient?: "research" | "curator" | "outline" | "writer" | "check" | "editor" | "supervisor";
  actor?: string;
  points?: string[];
  editorialNote?: string;
  selection?: string;
  page?: ActivityPage;
  subject?: string;
  criterion?: string;
  batchCount?: number;
  location?: string;
  researchEvent?: ResearchEvent;
  researchQueries?: string[];
}

export interface ArticleAssignment {
  writer: string | null;
  reviewer: string | null;
}

export interface RefreshFinding {
  id: string;
  category: string;
  location: string;
  before: string;
  reason: string;
  prompt?: string;
  evidence?: { sourceId: string; chunkId?: string; quote?: string; title?: string; url?: string }[];
}

export interface RefreshChange {
  id: string;
  location: string;
  before: string;
  after: string;
  reason: string;
  categories: string[];
  evidence?: { sourceId: string; chunkId?: string; quote?: string; title?: string; url?: string }[];
}

export interface RefreshProposal {
  additionalSources?: Pick<Source, 'id' | 'title' | 'originalUrl' | 'snapshotId'>[];
  origin?: 'ai';
  model?: string;
  scope?: 'all' | 'selected';
  id: string;
  status: "pending" | "approved" | "rejected";
  decision: "keep" | "patch" | "rewrite";
  createdAt: string;
  baseContentVersion?: number;
  baseContentHash?: string;
  changedBlockRatio: number;
  requiresWriter: boolean;
  findings: RefreshFinding[];
  changes: RefreshChange[];
  rejectionReason?: string;
}

export interface Article {
  agentTiming?: AgentTiming;
  calendarId?: string;
  scheduledPublish?: {
    plannedFor: string;
    plannedTime: string;
    calendarId?: string | null;
    autoPublishOnApprove?: boolean;
    updatedAt?: string;
    updatedBy?: string;
  } | null;
  calendarRelatedArticles?: { articleId: string; title: string }[];
  researchConsent?: { id: string; status: 'pending' | 'accepted' | 'declined' | 'consumed'; requests: { text: string; reason: string; section_id: string }[] };
  stageBudgets?: Record<string, { limit: number; calls: number; retries: number; fallbacks: number }>;
  categoryAssignment?: { mode: "auto" | "manual"; status: "applied" | "failed" | "deferred"; model?: string };
  id: string;
  categories?: string[];
  sourceWarnings?: { domain?: string; message: string; reason: string; at: string }[];
  title: string;
  topic?: string;
  keyword: string;
  intent: string;
  status: Status;
  stage?: string;
  score: number | null;
  content: Section[];
  sections?: Section[];
  excerpt: string;
  wordCount: number;
  createdAt: string;
  updatedAt: string;
  author: string;
  createdBy?: string;
  lastEditedBy?: string;
  archivedAt?: string | null;
  archivedBy?: string | null;
  assignment?: ArticleAssignment;
  n5SubmissionId?: string;
  n5ApprovalId?: string;
  aiDisclosure: boolean;
  progress: number;
  stageIndex?: number;
  summaryOnly?: boolean;
  summaryBaseline?: {
    status: Status;
    stageIndex: number;
    progress: number;
    engine: string;
    lastError?: string | null;
    lastFailureCode?: string | null;
    supervisorState?: string | null;
    activeMessage?: string | null;
    approvalReasonsCount: number;
  };
  sectionCount?: number;
  claimSummary?: { total: number; supported: number; accepted?: number; unverifiable: number; contradicted: number };
  traceCount?: number;
  queuePosition?: number | null;
  sourceIds: string[];
  articleSources?: {
    id: string; articleId: string; sourceId?: string; snapshotId?: string;
    originalUrl: string | null; normalizedUrl: string; domain?: string;
    sourceKind: 'external_source' | 'brand_material';
    contentStatus: 'not_fetched' | 'ready' | 'fetch_failed';
    tierMode: 'inherited' | 'override'; domainAssessmentId?: string | null;
    versions: string[]; removedAt?: string; metadataOverrides?: Record<string, unknown>;
  }[];
  sourceUsage?: { articleId: string; sourceId: string; snapshotId: string; chunkId: string;
    contentVersion: number; location: string; usedAt: string }[];
  keywords?: string[];
  primaryKeyword?: string;
  summary?: string;
  writerMissingInfo?: string[];
  citations?: Citation[];
  targetPrompts?: { id: string; text: string }[];
  targetPromptsOrigin?: "selected" | "topic";
  metaDescription?: string;
  secondaryKeywords?: string[];
  outline?: OutlinePlan;
  pendingOutline?: OutlinePlan;
  editorReview?: EditorReview;
  writerValidation?: WriterValidation;
  researchMode?: "web" | "library";
  engine?: "ai" | "demo";
  model?: string;
  writerContractVersion?: number;
  tokens?: number;
  cost?: number;
  evidenceSources?: Source[];
  evidenceHistory?: Source[];
  validationIssues?: string[];
  lastError?: string;
  lastFailure?: { stage: string; code: string } | null;
  review?: { score: number; summary: string; issues: string[] };
  verification?: Verification | null;
  verificationHistory?: Verification[];
  factcheckExhausted?: boolean;
  contentVersion?: number;
  contentHash?: string;
  approvalReasons?: string[];
  approvalCurrent?: boolean;
  wordpressPublication?: {
    current: boolean;
    url?: string | null;
    remoteId?: string | null;
    jobId: string;
  } | null;
  unresolvedNumericalClaims?: number;
  passVerificationGate?: boolean;
  publicationGate?: {
    ready: boolean;
    reasons: string[];
    schemaReady: boolean;
    wordpressReady: boolean;
  };
  wordpress?: {
    postId?: number;
    postUrl?: string;
    status?: string;
    publishedAt?: string;
    lastSyncedAt?: string;
    lastError?: string;
  };
  llmCalls?: {
    node: string;
    model: string;
    totalTokens: number;
    inputTokens: number;
    outputTokens: number;
    latencyMs: number;
  }[];
  claims: Claim[];
  trace: Trace[];
  supervisor?: SupervisorSummary | null;
  activeActivity?: ActiveArticleActivity | null;
  activityId?: string;
  editorialRequest?: { kind: "outline" | "comment" | "chat" };
  refreshState?: string;
  refreshProposal?: RefreshProposal;
  researchResult?: { sourceAssessments?: SourceCredibility[] };
  webResearch?: { skipped?: { url: string }[]; fetchedAt?: string;
    budget?: { timeBudgetSeconds: number; searches: number; maxSearches: number } };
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
  profileRef?: { id: string; version: number };
  name: string;
  website?: string;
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

export interface User {
  id: string;
  name: string;
  email: string;
  role: Role;
  avatar: string;
}

export interface Activity {
  id: string;
  userId: string;
  action: string;
  target: string;
  time: string;
  timestamp?: number;
}

export interface ArticleProgress {
  id: string;
  status: Status;
  stageIndex?: number;
  progress: number;
  updatedAt: string;
  activityId?: string;
  contentVersion?: number;
  contentHash?: string;
  contentChanged?: boolean;
  wordCount?: number;
  sectionCount?: number;
  claimSummary?: { total: number; supported: number; accepted?: number; unverifiable: number; contradicted: number };
  lastError?: string | null;
  lastFailure?: Article["lastFailure"];
  supervisor?: Article["supervisor"];
  researchConsent?: Article["researchConsent"];
  activeActivity?: Article["activeActivity"];
  traceDelta: Trace[];
  traceTotal?: number;
  queuePosition?: number | null;
  factcheckExhausted?: boolean;
  approvalCurrent?: boolean;
  approvalReasons?: string[];
}

export interface Workspace {
  view?: "full" | "summary";
  sourceMembershipCount?: number;
  membership?: {
    id: string;
    role: NewsroomRole;
    canPublish: boolean;
  };
  brand: Brand;
  sources: Source[];
  articles: Article[];
  mode: "demo" | "ai-enabled";
  ai?: {
    configured: boolean;
    provider: string | null;
    model: string | null;
    models: string[];
  };
  research?: ResearchStatus | null;
  users?: User[];
  activities?: Activity[];
  config?: {
    llmProvider: string;
    llmModel: string;
    temperature: number;
    geoRouting: boolean;
    serpProvider: string;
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
  domainPolicy?: { domain: string; tier: string; topics: string[] }[];
  policyVersion?: number;
  excludedDomains?: string[];
  configured: boolean;
  provider: string;
  canFetch: boolean;
  allowedDomains: string[];
  maxResults: number;
  domainTiers?: Record<string, string>;
  recentFailures?: FetchFailureItem[];
  domainStats?: Record<string, DomainStatsItem>;
}
