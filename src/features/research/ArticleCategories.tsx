import { useEffect, useState } from 'react';
import { api, post, currentNewsroomId } from '../../api';
import type { Article } from '../../types';

export function CategoryChoices({ topics, value, onChange, disabled = false }: {
  topics: string[]; value: string[]; onChange: (value: string[]) => void; disabled?: boolean;
}) {
  return <fieldset className="source-category-choices" disabled={disabled}><legend>Chủ đề (chọn nhiều)</legend>
    {topics.map(t => <label key={t}><input type="checkbox" checked={value.includes(t)}
      onChange={e => onChange(e.target.checked ? [...value, t] : value.filter(x => x !== t))} />{t.replaceAll('_', ' ')}</label>)}
  </fieldset>;
}

export default function ArticleCategories({ articleId, categories = [], assignment, readOnly, refresh }: {
  articleId: string; categories?: string[]; assignment?: Article['categoryAssignment']; readOnly: boolean; refresh: () => Promise<void>;
}) {
  const [topics, setTopics] = useState<string[]>([]);
  const [draft, setDraft] = useState(categories);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const room = currentNewsroomId();
  const serialized = JSON.stringify(categories);
  useEffect(() => { setDraft(JSON.parse(serialized)); setMessage(''); }, [articleId, serialized, room]);
  async function run(action: () => Promise<void>) {
    setBusy(true); setMessage('');
    try { await action(); } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }
  return <details className="article-context-details" onToggle={e => {
    if (e.currentTarget.open && !topics.length) void api<{ topics: string[] }>('/research/manage/list').then(r => setTopics(r.topics)).catch(e => setMessage(String(e)));
  }}>
    <summary>Chủ đề bài: {categories.length ? categories.map(c => c.replaceAll('_', ' ')).join(', ') : 'Chưa chọn'}</summary>
    <p>Chọn theo nội dung của bài. Một bài có thể có nhiều chủ đề.</p>
    {assignment?.mode === 'auto' && <p role="status">{assignment.status === 'applied'
      ? 'LLM đã tự phân loại theo tiêu đề và câu hỏi. Bạn có thể chỉnh và lưu lại.'
      : 'Chưa tự phân loại được. Bạn có thể chọn nhãn hoặc nhờ LLM chọn lại.'}</p>}
    <CategoryChoices topics={topics} value={draft} onChange={setDraft} disabled={readOnly || busy} />
    {!readOnly && <div className="source-manager-actions">
      <button className="button button-secondary" disabled={busy} onClick={() => void run(async () => {
        const r = await post<{ categories: string[] }>('/research/manage/suggest-categories', { articleId });
        setDraft(r.categories); setMessage('LLM đã đề xuất nhãn. Bạn có thể sửa rồi bấm Lưu chủ đề.');
      })}>Nhờ LLM chọn</button>
      <button className="button button-primary" disabled={busy || !topics.length} onClick={() => void run(async () => {
        await post('/research/manage/categories', { articleId, categories: draft, expectedCategories: categories });
        await refresh(); setMessage('Đã lưu chủ đề bài.');
      })}>Lưu chủ đề</button>
    </div>}
    {message && <p role="status">{message}</p>}
  </details>;
}
