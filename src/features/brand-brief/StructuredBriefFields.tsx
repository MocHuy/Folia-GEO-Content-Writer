import { useId } from "react";
import { fieldLabels } from "./types";

export type BriefFields = Record<
  "name" | "personaName" | "personaNeed" | "description" | "products" | "audience" | "website_domains" | "voice" | "other",
  string
>;

export const emptyBriefFields: BriefFields = {
  name: "", personaName: "", personaNeed: "", description: "", products: "",
  audience: "", website_domains: "", voice: "", other: "",
};

export const sampleBriefFields: BriefFields = {
  name: "Nếp Giấy",
  personaName: "Lan",
  personaNeed: "Chọn sổ dễ mang theo và đủ chỗ ghi bài trên lớp.",
  description: "Nếp Giấy cung cấp sổ tay giấy cho sinh viên.",
  products: "Sổ tay A5 kẻ dòng, sổ tay A6 bỏ túi, sổ kế hoạch theo tuần.",
  audience: "Sinh viên thường xuyên mang sổ lên lớp.",
  website_domains: "nepgiay.example",
  voice: "Gần gũi, rõ ràng, dùng ví dụ cụ thể.",
  other: "Từ cấm: Rẻ nhất thị trường.",
};

const contextFields = [
  { key: "description", label: "Giới thiệu", example: sampleBriefFields.description, multiline: true },
  { key: "products", label: "Sản phẩm hoặc dịch vụ", example: sampleBriefFields.products, multiline: true },
  { key: "audience", label: "Khách hàng mục tiêu", example: sampleBriefFields.audience, multiline: true },
  { key: "website_domains", label: "Website", example: "Tên miền hoặc URL, ví dụ nepgiay.example", multiline: false },
  { key: "voice", label: "Giọng thương hiệu", example: sampleBriefFields.voice, multiline: true },
] as const;

export function serializeBriefFields(fields: BriefFields) {
  const name = fields.name.trim();
  const personaName = fields.personaName.trim();
  const personaNeed = fields.personaNeed.trim();
  const lines: string[] = [];
  if (name) lines.push(fieldLabels.name + ": " + name);
  if (personaName && personaNeed) lines.push(fieldLabels.personas + ": " + personaName + " — " + personaNeed);
  for (const { key } of contextFields) {
    const value = fields[key].trim();
    if (value) lines.push(fieldLabels[key] + ": " + value);
  }
  if (fields.other.trim()) lines.push(fields.other.trim());
  return lines.join("\n");
}

export default function StructuredBriefFields({ fields, disabled, onChange }: {
  fields: BriefFields;
  disabled: boolean;
  onChange: (fields: BriefFields) => void;
}) {
  const id = useId();
  const incompletePersona = Boolean(fields.personaName.trim()) !== Boolean(fields.personaNeed.trim());

  function setField(key: keyof BriefFields, value: string) {
    onChange({ ...fields, [key]: value });
  }

  return <div className="brief-structured" aria-label="Các trường brief">
    <div className="brief-structured-field">
      <label htmlFor={id + "-name"}>Tên thương hiệu <span aria-hidden="true">*</span></label>
      <input id={id + "-name"} value={fields.name} disabled={disabled} placeholder={sampleBriefFields.name}
        aria-describedby={id + "-required"} onChange={event => setField("name", event.target.value)} />
    </div>
    <fieldset className="brief-persona" disabled={disabled} aria-describedby={id + "-required"}>
      <legend>Chân dung khách hàng <span aria-hidden="true">*</span></legend>
      <div className="brief-persona-fields">
        <div className="brief-structured-field">
          <label htmlFor={id + "-persona-name"}>Tên khách hàng</label>
          <input id={id + "-persona-name"} value={fields.personaName} placeholder={sampleBriefFields.personaName}
            onChange={event => setField("personaName", event.target.value)} />
        </div>
        <div className="brief-structured-field">
          <label htmlFor={id + "-persona-need"}>Nhu cầu</label>
          <textarea id={id + "-persona-need"} rows={2} value={fields.personaNeed} placeholder={sampleBriefFields.personaNeed}
            onChange={event => setField("personaNeed", event.target.value)} />
        </div>
      </div>
      {incompletePersona && <small role="status">Điền cả tên và nhu cầu để đưa chân dung vào brief.</small>}
    </fieldset>
    <small id={id + "-required"} className="brief-structured-hint">
      * Cần để sinh câu hỏi. Bạn vẫn có thể phân tích brief còn thiếu.
    </small>
    {contextFields.map(({ key, label, example, multiline }) => <div className="brief-structured-field" key={key}>
      <label htmlFor={id + "-" + key}>{label}</label>
      {multiline ? <textarea id={id + "-" + key} rows={2} value={fields[key]} placeholder={example} disabled={disabled}
        onChange={event => setField(key, event.target.value)} /> :
        <input id={id + "-" + key} inputMode="url" value={fields[key]} placeholder={example} disabled={disabled}
          onChange={event => setField(key, event.target.value)} />}
    </div>)}
    <div className="brief-structured-field brief-structured-other">
      <label htmlFor={id + "-other"}>Khác <small>(tùy chọn)</small></label>
      <textarea id={id + "-other"} rows={3} value={fields.other} disabled={disabled}
        placeholder="Ví dụ: Từ cấm: Rẻ nhất thị trường." onChange={event => setField("other", event.target.value)} />
    </div>
  </div>;
}
