import { test, expect } from "@playwright/test";

test('AI refreshes a selected part and waits for acceptance', async ({ page, browser }) => {
  test.skip(process.env.E2E_REFRESH_AI !== '1', 'Requires the explicit offline AI fixture');
  await page.request.post('/api/auth/login', { data: { username: 'user', password: '123' } });
  const before = await (await page.request.get('/api/articles/a4')).json();
  await page.goto('/#articles/a4');
  await page.getByRole('button', { name: 'Làm mới bài', exact: true }).click();
  await page.getByLabel('Phạm vi làm mới').selectOption('selected');
  await page.getByRole('checkbox', { name: 'Tiêu đề', exact: true }).check();
  await page.getByLabel('Yêu cầu cập nhật').fill('Diễn đạt lại tiêu đề cho người mới.');
  await page.getByRole('button', { name: 'Tạo bản làm mới bằng AI' }).click();
  const panel = page.getByRole('region', { name: 'Đề xuất làm mới bài cũ' });
  await expect(panel).toContainText('1 thay đổi');
  await panel.locator('summary').click();
  await expect(panel.locator('ins')).toHaveText('Nội dung được cập nhật theo tài liệu đã lưu.');
  expect((await (await page.request.get('/api/articles/a4')).json()).contentHash).toBe(before.contentHash);
  const reviewer = await browser.newContext({ baseURL: new URL(page.url()).origin });
  try {
    await reviewer.request.post('/api/auth/login', { data: { username: 'user2', password: '123' } });
    const reviewPage = await reviewer.newPage();
    await reviewPage.goto('/#articles/a4');
    await reviewPage.getByRole('button', { name: 'Duyệt áp dụng' }).click();
    await expect(reviewPage.getByRole('region', { name: 'Đề xuất làm mới bài cũ' })).toHaveCount(0);
    const after = await (await reviewer.request.get('/api/articles/a4')).json();
    expect(after.title).toBe('Nội dung được cập nhật theo tài liệu đã lưu.');
    expect(after.content).toEqual(before.content);
    expect(after.status).toBe('review');
  } finally { await reviewer.close(); }
});

test("writer stages four edits and reviewer can inspect and approve all four", async ({ page, browser }) => {
  const endpoint = "/api/articles/a3";
  await page.request.post("/api/auth/login", { data: { username: "user", password: "123" } });
  const before = await (await page.request.get(endpoint)).json();
  const analysis = await page.request.post(endpoint + "/refresh", { data: {
    targetPrompts: [{ id: "new", text: "Câu hỏi mới cho bản kiểm thử UC-08" }],
  } });
  expect(analysis.ok()).toBeTruthy();
  await page.goto("/#articles/a3");
  const panel = page.getByRole("region", { name: "Đề xuất làm mới bài cũ" });
  await panel.getByText("Soạn bản viết lại").click();
  const paths = ["title", "excerpt", "content.0.heading", "content.0.paragraphs.0"];
  const labels = ['Tiêu đề', 'Mở bài', 'Đề mục 1', `Đoạn 1 · ${before.content[0].heading}`];
  for (const [index, path] of paths.entries()) {
    await panel.getByRole("textbox", { name: labels[index], exact: true }).fill("Nội dung kiểm thử " + path);
  }
  await panel.getByLabel("Lý do sửa").fill("Cập nhật theo yêu cầu mới");
  await panel.getByRole("button", { name: "Gửi bản sửa để duyệt" }).click();
  await expect(panel.getByText(/4 thay đổi/)).toBeVisible();
  expect((await (await page.request.get(endpoint)).json()).contentHash).toBe(before.contentHash);

  const reviewer = await browser.newContext({ baseURL: new URL(page.url()).origin });
  try {
    await reviewer.request.post("/api/auth/login", { data: { username: "user2", password: "123" } });
    const reviewPage = await reviewer.newPage();
    await reviewPage.goto("/#articles/a3");
    const diff = reviewPage.getByRole("region", { name: "Đề xuất làm mới bài cũ" });
    await diff.locator("summary").filter({ hasText: `Đoạn 1 · ${before.content[0].heading}` }).click();
    await expect(diff.locator("ins").last()).toHaveText("Nội dung kiểm thử content.0.paragraphs.0");
    await diff.getByRole("button", { name: "Duyệt áp dụng" }).click();
    await expect(diff).toHaveCount(0);
    const after = await (await reviewer.request.get(endpoint)).json();
    expect(after.status).toBe("review");
    expect(after.content[0].paragraphs[0]).toBe("Nội dung kiểm thử content.0.paragraphs.0");
  } finally {
    await reviewer.close();
  }
});
