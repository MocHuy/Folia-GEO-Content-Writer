import { useState } from 'react';
import type { Article } from '../../types';

export default function AIRefreshForm({ article, configured, pending, onGenerate }: {
  article: Article;
  configured: boolean;
  pending: boolean;
  onGenerate: (options: Record<string, unknown>) => void;
}) {
  const [scope, setScope] = useState('all');
  const [instruction, setInstruction] = useState('');
  const [locations, setLocations] = useState<string[]>([]);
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
        onGenerate({ mode: 'ai', scope, instruction, locations: scope === 'selected' ? locations : [] });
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
        <p>AI tạo bản sửa và gửi đề xuất chờ duyệt. Người có quyền duyệt xem diff rồi chấp nhận hoặc từ chối; bài đã đăng được giữ trong lúc chờ.</p>
        {!configured && <p role="status">Cần cấu hình AI để sử dụng chức năng này.</p>}
        {scope === 'selected' && !locations.length && <p role="status">Chọn ít nhất một phần để tạo bản làm mới.</p>}
        <button className="button button-primary" disabled={!configured || pending || (scope === 'selected' && !locations.length)}>
          {pending ? 'Đang tạo bản làm mới…' : 'Tạo bản làm mới bằng AI'}
        </button>
      </form>
    </details>
  );
}
