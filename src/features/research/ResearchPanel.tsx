import { useState } from "react";
import type { FormEvent } from "react";
import { ExternalLink, Globe2, Link2, Loader2, Search } from "lucide-react";
import { post } from "../../api";
import type { ResearchStatus, Source } from "../../types";
import { sourceUrl } from "./source-url";

function displayPath(url: string) {
  const path = new URL(url).pathname.replace(/\/$/, "") || url;
  try { return decodeURI(path); } catch { return path; }
}

export default function ResearchPanel({
  articleId,
  status,
  refresh,
  onCollected,
}: {
  articleId: string;
  status?: ResearchStatus | null;
  refresh: () => Promise<void>;
  onCollected: (source: Source) => void;
}) {
  const [mode, setMode] = useState<"search" | "url">("url");
  const [input, setInput] = useState("");
  const [candidates, setCandidates] = useState<{ url: string }[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [internalSources, setInternalSources] = useState<Source[]>([]);
  const [plannedQuery, setPlannedQuery] = useState("");

  async function save(urls: string[]) {
    const failures: string[] = [];
    let saved = 0;
    let first: Source | undefined;
    for (const url of urls) {
      try {
        const result = await post<{ source: Source }>("/research/fetch", {
          url,
          articleId,
        });
        first ??= result.source;
        saved++;
        setSelected((items) => items.filter((item) => item !== url));
      } catch (err) {
        failures.push(`${url}: ${(err as Error).message}`);
      }
    }
    setMessage(
      `Đã lưu ${saved}/${urls.length} nguồn vào tri thức của bài viết.`,
    );
    setError(failures.join("\n"));
    if (saved) {
      await refresh();
      if (first) onCollected(first);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (mode === "url" || /^(?:https?:\/\/|(?:[a-z\d-]+\.)+[a-z]{2,}(?:[/:?#]|$))/i.test(input.trim())) {
        setCandidates([]); setSelected([]); setInternalSources([]); setPlannedQuery('');
        await save([sourceUrl(input)]);
      } else {
        setCandidates([]);
        setSelected([]);
        setInternalSources([]);
        setPlannedQuery("");
        const result = await post<{ candidates: { url: string }[]; internalSources?: Source[]; query: string; webUnavailable?: boolean }>(
          "/research/search",
          { query: input.trim(), preview: true, articleId },
        );
        setCandidates(result.candidates);
        setInternalSources(result.internalSources ?? []);
        if (result.query !== input.trim()) setPlannedQuery(result.query);
        setMessage(
          result.candidates.length
            ? "Chọn trang cần đọc và lưu riêng cho bài viết."
            : result.webUnavailable ? "Đã tìm trong nguồn của bài và tài liệu thương hiệu. Tìm trên web chưa được cấu hình." : "Không tìm thấy URL trong domain cho phép. Thử từ khóa khác hoặc nhập URL.",
        );
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="research-panel"
      aria-label="Thêm nguồn vào bài viết"
    >
      <div className="research-heading">
        <span>
          <Globe2 size={18} /> Thêm nguồn vào bài viết
        </span>
      </div>
      <div
        className="filter-tabs"
        role="group"
        aria-label="Cách thu thập nguồn"
      >
        {(
          [
            ["search", "Tìm trên web"],
            ["url", "Nhập đường dẫn"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            disabled={busy}
            aria-pressed={mode === value}
            className={mode === value ? "active" : ""}
            onClick={() => {
              setMode(value);
              setInput("");
              setError("");
              setMessage("");
              setCandidates([]);
              setSelected([]);
              setInternalSources([]);
              setPlannedQuery("");
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <form className="research-form" onSubmit={submit}>
        <label style={{ flex: 1 }}>
          <span className="sr-only">
            {mode === "search" ? "Từ khóa tìm trên web" : "URL trang nguồn"}
          </span>
          <input
            type="text"
            inputMode={mode === "url" ? "url" : "text"}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            required
            minLength={mode === "url" ? 8 : 3}
            maxLength={mode === "url" ? 2000 : 300}
            disabled={busy}
            placeholder={
              mode === "url" ? "https://…" : "Nhập chủ đề cần tìm nguồn"
            }
          />
        </label>
        <button
          className="button button-primary"
          disabled={
            busy || !status?.canFetch
          }
        >
          {busy ? (
            <Loader2 size={16} className="spin" />
          ) : mode === "search" ? (
            <Search size={16} />
          ) : (
            <Link2 size={16} />
          )}
          {busy
            ? "Đang xử lý…"
            : mode === "search"
              ? "Tìm nguồn"
              : "Đọc và lưu trang"}
        </button>
      </form>
      {!status?.configured && (
        <p className="research-note">
          Tìm trên web chưa sẵn sàng. Bạn vẫn có thể tìm tài liệu trong kho,
          thu thập website hoặc nhập đường dẫn trong domain cho phép.
        </p>
      )}
      {plannedQuery && <p className="research-note">Truy vấn theo hồ sơ: {plannedQuery}</p>}
      {mode === "search" && internalSources.length > 0 && <div className="research-internal">
        <strong>Nguồn của bài và tài liệu thương hiệu · {internalSources.length}</strong>
        {internalSources.map(source => <button type="button" key={source.id} className="research-internal-row"
          onClick={() => onCollected(source)}>
          <span>{source.title}</span><small>{source.origin === "brand-profile" ? "Hồ sơ nội bộ" : source.domain}</small>
        </button>)}
      </div>}
      {mode === "search" && candidates.length > 0 && (
        <div className="research-results">
          <div className="research-results-heading"><strong>Kết quả trên web · {candidates.length}</strong><span>{selected.length} đã chọn</span></div>
          {candidates.map(({ url }) => (
            <div
              key={url}
              className="research-candidate"
            >
              <input
                type="checkbox"
                aria-label={`Chọn ${url}`}
                disabled={busy}
                checked={selected.includes(url)}
                onChange={(event) =>
                  setSelected((items) =>
                    event.target.checked
                      ? [...items, url]
                      : items.filter((item) => item !== url),
                  )
                }
              />
              <a
                href={url}
                target="_blank"
                rel="noreferrer"
                className="research-candidate-link"
              >
                <strong>{new URL(url).hostname} <ExternalLink size={12} /></strong>
                <span>{displayPath(url)}</span>
              </a>
            </div>
          ))}
          <button
            type="button"
            className="button button-primary"
            disabled={busy || !selected.length}
            onClick={async () => {
              setBusy(true);
              setError("");
              setMessage("");
              try {
                await save(selected);
              } catch (err) {
                setError((err as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy
              ? "Đang đọc và lưu…"
              : `Đọc và lưu ${selected.length} nguồn đã chọn`}
          </button>
        </div>
      )}
      <p className="research-note">
        Nguồn tham khảo được lưu riêng cho bài này. Chỉ đọc trang công khai trong tên miền cho phép; mô tả tìm kiếm không dùng làm bằng chứng.
      </p>
      {error && (
        <p
          role="alert"
          className="error-inline"
          style={{ whiteSpace: "pre-wrap" }}
        >
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="research-result">
          {message}
        </p>
      )}
    </section>
  );
}
