import { useCallback, useEffect, useId, useRef, useState } from "react";
import { ChevronDown, ExternalLink, Globe2 } from "lucide-react";
import { post } from "../../api";
import type { BriefAnalysisResult } from "./types";
import { fieldLabels } from "./types";

type Suggestion = {
  field: "description" | "tagline" | "products";
  text: string;
  current: string | string[] | null;
  url?: string;
};
type Preview = { url: string; suggestions: Suggestion[]; sources?: string[]; discovery_note?: string | null };
type Saved = Pick<BriefAnalysisResult, "profile" | "saved">;

export default function BrandWebsite({ result, autoUrl, disabled, onBusy, onSaved }: {
  result: BriefAnalysisResult;
  autoUrl: string;
  disabled: boolean;
  onBusy: (busy: boolean) => void;
  onSaved: (value: Saved) => void;
}) {
  const id = useId();
  const profile = result.profile;
  const [url, setUrl] = useState(autoUrl);
  const [preview, setPreview] = useState<Preview>();
  const [selected, setSelected] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const autoStarted = useRef(false);
  const path = `/brand-profiles/${encodeURIComponent(profile.id)}/versions/${profile.version}/website`;

  const request = useCallback(async (save: boolean, discover = false) => {
    if (busy || disabled) return;
    setBusy(true);
    onBusy(true);
    setError("");
    try {
      if (save && preview) {
        const selectedSources: Record<string, Pick<Suggestion, "field" | "text">[]> = {};
        for (const index of selected) {
          const { url: source, field, text } = preview.suggestions[index];
          (selectedSources[source ?? preview.url] ??= []).push({ field, text });
        }
        const value = await post<Saved>(path, { selected_sources: selectedSources });
        onSaved(value);
      } else {
        setPreview(undefined);
        setSelected([]);
        setPreview(await post<Preview>(path, { url: url.trim(), ...(discover ? { discover: true } : {}) }));
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Chưa đọc hoặc lưu được thông tin từ website.");
    } finally {
      setBusy(false);
      onBusy(false);
    }
  }, [busy, disabled, onBusy, onSaved, path, preview, selected, url]);

  useEffect(() => {
    if (!autoUrl || autoStarted.current || disabled || busy) return;
    autoStarted.current = true;
    void request(false, true);
  }, [autoUrl, busy, disabled, request]);

  return <details className="brief-website" open={autoUrl ? true : undefined}>
    <summary><Globe2 size={16} aria-hidden="true" />Đọc từ website<ChevronDown size={16} aria-hidden="true" /></summary>
    <p>Bạn có thể nhập một trang HTTPS cụ thể trong tên miền đã lưu để tìm thêm thông tin.</p>
    <label htmlFor={id}>URL trang web</label>
    <div className="brief-website-url">
      <input id={id} type="url" placeholder={`https://${profile.attributes.website_domains[0]}/`}
        value={url} disabled={busy || disabled} onChange={event => {
          setUrl(event.target.value);
          setPreview(undefined);
          setSelected([]);
          setError("");
        }} />
      <button type="button" className="button button-secondary" disabled={busy || disabled || !url.trim()}
        onClick={() => void request(false)}>Đọc trang và đề xuất</button>
    </div>
    {busy && <p className="brief-website-progress" role="status">Đang xử lý website…</p>}
    {error && <p className="error-inline" role="alert">{error}</p>}
    {preview && <div>
      <p>{preview.sources ? `Đã đọc ${preview.sources.length} trang. ` : ""}
        Nguồn bắt đầu <a href={preview.url} target="_blank" rel="noreferrer">{preview.url}</a></p>
      {preview.discovery_note && <p>{preview.discovery_note}</p>}
      {preview.suggestions.length ? <>
        <fieldset className="brief-website-options" disabled={busy || disabled}>
          <legend>Chọn tối đa 8 đoạn muốn lưu</legend>
          {preview.suggestions.map(({ field, text, current, url: source }, index) => <div className="brief-website-option" key={index}>
            <label>
              <input type="checkbox" checked={selected.includes(index)} disabled={selected.length >= 8 && !selected.includes(index)} onChange={event => {
                const checked = event.target.checked;
                setSelected(previous => checked ? [...previous.filter(item =>
                  field === "products" || preview.suggestions[item].field !== field), index]
                  : previous.filter(item => item !== index));
              }} />
              <span><strong>{fieldLabels[field]}</strong>{text}
                {typeof current === "string" && <small>Giá trị hiện tại · {current}</small>}
              </span>
            </label>
            {source && <small><a href={source} target="_blank" rel="noreferrer"><ExternalLink size={12} aria-hidden="true" /> {source}</a></small>}
          </div>)}
        </fieldset>
        <div className="brief-website-save">
          <small>{selected.length} đoạn đã chọn</small>
          <button type="button" className="button button-primary" disabled={busy || disabled || !selected.length}
            onClick={() => void request(true)}>Lưu thông tin đã chọn</button>
        </div>
      </> : <p>Trang này chưa có thông tin mới phù hợp để bổ sung.</p>}
    </div>}
  </details>;
}
