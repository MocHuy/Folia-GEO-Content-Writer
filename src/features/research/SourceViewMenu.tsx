import { useEffect, useId, useRef, type ReactNode } from 'react';
import { ArrowDownWideNarrow, ChevronDown } from 'lucide-react';

export const sourceSorts = { recent: 'Mới nhất', name: 'Tên A-Z', citations: 'Trích dẫn nhiều nhất', tier: 'Độ tin cậy cao nhất' };

export default function SourceViewMenu({ sort, onSort, count, onReset, children, sorting = true }: {
  sort: string; onSort: (value: string) => void; count: number; onReset: () => void; children: ReactNode; sorting?: boolean;
}) {
  const root = useRef<HTMLDetailsElement>(null);
  const sortGroup = useId();
  useEffect(() => {
    const close = (e: PointerEvent) => { if (root.current?.open && !root.current.contains(e.target as Node)) root.current.open = false; };
    document.addEventListener('pointerdown', close);
    return () => document.removeEventListener('pointerdown', close);
  }, []);
  return <details className="source-view-menu" ref={root} onKeyDown={e => {
    if (e.key === 'Escape' && root.current && !(e.target instanceof HTMLSelectElement)) {
      e.stopPropagation(); root.current.open = false; root.current.querySelector('summary')?.focus();
    }
  }}>
    <summary data-plain><ArrowDownWideNarrow size={15} /><span>{sorting ? 'Sắp xếp và lọc' : 'Bộ lọc thống kê'}</span>{count > 0 && <span className="source-filter-count">{count}</span>}<ChevronDown size={13} /></summary>
    <div className="source-view-popover" role="group" aria-label="Tùy chọn hiển thị">
      {sorting && <fieldset className="source-sort-options"><legend>Sắp xếp</legend>{Object.entries(sourceSorts).map(([value, name]) => <label key={value}>
        <input type="radio" name={sortGroup} checked={sort === value} onChange={() => onSort(value)} />{name}
      </label>)}</fieldset>}
      <div className="source-filter-heading"><strong>Lọc theo</strong>{count > 0 && <button type="button" onClick={onReset}>Xóa bộ lọc</button>}</div>
      <div className="source-filter-fields">{children}</div>
      <button type="button" className="source-menu-done" onClick={() => { if (root.current) root.current.open = false; }}>Xong</button>
    </div>
  </details>;
}
