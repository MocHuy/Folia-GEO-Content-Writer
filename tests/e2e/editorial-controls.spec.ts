import { test, expect } from '@playwright/test';

test('date range, time dropdown and sort filter actual articles and close predictably', async ({ page }, testInfo) => {
  await page.request.post('/api/auth/login', { data: { username: 'user', password: '123' } });
  const state = await (await page.request.get('/api/workspace')).json();
  const latest = state.articles.reduce((date: Date, item: { updatedAt: string }) =>
    new Date(item.updatedAt) > date ? new Date(item.updatedAt) : date, new Date(0));
  await page.clock.setFixedTime(new Date(latest.getFullYear(), latest.getMonth(), 10, 12));
  await page.goto('/#articles');
  const sort = page.getByLabel('Sắp xếp bài viết', { exact: true });
  expect(await sort.evaluate(element => ({ height: getComputedStyle(element).height, font: getComputedStyle(element).fontSize }))).toEqual({ height: '36px', font: '13px' });
  await page.getByLabel('Sắp xếp bài viết', { exact: true }).selectOption('oldest');
  await page.getByLabel('Sắp xếp bài viết', { exact: true }).click();
  await page.screenshot({ path: testInfo.outputPath('sort-dropdown.png'), animations: 'disabled' });
  await page.keyboard.press('Escape');
  const filters = page.getByLabel(/^Bộ lọc(?: \(\d+\))?$/, { exact: true });
  await filters.click();
  await expect(page.getByText('Từ ngày', { exact: true })).toBeVisible();
  const after = page.getByLabel('Từ thời điểm cập nhật', { exact: true }).first();
  await after.click();
  const calendar = page.getByRole('group', { name: 'Từ thời điểm cập nhật' });
  await calendar.getByRole('button', { name: 'Tháng sau', exact: true }).click();
  await calendar.getByRole('button', { name: /^\d{4}-\d{2}-01$/ }).click();
  await calendar.getByLabel('Từ giờ', { exact: true }).selectOption('10');
  await calendar.getByLabel('Từ phút', { exact: true }).selectOption('30');
  await page.screenshot({ path: testInfo.outputPath('calendar-desktop.png'), animations: 'disabled' });
  expect(await calendar.evaluate(element => element.getBoundingClientRect().bottom <= innerHeight)).toBe(true);
  await calendar.getByRole('button', { name: 'Áp dụng' }).click();
  await expect(calendar).not.toBeVisible();
  await expect(page.getByText('Không tìm thấy bài phù hợp', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Xóa ngày bắt đầu' }).click();
  await expect(page.getByText('Không tìm thấy bài phù hợp', { exact: true })).toHaveCount(0);
  await filters.click();
  await after.click();
  await page.keyboard.press('Escape');
  await expect(calendar).not.toBeVisible();
  await expect(after).toBeFocused();
  await after.click();
  const sidebar = page.getByRole('complementary', { name: 'Thanh điều hướng chính' });
  const sidebarBox = (await sidebar.boundingBox())!;
  await page.mouse.click(sidebarBox.x + sidebarBox.width - 8, sidebarBox.y + sidebarBox.height / 2);
  await expect(calendar).not.toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await filters.click();
  await after.click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('calendar-mobile.png'), animations: 'disabled' });
  expect(await calendar.evaluate(element => element.getBoundingClientRect().bottom <= innerHeight)).toBe(true);
  await page.keyboard.press('Escape');
  await page.setViewportSize({ width: 390, height: 480 });
  await after.click();
  expect(await calendar.evaluate(element => {
    const bounds = element.getBoundingClientRect();
    return bounds.top >= 0 && bounds.bottom <= innerHeight;
  })).toBe(true);
});

test('newsroom profile groups identity and fields, article keeps tools separate from the draft', async ({ page }, testInfo) => {
  const username = `ux_owner_${Date.now().toString(36)}`;
  await page.request.post('/api/__qa/account', { data: { username, password: 'Folia sample password 2026!' } });
  await page.request.post('/api/auth/login', { data: { username, password: 'Folia sample password 2026!' } });
  const room = await (await page.request.post('/api/newsrooms', { data: { name: 'Bàn biên tập Hiên Trà', brand: {
    name: 'Hiên Trà', description: 'Chia sẻ cách pha trà tại nhà từ tài liệu đã lưu.', audience: 'Người thích pha trà tại nhà',
    voice: 'Gần gũi, xưng mình và bạn.', tagline: 'Một tách trà, một khoảng nghỉ', forbidden: 'chữa bệnh',
  } } })).json();
  await page.request.post(`/api/__qa/newsroom-fixture?newsroom=${room.id}`);
  await page.goto(`/#newsrooms/${room.id}`);
  await expect(page.getByRole('table')).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('newsroom-list.png'), animations: 'disabled' });
  await page.getByRole('button', { name: /mở menu tài khoản$/ }).click();
  await page.getByRole('menuitem', { name: 'Cài đặt tòa soạn' }).click();
  const modal = page.getByRole('dialog', { name: 'Cài đặt tòa soạn' });
  await expect(modal.getByRole('complementary', { name: 'Thông tin tòa soạn' })).toContainText('@' + username);
  await expect(modal.getByLabel(/Giới thiệu thương hiệu/)).toBeVisible();
  expect(await modal.locator('.modal-heading').evaluate(element => getComputedStyle(element).backgroundColor)).toBe('rgba(0, 0, 0, 0)');
  await page.screenshot({ path: testInfo.outputPath('newsroom-profile.png'), animations: 'disabled' });
  await modal.getByRole('tab', { name: 'Hồ sơ tòa soạn' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(modal.getByRole('tab', { name: 'Kết nối WordPress' })).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('Home');
  await expect(modal.getByRole('tab', { name: 'Hồ sơ tòa soạn' })).toHaveAttribute('aria-selected', 'true');
  await modal.getByRole('button', { name: 'Đóng', exact: true }).click();
  await page.goto(`/#newsrooms/${room.id}/articles/a1`);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  for (const width of [1440, 1280, 1024]) {
    await page.setViewportSize({ width, height: 900 });
    if (width === 1440) {
      const draft = await page.locator('.document-panel').boundingBox();
      expect(draft?.width ?? 0).toBeGreaterThanOrEqual(680);
    }
    await page.screenshot({ path: testInfo.outputPath(`article-${width}.png`), animations: 'disabled' });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole('tab', { name: 'Kiểm tra', exact: true }).click();
  await expect(page.getByText('0/0 khẳng định')).toHaveCount(0);
  await expect(page.getByRole('button', { name: /Tất cả \(\d+\)/, pressed: true })).toBeVisible();

  await page.screenshot({ path: testInfo.outputPath('article-evidence.png'), animations: 'disabled' });
  const sources = page.getByRole('tab', { name: 'Nguồn', exact: true });
  await sources.click();
  await expect(page.getByRole('tabpanel', { name: 'Nguồn' })).toContainText('nguồn giả lập');
  await page.locator('.citation-ref').first().click();
  await expect(sources).toHaveAttribute('aria-selected', 'false');
  await expect(page.getByRole('tab', { name: 'Kiểm tra' })).toHaveAttribute('aria-selected', 'true');

  await page.getByRole('button', { name: 'Về danh sách bài viết' }).click();
  await expect(page.getByRole('table')).toBeVisible();
});
