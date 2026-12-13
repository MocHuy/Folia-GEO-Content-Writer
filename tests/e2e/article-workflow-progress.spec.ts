import { expect, test } from "@playwright/test";
import type { Workspace } from "../../src/types";

test("article workflow leaves the active quote in the detailed activity panel", async ({ page }, testInfo) => {
  const message = "Đang đọc bản thảo để tìm các khẳng định cần xác minh.";
  const subject = "Rót nước nóng cho ngập hoa.";
  const login = await page.request.post("/api/auth/login", {
    data: { username: "user", password: "123" },
  });
  expect(login.ok()).toBeTruthy();
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    expect(response.ok()).toBeTruthy();
    const workspace: Workspace = await response.json();
    await route.fulfill({ response, json: {
      ...workspace,
      articles: workspace.articles.map((article) => article.id === "a4" ? {
        ...article, engine: "ai", status: "checking", stageIndex: 1, progress: 65,
        activeActivity: { node: "claim-extraction", message, subject, at: article.updatedAt },
        activityId: article.activityId || "active-fixture-run",
      } : article),
    } });
  });

  await page.goto("/#articles/a4");
  const workflow = page.getByRole("region", { name: "Tiến độ tạo bài" });
  await expect(workflow.getByRole("status")).toHaveCount(0);
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  await workflow.locator('[data-agent="check"]').hover();
  await expect(page.getByRole("tooltip")).toContainText(message);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  const activity = page.getByRole("complementary", { name: "Quá trình làm bài" });
  const quote = activity.locator("q").filter({ hasText: subject });
  await activity.locator("details:not([open])").filter({ has: page.locator("q").filter({ hasText: subject }) }).last().locator("summary").first().click();
  await expect(quote).toBeVisible();

  // On a phone the same progress and discussion move out of the document flow.
  await page.setViewportSize({ width: 393, height: 852 });
  const tools = page.getByRole("button", { name: "Tiến độ và trao đổi", exact: true });
  const drawer = page.getByRole("dialog", { name: "Tiến độ và trao đổi", exact: true });
  await expect(tools).toHaveAttribute("aria-expanded", "false");
  await expect(workflow).toHaveCount(0);
  await expect(activity).toHaveCount(0);
  await tools.click();
  await expect(drawer).toBeVisible();
  await expect(drawer.getByRole("region", { name: "Tiến độ tạo bài" })).toBeVisible();
  await expect(drawer.getByRole("button", { name: "Theo dõi con trỏ" })).toHaveAttribute("aria-pressed", "true");
  await expect(drawer.getByRole("tab", { name: "Trao đổi" })).toHaveAttribute("aria-selected", "true");
  await expect(drawer.getByRole("tab", { name: "Nguồn" })).toBeVisible();
  await expect(drawer.getByRole("button", { name: "Đóng tiến độ và trao đổi" })).toBeFocused();
  await expect.poll(async () => {
    const box = await drawer.boundingBox();
    return Math.round(box!.x + box!.width);
  }).toBe(393);
  const history = drawer.getByRole("button", { name: "Lịch sử", exact: true });
  const historyHeading = drawer.getByRole("heading", { name: "Soạn và rà soát bản thảo", exact: true });
  await expect(historyHeading).toBeVisible();
  const historyBox = (await history.boundingBox())!;
  const headingBox = (await historyHeading.boundingBox())!;
  expect(historyBox.x).toBeGreaterThan(headingBox.x + headingBox.width);
  expect(Math.abs(historyBox.y + historyBox.height / 2 - headingBox.y - headingBox.height / 2)).toBeLessThan(2);
  await history.click();
  const historyDialog = page.getByRole("dialog", { name: "Lịch sử bài viết" });
  await expect(historyDialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(historyDialog).toHaveCount(0);
  await expect(history).toBeFocused();
  await page.screenshot({ path: testInfo.outputPath("article-tools-drawer-mobile.png") });
  await drawer.getByRole("tab", { name: /^Nguồn/ }).click();
  await expect(drawer.getByRole("tabpanel", { name: /^Nguồn/ })).toBeVisible();
  await drawer.getByRole("tab", { name: "Trao đổi" }).click();
  await page.keyboard.press("Escape");
  await expect(drawer).toHaveCount(0);
  await expect(tools).toBeFocused();
  await tools.click();
  await drawer.getByRole("button", { name: "Theo dõi con trỏ" }).click();
  await expect(drawer.getByRole("button", { name: "Theo dõi con trỏ" })).toHaveAttribute("aria-pressed", "false");
  await page.locator(".article-tools-backdrop").click({ position: { x: 3, y: 100 } });
  await expect(drawer).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(393);
});

test("failed article retries on the web without asking for a research source", async ({ page }, testInfo) => {
  const login = await page.request.post("/api/auth/login", {
    data: { username: "user", password: "123" },
  });
  expect(login.ok()).toBeTruthy();
  let restarted = false;
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace: Workspace = await response.json();
    await route.fulfill({ response, json: {
      ...workspace,
      ai: { ...workspace.ai, configured: true },
      research: { ...workspace.research, configured: true },
      articles: workspace.articles.map((article) => article.id === "a4" ? {
        ...article, title: "Mẹ nên quan sát và cảm nhận thế nào để biết độ mịn và độ dày của khăn giấy trước khi dùng cho bé?",
        engine: "ai", researchMode: "library", status: restarted ? "researching" : "failed",
        stageIndex: 0, content: [], lastFailure: { stage: "research", code: "connection" },
      } : article),
    } });
  });
  await page.route("**/api/articles/a4/run", async (route) => {
    expect(route.request().postDataJSON()).toEqual({ researchMode: "web" });
    restarted = true;
    await route.fulfill({ json: {} });
  });

  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto("/#articles/a4");
  const heading = page.locator(".article-desk-heading");
  const entry = heading.getByRole("button", { name: "Tiến độ và trao đổi" });
  const back = heading.getByRole("button", { name: "Về danh sách bài viết" });
  await expect(entry).toBeVisible();
  expect((await entry.boundingBox())!.x).toBeGreaterThan((await back.boundingBox())!.x + (await back.boundingBox())!.width);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
  await page.setViewportSize({ width: 393, height: 852 });
  await expect(page.getByRole("combobox", { name: "Nguồn nghiên cứu" })).toHaveCount(0);
  await expect(page.getByText("Chuẩn bị bản thảo", { exact: true })).toHaveCount(0);
  const retry = page.getByRole("button", { name: "Chạy lại", exact: true });
  await expect(retry).toBeEnabled();
  await page.screenshot({ path: testInfo.outputPath("article-retry-mobile.png") });
  await retry.click();
  await expect.poll(() => restarted).toBeTruthy();
  await expect(retry).toHaveCount(0);
  await page.unrouteAll({ behavior: "wait" });
});
