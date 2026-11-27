import { expect, test } from "@playwright/test";
import type { Workspace } from "../../src/types";

const failures = [
  ["timeout_read", "Viết bài: Hết thời gian chờ phản hồi từ dịch vụ AI."],
  ["timeout_connect", "Viết bài: Hết thời gian chờ thiết lập kết nối tới dịch vụ AI."],
  ["connection", "Viết bài: Kết nối tới dịch vụ AI bị lỗi. Kiểm tra mạng và địa chỉ dịch vụ."],
] as const;

for (const [code, message] of failures) {
  test(`article workflow shows ${code} separately`, async ({ page }) => {
    const login = await page.request.post("/api/auth/login", {
      data: { username: "user", password: "123" },
    });
    expect(login.ok()).toBeTruthy();
    await page.route("**/api/workspace", async (route) => {
      const response = await route.fetch();
      expect(response.ok()).toBeTruthy();
      const workspace: Workspace = await response.json();
      const article = workspace.articles.find((item) => item.id === "a4");
      expect(article).toBeDefined();
      await route.fulfill({ response, json: {
        ...workspace,
        articles: workspace.articles.map((item) => item.id === "a4" ? {
          ...item, engine: "ai", status: "failed", stageIndex: 0,
          lastError: message, lastFailure: { stage: "writer", code, httpStatus: null },
        } : item),
      } });
    });

    await page.goto("/#articles/a4");
    const workflow = page.getByRole("region", { name: "Tiến độ tạo bài" });
    const alert = workflow.getByRole("alert");
    await expect(alert).toHaveCount(1);
    await expect(alert).toContainText(message);
    await expect(alert).toContainText("Mã lỗi:");
    await expect(alert.locator("code")).toHaveText(code);
  });
}
