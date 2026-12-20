export const labels = {
  brand_mentions: "Lượt nhắc thương hiệu",
  citation: "Trích dẫn website thương hiệu",
  share_of_voice: "Tỷ trọng lượt nhắc (SoV)",
  sentiment: "Sắc thái",
  prominence: "Độ nổi bật",
} as const;
export type Metric = keyof typeof labels;
const twoDigits = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
/** A tiny negative average rounds to "-0", which reads like a mistake. */
export const number = { format: (value: number) => twoDigits.format(value).replace(/^-0$/, "0") };
const pad = (value: number) => String(value).padStart(2, "0");
/** dd/MM/yyyy HH:mm, as UI_RULES T6 asks. */
export const formatDate = (value: string) => {
  const day = new Date(value);
  return `${pad(day.getDate())}/${pad(day.getMonth() + 1)}/${day.getFullYear()} ${pad(day.getHours())}:${pad(day.getMinutes())}`;
};

export function download(content: string | Blob, type: string, name: string) {
  const url = URL.createObjectURL(content instanceof Blob ? content : new Blob([content], { type: type + ";charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
