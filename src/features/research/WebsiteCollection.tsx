import { useState } from "react";
import { Globe, Loader2 } from "lucide-react";
import { post } from "../../api";

export type WebsiteCrawl = {
  sources: { id: string; title: string }[];
  skipped: { url?: string; message: string }[];
  alreadyStored?: number;
  limited?: boolean;
};

export function crawlMessage(result: WebsiteCrawl) {
  return `Đã lưu ${result.sources.length} trang vào tài liệu thương hiệu` +
    (result.alreadyStored ? ` · ${result.alreadyStored} trang đã có` : "") +
    (result.limited ? " · Còn trang chưa xử lý, bấm thu thập tiếp" : "") +
    (result.skipped.length ? ` · ${result.skipped.length} lượt tải chưa thành công` : "");
}

export default function WebsiteCollection({ refresh }: { refresh: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<WebsiteCrawl | null>(null);
  const [error, setError] = useState("");
  async function collect() {
    setBusy(true); setError(""); setResult(null);
    try {
      const value = await post<WebsiteCrawl>("/research/website");
      setResult(value);
      await refresh();
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }
  return <div className="website-collection">
    <button className="button button-secondary" disabled={busy} onClick={collect} type="button">
      {busy ? <Loader2 size={15} className="spin" /> : <Globe size={15} />}
      {busy ? "Đang đọc website và lưu nội dung…" : "Thu thập bài từ website thương hiệu"}
    </button>
    <div role="status" aria-live="polite">{result && crawlMessage(result)}</div>
    {result && result.skipped.length > 0 && <details><summary>Chi tiết trang chưa thu thập</summary>
      <ul>{result.skipped.map((item, i) => <li key={i}>{item.url && <span>{item.url}: </span>}{item.message}</li>)}</ul>
    </details>}
    {error && <p role="alert" className="form-error">{error}</p>}
  </div>;
}
