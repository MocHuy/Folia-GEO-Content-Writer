import type { BrandProfile } from "./types";

type Attributes = BrandProfile["attributes"];
const SCALARS = ["name", "tagline", "description", "audience", "voice"] as const;
const LISTS = ["aliases", "products", "forbidden", "website_domains"] as const;

/** Format hint shown under each answer box when answers are saved without AI. */
export const answerFormats: Record<string, string> = {
  aliases: "Mỗi dòng một tên, hoặc cách nhau bằng dấu phẩy.",
  products: "Mỗi dòng một sản phẩm, hoặc cách nhau bằng dấu phẩy.",
  forbidden: "Mỗi dòng một từ hoặc cụm từ.",
  website_domains: "Ví dụ: thuonghieu.vn",
  claims: "Mỗi dòng một tuyên bố. Tuyên bố mới được đánh dấu Chưa xác minh.",
  personas: "Mỗi dòng một người, tên trước dấu hai chấm. Ví dụ: An: cần giữ dây sạc gọn trên bàn nhỏ.",
  competitors: "Mỗi dòng một đối thủ, tên khác sau dấu hai chấm. Ví dụ: Lá Xanh: LX",
};

const lines = (text: string) => text.split("\n").map(line => line.trim()).filter(Boolean);
const terms = (text: string) => text.split(/[\n,;]/).map(term => term.trim()).filter(Boolean);
const unique = (values: string[]) => [...new Map(values.map(value => [value.toLocaleLowerCase("vi"), value])).values()];

/**
 * Turns typed answers into profile edits without AI: text fields take the answer as written, list
 * fields add the new items after the saved ones. Returns an error for a line it cannot read.
 */
export function clarifiedAttributes(attributes: Attributes, answers: Record<string, string>):
  { attributes: Record<string, unknown>; error?: string } {
  const result: Record<string, unknown> = {};
  for (const [field, raw] of Object.entries(answers)) {
    const answer = raw.trim();
    if (!answer) continue;
    if ((SCALARS as readonly string[]).includes(field)) result[field] = answer;
    else if ((LISTS as readonly string[]).includes(field)) {
      result[field] = unique([...attributes[field as typeof LISTS[number]], ...terms(answer)]);
    } else if (field === "claims") {
      result.claims = unique([...attributes.claims.map(claim => claim.text), ...lines(answer)]);
    } else if (field === "personas") {
      const rows = lines(answer).map(line => {
        const at = line.indexOf(":");
        return at > 0 ? { name: line.slice(0, at).trim(), need: line.slice(at + 1).trim() } : null;
      });
      if (rows.some(row => !row || !row.name || !row.need)) return { attributes: {}, error: answerFormats.personas };
      result.personas = [...attributes.personas.map(({ id, name, need }) => ({ id, name, need })), ...rows];
    } else if (field === "competitors") {
      const rows = lines(answer).map(line => {
        const [name, ...rest] = line.split(":");
        return { name: name.trim(), aliases: unique(terms(rest.join(":"))) };
      });
      result.competitors = [...attributes.competitors.map(({ id, name, aliases }) => ({ id, name, aliases })), ...rows];
    }
  }
  return { attributes: result };
}
