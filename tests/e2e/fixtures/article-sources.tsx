import { createRoot } from 'react-dom/client';
import { PencilLine, RotateCcw, ShieldCheck } from 'lucide-react';
import SourceManager from '../../../src/features/research/SourceManager';
import '@fontsource/be-vietnam-pro/400.css';
import '@fontsource/be-vietnam-pro/600.css';
import '../../../src/tokens.css';
import '../../../src/styles.css';
import '../../../src/styles-editorial.css';
import '../../../src/styles-controls.css';
import '../../../src/features/articles/editorial-desk.css';

const params = new URLSearchParams(location.search);
const width = params.get('width');
const sources = <SourceManager articleId="article" readOnly={params.has('readOnly')} canEditPolicy refresh={async () => {}} />;

createRoot(document.getElementById('root')!).render(width ? (
  <div className="article-side-column" style={{ width: `min(${Number(width)}px, 100%)`, margin: '24px auto' }}>
    <div className="article-quick-actions" role="toolbar" aria-label="Thao tác bản thảo">
      <div className="article-quick-group">
        <button className="article-qa-btn"><PencilLine size={14} aria-hidden="true" /><span>Chỉnh sửa</span></button>
        <button className="article-qa-btn"><ShieldCheck size={14} aria-hidden="true" /><span>{params.has('resume') ? 'Tiếp tục kiểm chứng' : 'Kiểm tra lại'}</span></button>
        <button className="article-qa-btn"><RotateCcw size={13} aria-hidden="true" /><span>Viết lại</span></button>
      </div>
    </div>
    <div className="article-side-panel">
      <div className="article-side-tabs" role="tablist" aria-label="Công cụ bản thảo">
        <button type="button" role="tab" aria-selected="false">Trao đổi</button>
        <button type="button" role="tab" aria-selected="false">Kiểm tra 4</button>
        <button type="button" id="article-sources-tab" role="tab" aria-selected="true" aria-controls="article-sources-panel">Nguồn 3</button>
      </div>
      <div id="article-sources-panel" role="tabpanel" aria-labelledby="article-sources-tab">
        <div className="panel-section-heading"><h2 className="sr-only">Nguồn đã dùng</h2><p>Bài viết dùng 3 nguồn.</p></div>
        <details className="article-saved-sources"><summary>Nguồn đã trích trong bài</summary></details>
        {sources}
      </div>
    </div>
  </div>
) : (
  <div style={{ width: 'min(430px, 100%)', margin: '24px auto', background: 'var(--surface)', border: '1px solid var(--line)' }}>
    {sources}
  </div>
));
