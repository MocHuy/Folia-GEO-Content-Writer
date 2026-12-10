import { expect, test } from "@playwright/test";
import { build } from "vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

let bundle: string, css: string;
test.beforeAll(async () => {
  const out = ".local/test-artifacts/research-disclosure/bundle";
  await build({ configFile: false, envDir: false, logLevel: "silent", plugins: [react()],
    define: { "process.env.NODE_ENV": JSON.stringify("production") },
    build: { outDir: resolve(out), emptyOutDir: false,
      lib: { entry: resolve("tests/e2e/fixtures/research-disclosure.tsx"), name: "ResearchDisclosureFixture", formats: ["iife"] },
      rollupOptions: { output: { entryFileNames: "fixture.js" } } } });
  bundle = readFileSync(`${out}/fixture.js`, "utf8");
  css = readFileSync(`${out}/folio-geo-studio.css`, "utf8");
});

test("live discovery discloses URL decisions and keeps them after completion", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.setViewportSize({ width: 1280, height: 1000 });
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  const streams = page.locator('.activity-research-stream');
  await expect(streams).toHaveCount(2);
  const discovery = streams.nth(0);
  const research = streams.nth(1);
  const queryBox = research.locator('.activity-research-query-disclosure');
  await expect(discovery.locator('.activity-research-query-disclosure')).toHaveCount(0);
  await expect(queryBox.locator('ul')).not.toBeVisible();
  await queryBox.getByText('Truy vấn nghiên cứu', { exact: true }).click();
  await expect(queryBox.locator('li')).toHaveCount(2);
  await expect(queryBox.locator('li').first()).toHaveText('Truy vấn gốcSống xanh và giảm rác thải nhựa');
  await expect(discovery).toContainText('Đã thêm');
  await expect(discovery.locator('.activity-research-sites')).not.toBeVisible();
  await discovery.locator('.activity-research-disclosure > summary').click();
  await expect(discovery).not.toContainText('Đã đọc bài');
  await expect(page.getByText('Các bước đã chạy')).toHaveCount(0);
  const pending = discovery.locator('.activity-research-sites > li').filter({ hasText: 'pending.example' });
  await expect(pending.getByText('Trang phản hồi quá thời gian cho phép.')).not.toBeVisible();
  await pending.locator('summary').click();
  await expect(pending.getByText('Trang phản hồi quá thời gian cho phép.')).toBeVisible();
  await expect(pending.getByRole('button', { name: 'Thử lại' })).toBeDisabled();
  await expect(pending.getByRole('link')).toHaveAttribute('href', 'https://pending.example/page');
  await pending.locator('summary').click();
  await expect(pending.getByRole('link')).not.toBeVisible();
  const allowed = discovery.locator('.activity-research-sites > li').filter({ hasText: 'new.example' });
  await allowed.locator('summary').click();
  await expect(allowed).toContainText('Tier B');
  await expect(discovery.locator('.activity-research-sites').getByText('Nguồn không uy tín', { exact: true })).toHaveCount(1);
  expect(await allowed.locator('summary').evaluate(el => getComputedStyle(el, '::before').content)).toBe('""');
  await expect(allowed.locator('summary svg')).toHaveCount(0);
  await expect(page.getByText('web_search', { exact: false })).toHaveCount(0);
  await page.getByRole('button', { name: 'Thêm lượt tìm đối chiếu' }).click();
  await expect(queryBox.locator('li')).toHaveCount(3);
  await expect(queryBox.locator('li').last()).toHaveText('Truy vấn 2Giảm nhựa dùng một lần trong gia đình');
  await expect(queryBox).toHaveAttribute('open', '');
  await expect(research).toContainText('2 bài đọc');
  await page.getByRole('button', { name: 'Hoàn tất lượt chạy' }).click();
  await expect(streams).toHaveCount(2);
  await expect(research).toContainText('Đã chọn 0 nguồn');
  await expect(queryBox.locator('li')).toHaveCount(3);
  await page.screenshot({ path: '.local/test-artifacts/research-disclosure/research-queries.png', fullPage: true });
  await queryBox.locator('summary').click();
  await expect(queryBox.locator('ul')).not.toBeVisible();
  await research.locator('.activity-research-disclosure:not(.activity-research-query-disclosure) > summary').click();
  await expect(page.locator('.activity-chat-message > .activity-chat-body > [role="status"]')).toHaveCount(0);
  await expect(discovery.locator('.activity-research-sites > li')).toHaveCount(3);
  await page.screenshot({ path: '.local/test-artifacts/research-disclosure/research-disclosure.png', fullPage: true });
  expect(errors).toEqual([]);
});

test('supplemental handoffs appear live as a separate round and retain research errors', async ({ page }) => {
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  await expect(page.locator('.activity-research-stream')).toHaveCount(2);
  await page.getByRole('button', { name: 'Mô phỏng Gạo nhờ tìm nguồn' }).click();
  await expect(page.getByText('Nhờ Bé Tiêu tìm nguồn về vệ sinh loa.', { exact: true })).toBeVisible();
  await expect(page.getByText('Bé Tiêu đang tìm bổ sung.', { exact: true })).toBeVisible();
  await expect(page.locator('.activity-research-stream')).toHaveCount(3);
  await expect(page.locator('.activity-research-stream').last()).toContainText('Nhật ký tìm nguồn bổ sung.');
  await expect(page.locator('.activity-research-stream').last()).not.toContainText('Đã chọn 0 nguồn');
  await expect(page.getByText('· Tìm nguồn bổ sung, lượt 1', { exact: true })).toBeVisible();
  await expect(page.getByText('Chưa hoàn tất tìm bổ sung: AI đã hết giới hạn token trước khi viết xong kết quả.', { exact: true })).toBeVisible();
  await expect(page.getByText('Cần thêm một lượt để hoàn thành phần đang viết.', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Hoàn tất lượt chạy' }).click();
  await expect(page.locator('.activity-research-stream')).toHaveCount(3);
  await expect(page.getByText('Nhờ Bé Tiêu tìm nguồn về vệ sinh loa.', { exact: true })).toHaveCount(1);
});
