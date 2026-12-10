import { expect, test } from "@playwright/test";
import type { Workspace } from "../../src/types";

test("article workflow leaves the active quote in the detailed activity panel", async ({ page }) => {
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
  await expect(activity.locator("q").filter({ hasText: subject })).toBeVisible();
});
