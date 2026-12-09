import { expect, test } from '@playwright/test';
import { build } from 'vite';
import react from '@vitejs/plugin-react';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

let bundle: string, css: string;
test.beforeAll(async () => {
  const out = '.local/test-artifacts/article-sources/bundle';
  await build({ configFile: false, envDir: false, logLevel: 'silent', plugins: [react()],
    define: { 'process.env.NODE_ENV': JSON.stringify('production') },
    build: { outDir: resolve(out), emptyOutDir: false,
      lib: { entry: resolve('tests/e2e/fixtures/article-sources.tsx'), name: 'ArticleSourcesFixture', formats: ['iife'] },
      rollupOptions: { output: { entryFileNames: 'fixture.js' } } } });
  bundle = readFileSync(`${out}/fixture.js`, 'utf8');
  css = readFileSync(`${out}/folio-geo-studio.css`, 'utf8');
});

test('article sources prioritize distinct used chunks over date and citation frequency', async ({ page }) => {
  const rows = [
    { id: 'unused', title: 'Nguồn chưa dùng', usedChunkCount: 0, fetchedAt: '2026-12-05', citations: Array(10).fill({ location: 'title' }) },
    { id: 'one', title: 'Nguồn dùng một chunk', usedChunkCount: 1, fetchedAt: '2026-12-04', citations: [] },
    { id: 'three', title: 'Nguồn dùng ba chunk', usedChunkCount: 3, fetchedAt: '2026-12-01', citations: [] },
  ].map(row => ({ ...row, articleId: 'article', categories: [], researchExcerpts: [], contentStatus: 'ready' }));
  await page.route('http://folio.test/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/research/manage/list') return route.fulfill({ json: { urls: rows, domains: [], topics: [], articles: [] } });
    return route.fulfill({ contentType: 'text/html', body: '<div id="root"></div>' });
  });
  await page.goto('http://folio.test/');
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  await expect(page.locator('.article-source-item h3')).toHaveText(['Nguồn dùng ba chunk', 'Nguồn dùng một chunk', 'Nguồn chưa dùng']);
  await expect(page.locator('.article-source-item').first()).toContainText('3 chunk được dùng');
});

test('compact article evidence and direct URL assessment without search or manual evidence fields', async ({ page }) => {
  const calls: { path: string; body: any }[] = [];
  const title = 'Chống ô nhiễm nhựa, lan tỏa lối sống xanh đến từng hộ gia đình';
  const quote = 'Mỗi hộ gia đình có thể phân loại rác và hạn chế sử dụng nhựa dùng một lần.';
  await page.route('http://folio.test/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (!path.startsWith('/api/')) return route.fulfill({ contentType: 'text/html', body: '<div id="root"></div>' });
    const body = route.request().postDataJSON();
    calls.push({ path, body });
    if (path === '/api/research/manage/list') return route.fulfill({ json: { domains: [], topics: [], articles: [{ id: 'article', title: 'Bài viết mẫu' }], urls: [{
      id: 'm1', articleId: 'article', title, domain: 'baochinhphu.vn', originalUrl: 'https://baochinhphu.vn/song-xanh',
      categories: [], citations: [], contentStatus: 'ready', researchExcerpts: [{ quote, questions: ['Gia đình có thể giảm rác nhựa như thế nào?'] }],
    }] } });
    if (path === '/api/workspace') return route.fulfill({ json: { articles: [], sources: [] } });
    if (path === '/api/research/discovery/assess') return route.fulfill({ json: { assessment: {
      id: 'a1', domain: 'example.org', organization: 'Nhà xuất bản mẫu', outcome: 'review_required', trustTier: 'B', categories: [],
      checks: { usage: { outcome: 'allowed', scope: 'domain', evidenceId: 'terms1', quote: 'Research allowed.' } },
    } } });
    if (path === '/api/research/manage/impact') return route.fulfill({ json: { token: 'impact1' } });
    if (path === '/api/research/discovery/decide') return route.fulfill({ json: { decision: { domain: 'example.org', policyStatus: 'allowlist', decisionReason: 'Đã xác minh căn cứ sử dụng.' } } });
    return route.fulfill({ status: 500, json: { error: `Unexpected request: ${path}` } });
  });
  await page.goto('http://folio.test/');
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  await expect(page.getByRole('heading', { name: title })).toBeVisible();
  await expect(page.locator('blockquote')).toHaveText(quote);
  await expect(page.locator('.article-source-item > a')).toHaveAttribute('href', 'https://baochinhphu.vn/song-xanh');
  await expect(page.getByRole('table')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Thêm tài liệu', exact: true })).toHaveCount(1);
  await expect(page.getByRole('textbox')).toHaveCount(0);
  const list = page.locator('.article-source-list');
  expect(await list.evaluate(element => element.scrollWidth <= element.clientWidth)).toBeTruthy();
  await page.screenshot({ path: '.local/article-sources-compact.png' });
  await page.getByRole('button', { name: 'Thêm tài liệu', exact: true }).click();
  await expect(page.getByRole('combobox')).toHaveCount(0);
  await page.getByLabel('URL tài liệu', { exact: true }).fill('example.org/bai-viet');
  await page.getByRole('button', { name: 'Kiểm tra và xét duyệt tên miền', exact: true }).click();
  await page.getByRole('button', { name: 'Đánh giá tài liệu', exact: true }).click();
  await expect(page.getByText('Đã đưa vào Nguồn tin cậy', { exact: true })).toBeVisible();
  expect(calls.find(call => call.path.endsWith('/assess'))?.body.url).toBe('https://example.org/bai-viet');
  expect(calls.find(call => call.path.endsWith('/decide'))?.body.usageEvidence).toEqual({ evidenceId: 'terms1', quote: 'Research allowed.' });
  expect(calls.some(call => call.path.endsWith('/search'))).toBeFalsy();
  await expect(page.getByRole('textbox')).toHaveCount(1);
  await page.screenshot({ path: '.local/article-source-assessment.png', fullPage: true });
});
