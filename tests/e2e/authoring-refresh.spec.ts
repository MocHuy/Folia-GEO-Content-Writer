import { test, expect } from "@playwright/test";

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
  for (const path of paths) {
    await panel.getByRole("textbox", { name: path, exact: true }).fill("Nội dung kiểm thử " + path);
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
    await diff.locator("summary").filter({ hasText: "content.0.paragraphs.0" }).click();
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
