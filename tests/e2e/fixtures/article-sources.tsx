import { createRoot } from 'react-dom/client';
import SourceManager from '../../../src/features/research/SourceManager';
import '@fontsource/be-vietnam-pro/400.css';
import '@fontsource/be-vietnam-pro/600.css';
import '../../../src/tokens.css';
import '../../../src/styles.css';
import '../../../src/styles-editorial.css';
import '../../../src/styles-controls.css';

createRoot(document.getElementById('root')!).render(
  <div style={{ width: 'min(430px, 100%)', margin: '24px auto', background: 'var(--surface)', border: '1px solid var(--line)' }}>
    <SourceManager articleId="article" canEditPolicy refresh={async () => {}} />
  </div>,
);
