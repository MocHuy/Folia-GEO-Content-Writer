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
  await expect(page.locator('.article-source-item > summary strong')).toHaveText(['Nguồn dùng ba chunk', 'Nguồn dùng một chunk', 'Nguồn chưa dùng']);
  // Only the first source opens by default; the rest stay collapsed until the reader asks.
  await expect(page.locator('.article-source-item[open]')).toHaveCount(1);
  await expect(page.locator('.article-source-item').first()).toHaveAttribute('open', '');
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
  await expect(page.locator('.article-source-item > summary strong', { hasText: title })).toBeVisible();
  await expect(page.locator('blockquote')).toHaveText(quote);
  await expect(page.getByRole('link', { name: 'Mở nguồn gốc' })).toHaveAttribute('href', 'https://baochinhphu.vn/song-xanh');
  await expect(page.getByRole('table')).toHaveCount(0);
  const add = page.getByRole('button', { name: 'Thêm nguồn', exact: true });
  await expect(add).toHaveCount(1);
  await expect(page.getByRole('textbox')).toHaveCount(0);
  const list = page.locator('.article-source-list');
  expect(await list.evaluate(element => element.scrollWidth <= element.clientWidth)).toBeTruthy();
  await page.screenshot({ path: '.local/article-sources-compact.png' });
  // The add form opens above the list; the list stays readable until a source needs review.
  await add.click();
  await expect(add).toHaveAttribute('aria-expanded', 'true');
  await expect(page.getByRole('combobox')).toHaveCount(0);
  await expect(list).toBeVisible();
  await page.getByRole('textbox', { name: 'Đường dẫn tài liệu', exact: true }).fill('example.org/bai-viet');
  const check = page.getByRole('button', { name: 'Kiểm tra', exact: true });
  await check.click();
  const discovery = page.getByRole('complementary', { name: 'Khám phá và xét duyệt tài liệu' });
  await expect(discovery.getByRole('textbox', { name: 'URL cần đánh giá' })).toHaveValue('example.org/bai-viet');
  await discovery.getByRole('button', { name: 'Đánh giá tài liệu', exact: true }).click();
  await expect(page.getByText('Đã đưa vào Nguồn tin cậy', { exact: true })).toBeVisible();
  expect(calls.find(call => call.path.endsWith('/assess'))?.body.url).toBe('https://example.org/bai-viet');
  expect(calls.find(call => call.path.endsWith('/decide'))?.body.usageEvidence).toEqual({ evidenceId: 'terms1', quote: 'Research allowed.' });
  expect(calls.some(call => call.path.endsWith('/search'))).toBeFalsy();
  await expect(page.getByRole('textbox')).toHaveCount(1);
  await expect(list).toBeHidden();
  await page.screenshot({ path: '.local/article-source-assessment.png', fullPage: true });
  await discovery.getByRole('button', { name: 'Đóng chi tiết' }).click();
  await expect(discovery).toBeHidden();
  await expect(list).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Đường dẫn tài liệu', exact: true })).toHaveValue('example.org/bai-viet');
  await expect(check).toBeFocused();
  await page.getByRole('button', { name: 'Hủy', exact: true }).click();
  await expect(page.getByRole('textbox')).toHaveCount(0);
  await expect(list).toBeVisible();
});

test('gỡ đúng nguồn sau xác nhận, giữ nguyên khi hủy hoặc lỗi API', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const selected = { id: 'm1', articleId: 'article', articleTitle: 'Bài viết mẫu', title: 'Nguồn cần gỡ',
    categories: [], citations: [], contentStatus: 'ready', token: 'membership-token' };
  const other = { ...selected, id: 'm2', title: 'Nguồn giữ lại' };
  const mutations: unknown[] = [];
  let removed = false;
  await page.route('http://folio.test/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/') return route.fulfill({ contentType: 'text/html', body: '<div id="root"></div>' });
    if (path === '/api/research/manage/list') return route.fulfill({ json: {
      urls: [removed ? { ...selected, removedAt: '2026-12-13' } : selected, other], domains: [], topics: [], articles: [],
    } });
    if (path === '/api/research/manage/member') {
      mutations.push(route.request().postDataJSON());
      if (mutations.length === 1) return route.fulfill({ status: 409, json: { error: 'Bài đang xử lý. Thử lại sau.' } });
      removed = true;
      return route.fulfill({ json: { ok: true } });
    }
    return route.fulfill({ status: 500, json: { error: `Unexpected request: ${path}` } });
  });
  await page.goto('http://folio.test/?width=280');
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  const trigger = page.getByRole('button', { name: 'Gỡ nguồn: Nguồn cần gỡ' });
  const dialog = page.getByRole('dialog', { name: 'Gỡ nguồn khỏi bài viết?' });
  await trigger.click();
  await expect(dialog).toContainText('Nguồn cần gỡ');
  await expect(dialog).toContainText('Bài viết mẫu');
  await dialog.getByRole('button', { name: 'Hủy', exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
  expect(mutations).toHaveLength(0);
  await trigger.click();
  const confirm = dialog.getByRole('button', { name: 'Gỡ nguồn', exact: true });
  await confirm.click();
  await expect(dialog.getByRole('alert')).toContainText('Bài đang xử lý. Thử lại sau.');
  await confirm.click();
  await expect(dialog).toBeHidden();
  await expect(trigger).toHaveCount(0);
  const kept = page.locator('.article-source-item > summary strong', { hasText: 'Nguồn giữ lại' });
  await expect(kept).toBeVisible();
  await expect(page.getByRole('button', { name: 'Thêm nguồn', exact: true })).toBeFocused();
  expect(mutations).toEqual(Array(2).fill({ articleId: 'article', membershipId: 'm1', token: 'membership-token', action: 'remove' }));
  await page.goto('http://folio.test/?width=280&readOnly=1');
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  await expect(kept).toBeVisible();
  await expect(page.getByRole('button', { name: /^Gỡ nguồn:/ })).toHaveCount(0);
});

for (const width of [255, 280, 345]) {
  test(`article source form replaces the list in a ${width}px sidebar`, async ({ page }) => {
    const rows = Array.from({ length: 3 }, (_, index) => ({
      id: `source-${index}`, articleId: 'article', title: `Nguồn tham khảo số ${index + 1}`,
      domain: 'example.org', originalUrl: `https://example.org/bai-viet-${index + 1}`,
      categories: [], citations: [], contentStatus: 'ready', researchExcerpts: [],
    }));
    await page.route('http://folio.test/**', route => {
      const path = new URL(route.request().url()).pathname;
      if (path === '/api/research/manage/list') return route.fulfill({ json: { urls: rows, domains: [], topics: [], articles: [] } });
      if (path === '/api/workspace') return route.fulfill({ json: { articles: [], sources: [] } });
      if (path === '/') return route.fulfill({ contentType: 'text/html', body: '<div id="root"></div>' });
      return route.fulfill({ status: 500, json: { error: `Unexpected request: ${path}` } });
    });
    await page.goto(`http://folio.test/?width=${width}${width === 280 ? '&resume=1' : ''}`);
    await page.addStyleTag({ content: css });
    await page.addScriptTag({ content: bundle });
    await page.evaluate(() => document.fonts.ready);

    const toolbar = page.getByRole('toolbar', { name: 'Thao tác bản thảo' });
    await expect(toolbar.getByRole('button')).toHaveCount(3);
    const buttons = await toolbar.getByRole('button').evaluateAll(elements => elements.map(button => ({
      top: button.getBoundingClientRect().top,
      bottom: button.getBoundingClientRect().bottom,
      fits: button.scrollWidth <= button.clientWidth,
      icon: getComputedStyle(button.querySelector('svg')!).display !== 'none',
    })));
    expect(buttons.every(button => button.top === buttons[0].top && button.bottom === buttons[0].bottom && button.fits)).toBe(true);
    expect(buttons.every(button => button.icon === (width >= 320))).toBe(true);

    const tab = page.getByRole('tabpanel', { name: 'Nguồn 3' });
    const list = tab.locator('.article-source-list');
    const saved = tab.getByText('Nguồn đã trích trong bài', { exact: true });
    const intro = tab.getByText('Bài viết dùng 3 nguồn.', { exact: true });
    const trigger = tab.locator('.article-source-actions').getByRole('button', { name: 'Thêm nguồn', exact: true });
    await expect(list.locator('.article-source-item')).toHaveCount(3);
    await expect(saved).toBeVisible();
    await trigger.click();

    // The form opens inline above the list. Nothing in the narrow sidebar may spill sideways.
    const form = tab.locator('.article-source-add');
    const url = form.getByRole('textbox', { name: 'Đường dẫn tài liệu', exact: true });
    await expect(trigger).toHaveAttribute('aria-expanded', 'true');
    await expect(form).toBeVisible();
    await expect(list).toBeVisible();
    await expect(intro).toBeVisible();
    expect(await tab.evaluate(panel => panel.scrollWidth <= panel.clientWidth)).toBe(true);
    const box = (await form.boundingBox())!;
    const formButtons = ['Kiểm tra', 'Hủy', 'Thêm vào bài viết'].map(name => form.getByRole('button', { name, exact: true }));
    for (const control of [url, ...formButtons]) {
      await expect(control).toBeVisible();
      const field = (await control.boundingBox())!;
      expect(field.x).toBeGreaterThanOrEqual(box.x);
      expect(field.x + field.width).toBeLessThanOrEqual(box.x + box.width + 1);
    }
    await page.locator('.article-side-column').screenshot({ path: `.local/test-artifacts/article-source-sidebar-${width}.png` });
    await form.getByRole('button', { name: 'Hủy', exact: true }).click();
    await expect(form).toBeHidden();
    await expect(trigger).toHaveAttribute('aria-expanded', 'false');
    await expect(list).toBeVisible();
  });
}
