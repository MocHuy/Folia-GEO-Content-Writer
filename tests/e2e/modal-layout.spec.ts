import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { build } from 'vite';
import react from '@vitejs/plugin-react';

let bundle: string;
let styles: string;
test.beforeAll(async () => {
  await build({ configFile: false, envDir: false, logLevel: 'silent', plugins: [react()],
    define: { 'process.env.NODE_ENV': JSON.stringify('production') },
    build: { outDir: resolve('.local/test-artifacts/modal-layout/bundle'), emptyOutDir: false,
      lib: { entry: resolve('tests/e2e/fixtures/modal-layout.tsx'), name: 'ModalLayoutFixture', formats: ['iife'] },
      rollupOptions: { output: { entryFileNames: 'fixture.js' } } } });
  bundle = readFileSync('.local/test-artifacts/modal-layout/bundle/fixture.js', 'utf8');
  styles = readFileSync('.local/test-artifacts/modal-layout/bundle/folio-geo-studio.css', 'utf8');
  for (const family of ['be-vietnam-pro', 'newsreader']) {
    for (const weight of [400, 600]) {
      styles += readFileSync(`node_modules/@fontsource/${family}/${weight}.css`, 'utf8')
        .replace(/url\(['"]?\.\/files\/([^)'" ]+)['"]?\)/g, (_, file) =>
          `url(data:font/woff2;base64,${readFileSync(`node_modules/@fontsource/${family}/files/${file}`).toString('base64')})`);
    }
  }
});
test.beforeEach(async ({ page }) => {
  await page.setContent('<html lang="vi"><body><div id="root"></div></body></html>');
  await page.addStyleTag({ content: styles });
  await page.addScriptTag({ content: bundle });
  await page.evaluate(() => document.fonts.ready);
});

for (const width of [1366, 390]) {
  test(`dialogs keep padded content inside viewport at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 640 : 850 });
    for (const kind of ['revision', 'members', 'form', 'brand', 'refresh', 'help', 'source']) {
      await page.getByRole('button', { name: kind, exact: true }).click();
      const dialog = page.getByRole('dialog');
      await expect(dialog).toBeVisible();
      await expect(async () => {
        const box = await dialog.evaluate(el => {
          const r = el.getBoundingClientRect();
          const body = el.querySelector<HTMLElement>('.modal-body')!;
          const b = body.getBoundingClientRect();
          const first = body.firstElementChild!.getBoundingClientRect();
          return { left: r.left, right: r.right, top: r.top, bottom: r.bottom,
            overflow: body.scrollWidth - body.clientWidth, inset: first.left - b.left };
        });
        expect(box.left).toBeGreaterThanOrEqual(10);
        expect(box.right).toBeLessThanOrEqual(width - 10);
        expect(box.top).toBeGreaterThanOrEqual(10);
        expect(box.bottom).toBeLessThanOrEqual((width === 390 ? 640 : 850) - 10);
        expect(box.overflow).toBeLessThanOrEqual(1);
        expect(box.inset).toBeGreaterThanOrEqual(width === 390 ? 16 : 24);
      }).toPass();
      if (kind === 'revision') {
        const headingTop = (await dialog.locator('.modal-heading').boundingBox())!.y;
        await dialog.locator('.modal-body').focus();
        await page.keyboard.press('PageDown');
        await expect.poll(() => dialog.locator('.modal-body').evaluate(el => el.scrollTop)).toBeGreaterThan(0);
        expect((await dialog.locator('.modal-heading').boundingBox())!.y).toBeCloseTo(headingTop, 0);
        await expect(dialog.getByRole('button', { name: 'Đóng', exact: true })).toBeInViewport();
        await dialog.locator('.modal-body').evaluate(el => { el.scrollTop = 0; });
      }
      await page.screenshot({ path: `.local/test-artifacts/modal-layout/${kind}-${width}.png` });
      await page.keyboard.press('Escape');
      await expect(dialog).toHaveCount(0);
      await expect(page.getByRole('button', { name: kind, exact: true })).toBeFocused();
    }
  });
}

test('Tab stays in the dialog and Escape restores the trigger without reaching the page', async ({ page }) => {
  await page.getByRole('button', { name: 'form', exact: true }).click();
  const dialog = page.getByRole('dialog');
  for (const key of ['Tab', 'Shift+Tab']) {
    for (let i = 0; i < 12; i += 1) {
      await page.keyboard.press(key);
      expect(await dialog.evaluate(el => el.contains(document.activeElement))).toBe(true);
    }
  }
  await page.getByRole('textbox', { name: 'Tên hiển thị' }).fill('Thay đổi trong form');
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'form', exact: true })).toBeFocused();
  expect(await page.evaluate(() => (window as any).backgroundEscapes)).toBe(0);
});

test('Escape closes a nested dialog first, then its parent', async ({ page }) => {
  await page.getByRole('button', { name: 'form', exact: true }).click();
  await page.getByRole('button', { name: 'Mở xác nhận', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Xác nhận thay đổi' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Xác nhận thay đổi' })).toHaveCount(0);
  await expect(page.getByRole('dialog', { name: 'Cài đặt và nội dung' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Mở xác nhận', exact: true })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('Escape collapses a focused disclosure before closing its dialog', async ({ page }) => {
  await page.getByRole('button', { name: 'form', exact: true }).click();
  await page.getByText('Tùy chọn thêm', { exact: true }).click();
  await page.getByRole('textbox', { name: 'Ghi chú' }).focus();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByText('Tùy chọn thêm', { exact: true }).locator('..')).not.toHaveAttribute('open');
  await expect(page.getByText('Tùy chọn thêm', { exact: true })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('a guarded dialog remains open during an operation', async ({ page }) => {
  await page.getByRole('button', { name: 'form', exact: true }).click();
  await page.getByRole('button', { name: 'Bắt đầu xử lý' }).click();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('button', { name: 'Kết thúc xử lý' }).click();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('Escape dismisses the select picker before its parent dialog', async ({ page }) => {
  await page.getByRole('button', { name: 'form', exact: true }).click();
  const select = page.getByRole('combobox', { name: 'Giọng văn' });
  await select.focus();
  await page.keyboard.press('Space');
  await expect.poll(() => select.evaluate(el => el.matches(':open'))).toBe(true);
  await page.keyboard.press('Escape');
  await expect.poll(() => select.evaluate(el => el.matches(':open'))).toBe(false);
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('the calendar stays in the viewport and Escape dismisses it before its dialog', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 640 });
  await page.getByRole('button', { name: 'form', exact: true }).click();
  await page.locator('.date-time-filter > summary').click();
  const calendar = page.locator('.date-time-popover');
  await expect(calendar).toBeVisible();
  await expect(calendar).toBeInViewport();
  const box = (await calendar.boundingBox())!;
  expect(box.x).toBeGreaterThanOrEqual(10);
  expect(box.x + box.width).toBeLessThanOrEqual(380);
  expect(box.y).toBeGreaterThanOrEqual(10);
  expect(box.y + box.height).toBeLessThanOrEqual(630);
  await calendar.getByRole('button', { name: 'Tháng sau' }).focus();
  await page.keyboard.press('Escape');
  await expect(calendar).not.toBeVisible();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.locator('.date-time-filter > summary')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

test('an open calendar in the parent does not consume a nested dialog Escape', async ({ page }) => {
  await page.getByRole('button', { name: 'form', exact: true }).click();
  await page.locator('.date-time-filter > summary').click();
  await page.getByRole('button', { name: 'Mở xác nhận', exact: true }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog', { name: 'Xác nhận thay đổi' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Xác nhận thay đổi' })).toHaveCount(0);
  await expect(page.getByRole('dialog', { name: 'Cài đặt và nội dung' })).toBeVisible();
  await expect(page.locator('.date-time-filter')).toHaveAttribute('open');
  await page.keyboard.press('Escape');
  await expect(page.locator('.date-time-filter')).not.toHaveAttribute('open');
  await expect(page.getByRole('dialog')).toBeVisible();
});

test('brand save stays at the bottom of the left column and submits its associated form', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 850 });
  await page.getByRole('button', { name: 'brand', exact: true }).click();
  const save = page.getByRole('button', { name: 'Lưu hồ sơ', exact: true });
  const form = page.locator('.brand-form');
  await expect(save).toBeDisabled();
  const before = (await save.boundingBox())!;
  const fields = (await form.boundingBox())!;
  const sidebar = (await page.locator('.brand-profile-overview').boundingBox())!;
  expect(before.x + before.width).toBeLessThanOrEqual(fields.x);
  expect(Math.abs(before.y + before.height - sidebar.y - sidebar.height)).toBeLessThanOrEqual(2);
  await form.evaluate(el => { el.scrollTop = el.scrollHeight; });
  expect((await save.boundingBox())!.y).toBeCloseTo(before.y, 0);
  await expect(save).toBeInViewport();
  const name = page.getByRole('textbox', { name: /Tên thương hiệu/ });
  await name.fill('Thương hiệu đã sửa');
  await expect(save).toBeEnabled();
  await save.click();
  await expect(save).toBeDisabled();
  expect(await page.evaluate(() => (window as any).fixtureRequests.filter((r: any) => r.method === 'PUT').map((r: any) => JSON.parse(r.body).name))).toEqual(['Thương hiệu đã sửa']);
  await page.screenshot({ path: '.local/test-artifacts/modal-layout/brand-save-left.png' });
});

test('the external save button preserves native form validation', async ({ page }) => {
  await page.getByRole('button', { name: 'brand', exact: true }).click();
  const name = page.getByRole('textbox', { name: /Tên thương hiệu/ });
  await name.fill('');
  await page.getByRole('button', { name: 'Lưu hồ sơ', exact: true }).click();
  await expect(name).toBeFocused();
  expect(await page.evaluate(() => (window as any).fixtureRequests.filter((r: any) => r.method === 'PUT').length)).toBe(0);
});

test('the guide gives complete steps and supports keyboard topic navigation', async ({ page }) => {
  await page.getByRole('button', { name: 'help', exact: true }).click();
  const topics = page.getByRole('tablist', { name: 'Chủ đề hướng dẫn' });
  await expect(topics.getByRole('tab')).toHaveCount(7);
  await expect(page.getByRole('tabpanel')).toContainText('30 câu');
  await topics.getByRole('tab', { name: 'Chuẩn bị tòa soạn' }).focus();
  await page.keyboard.press('ArrowDown');
  await expect(topics.getByRole('tab', { name: 'Tạo và sửa bản thảo' })).toBeFocused();
  await expect(page.getByRole('tabpanel')).toContainText(/lưu bản nháp/i);
  await topics.getByRole('tab', { name: 'Làm mới bài đã đăng' }).click();
  await expect(page.getByRole('tabpanel')).toContainText('bài và nguồn đang sử dụng chưa bị ghi đè');
  await expect(page.getByRole('tabpanel')).toContainText('chưa phải xuất bản lại');
  await page.locator('.modal-body').evaluate(el => { el.scrollTop = el.scrollHeight; });
  await page.keyboard.press('End');
  await expect(topics.getByRole('tab', { name: 'Khi chưa thao tác được' })).toBeFocused();
  await expect.poll(() => page.locator('.modal-body').evaluate(el => el.scrollTop)).toBe(0);
  await expect(page.getByRole('tabpanel')).toContainText('nút bị khóa');
  await page.getByRole('button', { name: 'Tạo bài viết', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Tên hiển thị' })).toBeVisible();
});

test('review and attention tabs have distinct rows and matching totals', async ({ page }) => {
  await page.route('http://queue-fixture.test/**', route => route.fulfill({contentType:'text/html',body:'<div id="root"></div>'}));
  await page.goto('http://queue-fixture.test/?queues');
  await page.addStyleTag({content:styles});
  await page.addScriptTag({content:bundle});
  await page.getByRole('button',{name:/^Chờ duyệt/}).click();
  await expect(page.getByRole('row')).toHaveCount(2);
  await expect(page.getByText('Bài đã gửi',{exact:true})).toHaveCount(0);
  await expect(page.getByText('Bài chờ làm mới',{exact:true})).toBeVisible();
  await expect(page.getByText('Bài cần sửa',{exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:/^Bài đã gửi duyệt/}).click();
  await expect(page.getByRole('row')).toHaveCount(2);
  await expect(page.getByRole('row').getByText('Bài đã gửi',{exact:true})).toBeVisible();
  await expect(page.getByText('Bài chờ làm mới',{exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:/^Cần xử lý/}).click();
  await expect(page.getByRole('row')).toHaveCount(2);
  await expect(page.getByText('Bài cần sửa',{exact:true})).toBeVisible();
  await expect(page.getByText('Bài đã gửi',{exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:/^Sẵn sàng duyệt/}).click();
  await expect(page.getByRole('row')).toHaveCount(2);
  await expect(page.getByRole('row').getByText('Bài đủ điều kiện',{exact:true})).toBeVisible();
  await expect(page.getByText('Bài đã gửi',{exact:true})).toHaveCount(0);
});

test('UC08 online evaluation starts only by explicit action and shows its own report', async ({ page }) => {
  await page.route('http://online-fixture.test/**', route => route.fulfill({contentType:'text/html',body:'<div id="root"></div>'}));
  await page.goto('http://online-fixture.test/?online');
  await page.addStyleTag({content:styles});
  await page.addScriptTag({content:bundle});
  await expect(page.getByRole('heading',{name:'Đánh giá UC08 trên bộ ca cố định'})).toBeVisible();
  expect(await page.evaluate(()=>(window as any).fixtureRequests.filter((r:any)=>r.method==='POST').length)).toBe(0);
  await expect(page.getByRole('textbox')).toHaveCount(0);
  await page.getByRole('button',{name:'Chạy đánh giá UC08'}).click();
  await expect(page.getByRole('heading',{name:'Kết quả UC08: 10/13 ca đạt'})).toBeVisible();
  await expect(page.locator('.refresh-online > details')).toHaveCount(14);
  await expect(page.getByText(/Logic tự động: 9\/9/)).toBeVisible();
  expect(await page.evaluate(()=>(window as any).fixtureRequests.filter((r:any)=>r.method==='POST').length)).toBe(1);
  await page.getByText('uc08-case-9: Đạt',{exact:true}).click();
  await expect(page.getByText('Sau: Mới',{exact:true})).toBeVisible();
});
