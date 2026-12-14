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
  await expect(discovery.getByText('Bé Bắp đã đưa 1 tên miền vào Nguồn tin cậy.')).toBeVisible();
  await expect(discovery.getByText('1 tên miền thuộc Nguồn không uy tín.')).toBeVisible();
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

for (const width of [1280, 390]) {
  test(`Bé Tiêu shows confirmed domain decisions without overflow at ${width}px`, async ({ page, baseURL }, testInfo) => {
    await page.setViewportSize({ width, height: 820 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.setContent(`<html><head><base href="${baseURL}/"></head><body><div id="root"></div></body></html>`);
    await page.addStyleTag({ content: css });
    await page.addScriptTag({ content: bundle });
    await page.getByRole('button', { name: 'Mô phỏng Bé Tiêu đang kiểm tra' }).click();

    const message = page.locator('.activity-chat-message[data-discovery]');
    const discovery = message.locator('.activity-discovery-stream');
    await expect(message.locator('.activity-chat-byline strong')).toHaveText('Bé Tiêu');
    await expect(message.locator('.activity-chat-byline time')).toBeVisible();
    await expect.poll(() => message.locator('img').evaluate((avatar: HTMLImageElement) => avatar.naturalWidth)).toBeGreaterThan(0);
    await expect(discovery.getByText('4 URL, 4 tên miền', { exact: true })).toBeVisible();
    await expect(discovery.getByText('Đã xét 1 tên miền', { exact: true })).toBeVisible();
    await expect(discovery.getByText('Tối đa 3 tên miền', { exact: true })).toBeVisible();
    await expect(discovery.getByRole('status')).toHaveText('Đọc trang giới thiệu hoặc điều khoản sử dụng.');
    await expect(discovery.getByRole('status').locator('svg')).toHaveCSS('animation-name', 'none');
    const toggle = discovery.locator('.activity-research-disclosure > summary');
    await expect(toggle).toHaveText('Xem 4 tên miền');
    const sites = discovery.locator('.activity-research-sites');
    await expect(sites).toBeHidden();
    await message.screenshot({ path: testInfo.outputPath(`be-tieu-${width}-closed.png`) });

    await toggle.focus();
    await page.keyboard.press('Enter');
    const checking = sites.locator('li').filter({ hasText: 'long-coffee-research' });
    const limited = sites.locator('li').filter({ hasText: 'limited.example' });
    const waiting = sites.locator('li').filter({ hasText: 'waiting.example' });
    await expect(checking.getByText('Đang kiểm tra', { exact: true })).toBeVisible();
    await expect(waiting.getByText('Chờ kiểm tra', { exact: true })).toBeVisible();
    await expect(limited.getByText('Bỏ qua do giới hạn', { exact: true })).toBeVisible();
    await expect(sites.getByText('Bỏ qua do giới hạn', { exact: true })).toHaveCount(1);
    await expect(limited.getByRole('button', { name: 'Thử lại' })).toHaveCount(0);
    const siteToggle = checking.locator('summary');
    await siteToggle.focus();
    await page.keyboard.press('Space');
    await expect(checking.getByRole('link')).toHaveAttribute('href', 'https://www.long-coffee-research-and-brewing-workshop.example/coffee');
    await expect(checking.getByText('Đọc trang giới thiệu hoặc điều khoản sử dụng.', { exact: true })).toBeVisible();
    expect(await checking.evaluate(row => row.scrollWidth <= row.clientWidth)).toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await page.keyboard.press('Space');
    await expect(checking.getByRole('link')).toBeHidden();
    await message.screenshot({ path: testInfo.outputPath(`be-tieu-${width}-open.png`) });

    await page.getByRole('button', { name: 'Hoàn tất lượt chạy' }).click();
    await expect(discovery.getByRole('status')).toHaveCount(0);
    await expect(waiting.getByText('Chưa có kết luận', { exact: true })).toBeVisible();
    await expect(limited.getByText('Bỏ qua do giới hạn', { exact: true })).toBeVisible();
  });
}

test('Bé Bắp keeps a single-line byline and stops showing counts when the research result arrives', async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 440, height: 820 });
  await page.setContent(`<html><head><base href="${baseURL}/"></head><body><div id="root"></div></body></html>`);
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  const message = page.locator('.activity-chat-message[data-research]').filter({ hasText: 'Cắt lọc từ Nguồn tin cậy' });
  await expect(message.locator('.activity-chat-caption')).toHaveText('Cắt lọc từ Nguồn tin cậy');
  await expect(message.locator('.activity-chat-byline strong')).toHaveText('Bé Bắp');
  await expect(message.locator('.activity-research-count')).toHaveText(/^\d+ truy vấn, \d+ URL tìm thấy, \d+ bài đọc$/);
  const name = await message.locator('.activity-chat-byline strong').boundingBox();
  const time = await message.locator('.activity-chat-byline time').boundingBox();
  expect(name && time).toBeTruthy();
  expect(Math.abs(name!.y - time!.y)).toBeLessThan(8);
  expect(name!.height).toBeLessThan(24);
  expect(time!.x).toBeGreaterThan(name!.x + name!.width);
  await page.getByRole('button', { name: 'Nhận kết quả lọc nguồn' }).click();
  await expect(message.locator('.activity-research-count')).toHaveCount(0);
  await expect(message.locator('.activity-research-result')).toContainText('Đã chọn 2 nguồn; đã có nguồn từ nhiều tên miền.');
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
  await expect(page.getByText('Cắt lọc từ Nguồn tin cậy (bổ sung lượt 1)', { exact: true })).toBeVisible();
  await expect(page.getByText('Chưa hoàn tất tìm bổ sung: AI đã hết giới hạn token trước khi viết xong kết quả.', { exact: true })).toBeVisible();
  await expect(page.getByText('Cần thêm một lượt để hoàn thành phần đang viết.', { exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Hoàn tất lượt chạy' }).click();
  await expect(page.locator('.activity-research-stream')).toHaveCount(3);
  await expect(page.getByText('Nhờ Bé Tiêu tìm nguồn về vệ sinh loa.', { exact: true })).toHaveCount(1);
});

test('live chat keeps the reading position until following the latest messages again', async ({ page }) => {
  await page.setViewportSize({ width: 440, height: 820 });
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.addStyleTag({ content: css + '\n.activity-chat-scroll { max-height: 240px; }' });
  await page.addScriptTag({ content: bundle });

  const scroller = page.locator('.activity-chat-scroll');
  const gap = () => scroller.evaluate(el => el.scrollHeight - el.clientHeight - el.scrollTop);
  const latest = page.getByRole('button', { name: /Về tin mới nhất/ });
  const receive = page.getByRole('button', { name: 'Nhận tin mới', exact: true });
  await page.getByRole('button', { name: 'Nạp tin trao đổi' }).click();
  await expect.poll(gap).toBeLessThanOrEqual(1);

  await scroller.hover();
  await page.mouse.wheel(0, -140);
  await expect(latest).toBeVisible();
  const oldPosition = await scroller.evaluate(el => el.scrollTop);
  expect(await gap()).toBeGreaterThan(100);

  await receive.click();
  await expect(page.getByText('Tin trao đổi 25 từ Bé Gạo.', { exact: true })).toHaveCount(1);
  await expect.poll(async () => Math.abs(await scroller.evaluate(el => el.scrollTop) - oldPosition)).toBeLessThanOrEqual(1);
  await expect(latest).toBeVisible();

  await latest.click();
  await expect.poll(gap).toBeLessThanOrEqual(1);
  await expect(latest).toHaveCount(0);
  await receive.click();
  await expect(page.getByText('Tin trao đổi 26 từ Bé Gạo.', { exact: true })).toBeVisible();
  await expect.poll(gap).toBeLessThanOrEqual(1);
});
