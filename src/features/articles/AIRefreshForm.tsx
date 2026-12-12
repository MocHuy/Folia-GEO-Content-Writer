import { useEffect, useState } from 'react';
import { api } from '../../api';
import type { Article } from '../../types';

type SavedSource = { sourceId: string; snapshotId: string; title: string; originalUrl?: string | null };

export default function AIRefreshForm({ article, configured, pending, onGenerate }: {
  article: Article;
  configured: boolean;
  pending: boolean;
  onGenerate: (options: Record<string, unknown>) => void;
}) {
  const [scope, setScope] = useState('all');
  const [instruction, setInstruction] = useState('');
  const [locations, setLocations] = useState<string[]>([]);
  const [sources, setSources] = useState<SavedSource[]>([]);
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [sourceUrls, setSourceUrls] = useState('');
  const [sourceError, setSourceError] = useState('');
  const urls = sourceUrls.split('\n').map(url => url.trim()).filter(Boolean);
  const savedSources = sources.filter(source => selectedSources.includes(source.sourceId))
    .map(({ sourceId, snapshotId }) => ({ sourceId, snapshotId }));
  const tooManySources = urls.length > 5 || savedSources.length + urls.length > 8;
  useEffect(() => {
    let active = true;
    setSources([]); setSelectedSources([]); setSourceUrls(''); setSourceError('');
    void api<{ sources: SavedSource[] }>(`/articles/${article.id}/refresh-sources`)
      .then(result => { if (active) setSources(result.sources); })
      .catch(error => { if (active) setSourceError((error as Error).message); });
    return () => { active = false; };
  }, [article.id]);
  const choices = [{ path: 'title', label: 'Tiêu đề' }, { path: 'excerpt', label: 'Mở bài' }];
  article.content.forEach((section, i) => {
    choices.push({ path: `content.${i}.heading`, label: `Đề mục: ${section.heading}` });
    for (const field of ['paragraphs', 'list'] as const) {
      section[field]?.forEach((text, j) => choices.push({
        path: `content.${i}.${field}.${j}`, label: `${section.heading} , ${text.slice(0, 100)}`,
      }));
    }
    section.table?.forEach((row, j) => row.forEach((text, k) => choices.push({
      path: `content.${i}.table.${j}.${k}`, label: `${section.heading} , ô bảng: ${text.slice(0, 80)}`,
    })));
  });
  return (
    <details className="article-refresh-panel" open>
      <summary>Làm mới bằng AI</summary>
      <form className="form-stack" onSubmit={event => {
        event.preventDefault();
        if (tooManySources) return;
        onGenerate({ mode: 'ai', scope, instruction, locations: scope === 'selected' ? locations : [],
          savedSources, sourceUrls: urls });
      }}>
        <label>Phạm vi làm mới
          <select value={scope} onChange={event => setScope(event.target.value)} disabled={pending}>
            <option value="all">Toàn bài</option>
            <option value="selected">Phần được chọn</option>
          </select>
        </label>
        {scope === 'selected' && <fieldset disabled={pending}>
          <legend>Chọn nội dung cần làm mới</legend>
          {choices.map(({ path, label }) => <label key={path}>
            <input type="checkbox" checked={locations.includes(path)} onChange={event => {
              setLocations(current => event.target.checked ? [...current, path] : current.filter(p => p !== path));
            }} /> {label}
          </label>)}
        </fieldset>}
        <label>Yêu cầu cập nhật
          <textarea required minLength={3} maxLength={2000} value={instruction} disabled={pending}
            placeholder="Ví dụ: Cập nhật số liệu theo nguồn mới và diễn đạt lại phần hướng dẫn bảo quản."
            onChange={event => setInstruction(event.target.value)} />
        </label>
        <details>
          <summary>Nguồn cho bản làm mới ({savedSources.length + urls.length} nguồn bổ sung)</summary>
          <p>Nguồn đã trích dẫn vẫn được dùng làm căn cứ. Nguồn bổ sung chỉ gắn vào bài khi đề xuất được duyệt.</p>
          {sourceError && <p role="alert">Không tải được danh sách nguồn: {sourceError}</p>}
          {!!sources.length && <fieldset disabled={pending}>
            <legend>Chọn tài liệu đã lưu trong tòa soạn</legend>
            {sources.map(source => <label key={source.sourceId}>
              <input type="checkbox" checked={selectedSources.includes(source.sourceId)} onChange={event =>
                setSelectedSources(current => event.target.checked ? [...current, source.sourceId] : current.filter(id => id !== source.sourceId))
              } />{source.title}
            </label>)}
          </fieldset>}
          <label>URL nguồn mới, mỗi dòng một URL
            <textarea rows={3} value={sourceUrls} disabled={pending} maxLength={10000}
              placeholder="https://example.org/tai-lieu-moi" onChange={event => setSourceUrls(event.target.value)} />
          </label>
          <p>Chọn tối đa 8 nguồn bổ sung, gồm tối đa 5 URL mới. URL phải đáp ứng quy định nguồn của tòa soạn.</p>
          {tooManySources && <p role="alert">Đã vượt giới hạn nguồn cho một lần làm mới.</p>}
        </details>
        <p>AI tạo bản sửa và gửi đề xuất chờ duyệt. Người có quyền duyệt xem diff rồi chấp nhận hoặc từ chối; bài đã đăng được giữ trong lúc chờ.</p>
        {!configured && <p role="status">Cần cấu hình AI để sử dụng chức năng này.</p>}
        {scope === 'selected' && !locations.length && <p role="status">Chọn ít nhất một phần để tạo bản làm mới.</p>}
        <button className="button button-primary" disabled={!configured || pending || tooManySources || (scope === 'selected' && !locations.length)}>
          {pending ? 'Đang tạo bản làm mới…' : 'Tạo bản làm mới bằng AI'}
        </button>
      </form>
    </details>
  );
}
