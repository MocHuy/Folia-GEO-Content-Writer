import {
  mkdirSync, readFileSync, writeFileSync, renameSync, existsSync,
} from 'node:fs';
import { dirname, resolve } from 'node:path';
import { createSeed, defaultBrand, fixtureSources } from './seed.mjs';
import { invalidateVerification, stampDemoVerification, approveCurrentVersion } from './agent/content.ts';
import { inspectText, sourceData } from './agent/security.ts';
import { prepareCorpus, snapshotSource } from './agent/retrieval.ts';

const canonicalIds = new Set([
  'brand-profile', 'product-catalog', 'phin-guide', 'grind-guide',
  'storage-guide', 'comparison-guide', 'brand-voice', 'coffee-notes-08',
  'tea-guide', 'brewing-guide', 'tea-notes-08', 'injection-trap',
]);

function cleanEvidence(source) {
  const safe = sourceData(source);
  if (!Array.isArray(source.chunks)) return snapshotSource(safe);
  return {
    ...safe,
    originalUrl: safe.originalUrl ?? null,
    snapshotId: typeof source.snapshotId === 'string' ? source.snapshotId : snapshotSource(safe).snapshotId,
    origin: safe.origin || 'self-authored-fixture',
    chunks: source.chunks.map((chunk) => ({
      id: chunk.id, sourceId: chunk.sourceId, snapshotId: chunk.snapshotId,
      originalUrl: chunk.originalUrl ?? null, quote: chunk.quote,
      start: chunk.start, end: chunk.end,
      metadata: {
        title: chunk.metadata?.title || safe.title,
        domain: chunk.metadata?.domain || safe.domain || 'local',
        fetchedAt: chunk.metadata?.fetchedAt || safe.fetchedAt || safe.updatedAt || null,
        publishedAt: chunk.metadata?.publishedAt || safe.publishedAt || null,
        origin: chunk.metadata?.origin || safe.origin || 'self-authored-fixture',
        license: chunk.metadata?.license || safe.license || null,
      },
      security: inspectText(String(chunk.quote || '')),
    })),
    security: inspectText(safe.content),
  };
}

function appendMigration(article, message) {
  article.trace ||= [];
  article.trace.push({
    id: `migration-${Date.now()}-${article.id}`,
    at: new Date().toISOString(), node: 'migration', kind: 'warning', message,
  });
}

function migrate(state) {
  const seed = createSeed();
  if (state.schemaVersion === 1) {
    const oldBrand = String(state.brand?.name || '').toLocaleLowerCase('vi');
    const switchingExampleBrand = oldBrand.includes('đồi mây') || oldBrand.includes('doi may');
    if (switchingExampleBrand) state.brand = structuredClone(defaultBrand);

    // Replace only the bundled sample corpus; preserve user-added sources by projecting
    // an explicit allowlist, then derive security signals from their text.
    const customSources = (state.sources || []).filter((source) => !canonicalIds.has(source.id)).map(sourceData);
    state.sources = [...structuredClone(fixtureSources), ...customSources];

    const seedById = new Map(seed.articles.map((article) => [article.id, article]));
    state.articles = (state.articles || []).map((article) => {
      if (/^a[1-6]$/.test(article.id) && article.engine !== 'ai' && switchingExampleBrand) {
        const replacement = structuredClone(seedById.get(article.id));
        if (article.status === 'published') replacement.status = 'review';
        if (article.status === 'draft' || article.status === 'rejected') replacement.status = article.status;
        replacement.createdAt = article.createdAt || replacement.createdAt;
        replacement.author = article.author || replacement.author;
        replacement.trace = [...(article.trace || []), {
          id: `migration-brand-${article.id}`, at: new Date().toISOString(),
          node: 'migration', kind: 'warning',
          message: 'Mẫu cà phê đã được thay bằng brand kit Hiên Trà. Nội dung và kiểm chứng cũ không được tái sử dụng.',
        }];
        return replacement;
      }
      invalidateVerification(article);
      article.evidenceSources = (article.evidenceSources || []).map(cleanEvidence);
      article.claims = (article.claims || []).map((claim) => ({
        ...claim, verdict: 'unverifiable', checked: false,
        sourceId: null, quote: '', evidenceIds: [], evidence: [],
      }));
      if (article.status === 'published') article.status = 'review';
      article.contentVersion = Number(article.contentVersion || 0);
      appendMigration(article, 'Báo cáo cũ chưa gắn với hash/chính sách hiện tại; duyệt cũ đã mất hiệu lực. Hãy kiểm chứng lại trước khi duyệt.');
      return article;
    });
    state.schemaVersion = 2;
  }

  if (state.schemaVersion !== 2 || !Array.isArray(state.articles)) {
    throw new Error('Workspace không hợp lệ. Giữ lại file dữ liệu để kiểm tra.');
  }

  state.sources = prepareCorpus((state.sources || []).map(sourceData), state.brand);
  for (const article of state.articles) {
    article.evidenceSources = (article.evidenceSources || []).map(cleanEvidence);
    article.claims ||= [];
    article.trace ||= [];
  }
  return state;
}

export function openStore(filename) {
  const path = resolve(filename);
  mkdirSync(dirname(path), { recursive: true });
  const state = migrate(existsSync(path)
    ? JSON.parse(readFileSync(path, 'utf8'))
    : createSeed());
  const save = () => {
    writeFileSync(`${path}.tmp`, JSON.stringify(state, null, 2), {
      encoding: 'utf8', mode: 0o600,
    });
    renameSync(`${path}.tmp`, path);
  };
  save();
  return { state, save };
}
