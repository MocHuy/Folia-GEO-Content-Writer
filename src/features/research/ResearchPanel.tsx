import { useState } from "react";
import type { FormEvent } from "react";
import { ExternalLink, Globe2, Link2, Loader2, Search } from "lucide-react";
import { post } from "../../api";
import type { ResearchStatus, Source } from "../../types";

export default function ResearchPanel({ status, refresh, onCollected }: {
  status?: ResearchStatus | null;
  refresh: () => Promise<void>;
  onCollected: (source: Source) => void;
}) {
  const [mode, setMode] = useState<"search" | "url">("search");
  const [query, setQuery] = useState("");
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [skipped, setSkipped] = useState<{ url: string; message: string }[]>([]);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setMessage(""); setSkipped([]);
    try {
      let collected: Source | undefined;
      if (mode === "search") {
        const result = await post<{ sources: Source[]; skipped: { url: string; message: string }[] }>("/research/search", { query });
        setMessage(result.sources.length ? `Đã lưu ${result.sources.length} trang vào kho nguồn web.` : "Chưa tải được trang phù hợp trong danh sách domain cho phép. Thử từ khóa khác hoặc nhập URL.");
        setSkipped(result.skipped);
        collected = result.sources[0];
      } else {
        const result = await post<{ source: Source; cached: boolean }>("/research/fetch", { url });
        setMessage(`${result.cached ? "Đã có bản lưu" : "Đã tải và lưu"}: ${result.source.title}`);
        collected = result.source;
      }
      await refresh();
      if (collected) onCollected(collected);
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }
  return <section className="research-panel" aria-label="Thu thập nguồn web">
    <div className="research-heading">
      <span><Globe2 size={18} /> Nghiên cứu trên web</span>
      <span className="muted">{status?.configured ? "Tavily đã cấu hình" : "Chưa có khóa Tavily · Có thể nhập URL"}</span>
    </div>
    <div className="filter-tabs" role="group" aria-label="Cách thu thập nguồn">
      <button className={mode === "search" ? "active" : ""} aria-pressed={mode === "search"} onClick={() => setMode("search")}><Search size={14} /> Tìm trên web</button>
      <button className={mode === "url" ? "active" : ""} aria-pressed={mode === "url"} onClick={() => setMode("url")}><Link2 size={14} /> Nhập đường dẫn</button>
    </div>
    <form className="research-form" onSubmit={submit}>
      <label>
        <span className="sr-only">{mode === "search" ? "Từ khóa tìm trên web" : "URL trang nguồn"}</span>
        {mode === "search" ? <input value={query} onChange={e => setQuery(e.target.value)} minLength={3} maxLength={300} required disabled={busy} placeholder="Ví dụ: cách pha cà phê phin, tỷ lệ nước và cà phê" />
          : <input type="url" value={url} onChange={e => setUrl(e.target.value)} required maxLength={2000} disabled={busy} placeholder="https://vi.wikipedia.org/wiki/Cà_phê" />}
      </label>
      <button className="button button-primary" disabled={busy || !status?.canFetch || (mode === "search" && !status?.configured)}>
        {busy ? <Loader2 size={16} className="spin" /> : mode === "search" ? <Search size={16} /> : <Link2 size={16} />}
        {busy ? "Đang đọc nguồn…" : mode === "search" ? "Tìm và lưu nguồn" : "Đọc và lưu trang"}
      </button>
    </form>
    <p className="research-note">Chỉ đọc trang công khai trong danh sách domain cho phép. Không dùng đoạn mô tả tìm kiếm làm bằng chứng thay cho nội dung trang.</p>
    <details className="research-settings">
      <summary>Domain cho phép và thiết lập Tavily</summary>
      <p>{status?.allowedDomains.join(" · ") || "Đang tải cấu hình nghiên cứu."}</p>
      <p>Thêm <code>TAVILY_API_KEY</code> vào <code>.env</code> rồi khởi động lại backend. Điều chỉnh <code>RESEARCH_ALLOWED_DOMAINS</code> khi cần thêm website; dùng đúng hostname, ví dụ <code>www.ncausa.org</code>.</p>
      <a className="text-link" href="https://app.tavily.com/" target="_blank" rel="noreferrer">Lấy khóa Tavily <ExternalLink size={13} /></a>
    </details>
    {error && <p role="alert" className="error-inline">{error}</p>}
    {message && <p role="status" className="research-result">{message}</p>}
    {skipped.length > 0 && <details className="research-settings"><summary>{skipped.length} trang chưa tải được</summary>{skipped.map(item => <p key={item.url}><strong>{item.url}</strong><br />{item.message}</p>)}</details>}
  </section>;
}
