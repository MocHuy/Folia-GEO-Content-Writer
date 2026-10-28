export type JsonSchema = Record<string, unknown>;
export type Verdict = 'supported' | 'contradicted' | 'unverifiable';
export interface Section { heading: string; paragraphs: string[]; list?: string[]; table?: string[][] }
export interface Brand { name: string; description: string; voice: string; forbidden: string; products: {name:string;detail:string;price:string}[]; [key:string]:unknown }
export interface SourceInput { id:string; title:string; content:string; originalUrl?:string|null; domain?:string; collection?:string; updatedAt?:string; fetchedAt?:string; publishedAt?:string|null; license?:string; origin?:string; snapshotId?:string }
export interface Chunk { id:string; sourceId:string; snapshotId:string; originalUrl:string|null; quote:string; start:number; end:number; metadata:{title:string;domain:string;fetchedAt:string|null;publishedAt:string|null;origin:string;license:string|null}; security:{suspicious:boolean;reasons:string[]} }
export interface Source extends SourceInput { originalUrl:string|null; snapshotId:string; chunks:Chunk[]; security:{suspicious:boolean;reasons:string[]}; origin:string }
export interface Retrieval { query:string; method:'keyword-bm25'; sources:Source[]; chunks:(Chunk & {score:number})[]; totalCandidates:number; excludedChunks:number }
export interface ContentUnit { id:string; path:string; text:string; context:string; category:'title'|'excerpt'|'heading'|'paragraph'|'list'|'table'; numerical:boolean }
export interface Claim { id:string; text:string; unitId?:string; importance?:'important'|'minor'; verdict:Verdict; checked?:boolean; sourceId:string|null; quote:string; evidenceIds?:string[]; evidence?:Chunk[]; validationNote?:string; explanation?:string; semanticMethod?:string }
export interface Verification { id:string; policyVersion:string; mode:'ai'|'demo-fixture'; contentHash:string; contentVersion:number; evidenceHash:string; complete:boolean; phase:'extracting'|'checking'|'complete'|'incomplete'; units:ContentUnit[]; classifications:Record<string,{kind:'claim'|'non_claim';claimIds:string[]}>; claims:Claim[]; uncheckedReason?:string; checkedAt?:string }
export interface Usage { inputTokens:number; outputTokens:number; totalTokens:number; latencyMs:number }
export interface LlmInput { system:string; user:string; schema:JsonSchema; name:string; maxTokens:number }
export interface LlmClient { model:string; provider?:string; forModel(model:string):LlmClient; json(input:LlmInput):Promise<{data:unknown;model:string;usage:Usage}> }
export interface Outline { sections:{heading:string;points:string[];format:string}[];faq:string[] }
export interface Review { score:number;summary:string;issues:string[] }
export interface AgentArticle {
  id:string; title:string; keyword?:string; intent?:string; excerpt:string; content:Section[];
  status:string; engine?:string; model?:string|null; aiDisclosure?:boolean;
  sourceIds:string[]; claims:Claim[]; trace:{id:string;at:string;node:string;message:string;kind:string}[];
  contentVersion?:number; contentHash?:string; verification?:Verification|null;
  approval?:{contentHash:string;contentVersion:number;verificationId:string;evidenceHash:string;at:string;actor:string}|null;
  approvedAt?:string|null; evidenceSources?:Source[]; researchResult?:Retrieval;
  brandSnapshot?:Brand; skillContext?:string; outline?:Outline; review?:Review|null;
  llmCalls?:({node:string;model:string}&Usage)[]; runCallCount?:number; maxRunCalls?:number;
  revisionCount?:number; stageIndex?:number; progress?:number; score?:number|null; wordCount?:number;
  validationIssues?:string[]; lastError?:string|null; updatedAt?:string;
}
