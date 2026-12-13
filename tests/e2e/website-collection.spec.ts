import { test, expect } from '@playwright/test';

test('knowledge collection sends the active newsroom and displays partial results', async ({ page }) => {
  const account = { username: `crawl_${Date.now().toString(36)}`, password: 'Folia sample password 2026!' };
  expect((await page.request.post('/api/__qa/account', { data: account })).status()).toBe(201);
  await page.request.post('/api/auth/login', { data: account });
  const response = await page.request.post('/api/newsrooms', { data: {
    name: 'Website collection', brand: { name: 'Tea website', description: 'Tea brewing guides and articles',
      audience: 'People who brew tea at home', voice: 'Clear and friendly' },
  } });
  expect(response.ok()).toBeTruthy();
  const room = await response.json();
  await page.route('**/api/research/website', async route => {
    expect(route.request().headers()['x-folio-newsroom']).toBe(room.id);
    await route.fulfill({ json: { sources: [{ id: 'saved', title: 'Tea guide' }], alreadyStored: 2,
      skipped: [{ url: 'https://brand.example/broken', message: 'HTTP 404' }], limited: true } });
  });
  await page.goto(`/#newsrooms/${room.id}/knowledge`);
  const dialog = page.getByRole('dialog', { name: 'Kho tri thức' });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText('Độ chuyên sâu', { exact: true })).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: 'Thu thập bài từ website tòa soạn', exact: true })).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Thu thập bài từ website thương hiệu', exact: true }).click();
  await expect(dialog.getByRole('status')).toContainText('Đã lưu 1 trang vào kho tri thức');
  await expect(dialog.getByRole('status')).toContainText('2 trang đã có');
  await dialog.getByText('Chi tiết trang chưa thu thập', { exact: true }).click();
  await expect(dialog.getByText('HTTP 404', { exact: false })).toBeVisible();
});
