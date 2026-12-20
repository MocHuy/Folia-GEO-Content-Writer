/** B01 view types; this is not a replacement for the existing workspace Brand. */
export interface BrandProfile {
  schema_version: string;
  id: string;
  version: number;
  sources: { id: string; kind: string; reference: string; text: string }[];
  attributes: {
    name: string | null;
    tagline: string | null;
    description: string | null;
    audience: string | null;
    voice: string | null;
    aliases: string[];
    products: string[];
    forbidden: string[];
    website_domains: string[];
    personas: { id: string; name: string; need: string }[];
    competitors: { id: string; name: string; aliases: string[] }[];
    claims: { text: string; status: string; evidence_refs: string[] }[];
  };
  provenance: { path: string; source_id: string; quote: string; start: number; end: number }[];
  missing_info: string[];
  confirmed_absent: string[];
  clarification_questions: { field: string; question: string }[];
  errors: { code: string; stage: string; message: string; retryable: boolean }[];
}

export interface BriefAnalysisResult {
  saved?: { id: string; version: number; profileHash: string };
  profile: BrandProfile;
  suggestions: { field: string; text: string; confirmed: boolean }[];
  origin: "fixture" | "provider" | "user";
  manualEdit?: boolean;
  attempts: number;
  repairs: number;
  /** Fields the brief mentions but AI could not tie to its exact words; left empty for the user to check. */
  unreadFields?: string[];
}

export type ProfileSource = "newsroom" | "brief";
export const profileSourceLabels: Record<ProfileSource, string> = {
  newsroom: "Từ thông tin tòa soạn", brief: "Từ brief",
};
/** The newsroom keeps two profiles on screen: the one typed for it and the latest one read from a brief. */
export function profileSource(profile: Pick<BrandProfile, "sources">): ProfileSource {
  return profile.sources.some(source => source.kind === "brief") ? "brief" : "newsroom";
}

export type BriefAnalyzer = (brief: string, previous?: { id: string; version: number }) => Promise<BriefAnalysisResult>;

export const fieldLabels: Record<string, string> = {
  name: "Tên thương hiệu", tagline: "Khẩu hiệu", description: "Giới thiệu",
  audience: "Khách hàng mục tiêu", voice: "Giọng thương hiệu", aliases: "Tên gọi khác",
  products: "Sản phẩm", forbidden: "Từ cấm", website_domains: "Tên miền",
  personas: "Chân dung khách hàng", competitors: "Đối thủ", claims: "Tuyên bố thương hiệu",
};
