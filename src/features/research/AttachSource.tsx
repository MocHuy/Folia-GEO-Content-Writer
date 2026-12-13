import { useEffect, useState } from 'react';
import { api, post, currentNewsroomId } from '../../api';
import { sourceUrl } from './source-url';

export default function AttachSource({ articleId, refresh, initialUrl = '', initialSourceId = '', onNeedsApproval, expanded = false, onCancel }: {
  onCancel?: () => void; articleId?: string; refresh: () => Promise<void>; initialUrl?: string; initialSourceId?: string; onNeedsApproval?: (url: string) => void; expanded?: boolean;
}) {
  const [articles, setArticles] = useState<{ id: string; title: string }[]>([]);
  const [selected, setSelected] = useState<string[]>(articleId ? [articleId] : []);
  const [url, setUrl] = useState('');
  const [brand, setBrand] = useState(false);
  const [savedBrand, setSavedBrand] = useState(false);
  const sourceId = initialSourceId;
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const newsroom = currentNewsroomId();
  useEffect(() => {
    setArticles([]); setSelected(articleId ? [articleId] : []); setUrl(initialUrl); setMessage(''); setSavedBrand(false);
    void api<{ articles: { id: string; title: string }[]; sources: { id: string; title: string; origin: string }[] }>('/workspace').then(r => {
      setArticles(r.articles);
      setSavedBrand(r.sources.some(s => s.id === initialSourceId && s.origin === 'brand-profile'));
    }).catch(e => setMessage(String(e)));
  }, [articleId, newsroom, initialUrl, initialSourceId]);
  const content = <>
    <form className="research-form attach-source-form" onSubmit={async e => {
      e.preventDefault(); setBusy(true); setMessage('');
      try {
        const result = await post<{ results: { articleId: string; outcome: string; code?: string; message?: string }[] }>('/research/ingest', {
          url: url ? sourceUrl(url) : undefined, sourceId: sourceId || undefined, articleIds: selected,
          sourceKind: brand || savedBrand ? 'brand_material' : 'external_source',
        });
        setMessage(result.results.map(r => `${articles.find(a => a.id === r.articleId)?.title || 'Bài viết'}: ${r.message || ({ existing: 'đã có tài liệu', update_available: 'có bản mới chờ chọn', attached: 'đã gắn tài liệu' }[r.outcome] || 'không gắn được tài liệu')}`).join('; '));
        await refresh();
        if (url && result.results.some(r => r.code === 'blocked_url')) onNeedsApproval?.(url);
      } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
      finally { setBusy(false); }
    }}>
      <div className="attach-source-intro"><span className="attach-source-step">01</span><div><h3>Nguồn tham khảo</h3><p>Thêm đường dẫn và chọn bài viết sử dụng tài liệu này.</p></div></div>
      {!sourceId && <label>Đường dẫn tài liệu<input type="text" inputMode="url" placeholder="Dán URL, ví dụ https://…" required value={url} onChange={e => setUrl(e.target.value)} /></label>}
      {!sourceId && onNeedsApproval && <button type="button" className="button button-secondary" disabled={!url || busy} onClick={() => onNeedsApproval(url)}>Kiểm tra</button>}
      <label className="attach-brand-choice"><input type="checkbox" checked={brand} onChange={e => setBrand(e.target.checked)} /><span>Tài liệu thương hiệu<small>Dùng trang thuộc website của thương hiệu.</small></span></label>
      {brand && <p className="field-hint">Chỉ trang thuộc website trong hồ sơ thương hiệu được dùng chung.</p>}
      {!articleId && <fieldset className="attach-article-choices"><legend>Chọn bài trong tòa soạn <span>{selected.length} đã chọn</span></legend>{articles.map(a => <label key={a.id}>
        <input type="checkbox" checked={selected.includes(a.id)} onChange={e => setSelected(ids => e.target.checked ? [...ids, a.id] : ids.filter(id => id !== a.id))} /><span>{a.title}</span>
      </label>)}{!articles.length && <p>Tòa soạn chưa có bài viết. Hãy tạo bản nháp trước khi thêm tài liệu.</p>}</fieldset>}
      {!selected.length && <p className="field-hint">Chọn bài viết nhận tài liệu trước khi thêm URL. Nếu chưa có bài, hãy tạo bản nháp trước.</p>}
      {onCancel && <button type="button" className="button button-secondary" disabled={busy} onClick={onCancel}>Hủy</button>}
      <button className="button button-primary" disabled={busy || !selected.length || (!sourceId && !url.trim())}>{busy ? 'Đang tải tài liệu…' : articleId ? 'Thêm vào bài viết' : 'Thêm tài liệu'}</button>
    </form>{message && <p role="status">{message}</p>}
  </>;
  return expanded ? <div className="source-add-form">{content}</div> : <details className="research-settings" open={initialUrl || initialSourceId ? true : undefined}><summary>Thêm tài liệu vào {articleId ? 'bài này' : 'các bài đã chọn'}</summary>{content}</details>;
}
