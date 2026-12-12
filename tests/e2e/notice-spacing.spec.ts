import { test, expect } from '@playwright/test';

for (const width of [390, 1280]) {
  test(`missing newsroom separates title, explanation and action at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    const login = await page.request.post('/api/auth/login', { data: { username: 'user', password: '123' } });
    expect(login.ok()).toBeTruthy();
    await page.goto('/#newsrooms/missing-newsroom');
    const alert = page.getByRole('alert').filter({ has: page.getByRole('heading', { name: 'Không mở được tòa soạn' }) });
    await expect(alert).toBeVisible();
    await page.evaluate(() => document.fonts.ready.then(() => {}));
    const [title, message, action] = await Promise.all([
      alert.getByRole('heading').boundingBox(), alert.locator('p').boundingBox(),
      alert.getByRole('button', { name: 'Về danh sách tòa soạn' }).boundingBox(),
    ]);
    expect(message!.y - title!.y - title!.height).toBeGreaterThanOrEqual(8);
    expect(action!.y - message!.y - message!.height).toBeGreaterThanOrEqual(16);
    expect(action!.x + action!.width).toBeLessThanOrEqual(width);
  });
}
