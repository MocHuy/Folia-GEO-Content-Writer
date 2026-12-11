import { expect, test } from "@playwright/test";

test("UC08 shows recorded offline results and handles an older report", async ({ page }) => {
  let includeRefresh = true;
  await page.route("**/api/admin/evaluations", (route) => route.fulfill({ json: {
    updatedAt: "2026-12-11T03:00:00Z",
    report: {
      retrieval: { cases: [] }, claims: { cases: [] }, writer: { cases: [] },
      injection: { cases: [], publishToolDenied: true },
      ...(includeRefresh ? { refresh: { mode: "offline-fixture-contracts", providerCalls: 0, cases: [
        { id: "uc08-selected", title: "Phần được chọn", expected: "Đúng phạm vi", actual: "Đúng phạm vi", passed: true },
        { id: "uc08-conflict", title: "Xung đột", expected: "Chặn ghi đè", actual: "Không chặn", passed: false },
      ] } } : {}),
    },
  } }));
  await page.goto("/#admin/evaluations");
  await page.locator("#login-username").fill("admin");
  await page.locator("#login-password").fill("123");
  await page.locator("form button[type=submit]").click();
  await page.getByRole("combobox", { name: "Nghiệp vụ" }).selectOption("authoring");
  await expect(page.getByRole("row", { name: /UC-08/ })).toContainText("1/2 đạt");
  await page.getByRole("button", { name: /^UC-08/ }).click();
  const detail = page.getByRole("region", { name: "Chi tiết UC-08" });
  await expect(detail).toContainText("0 lượt gọi dịch vụ AI");
  await expect(detail.getByRole("row", { name: /uc08-conflict/ })).toContainText("Trượt");
  await expect(detail).toContainText("Chưa đo chất lượng AI thật");
  includeRefresh = false;
  await page.getByRole("button", { name: "Tải lại", exact: true }).click();
  await expect(detail).toContainText("Chạy npm run eval rồi tải lại");
  await expect(detail.getByRole("table")).toHaveCount(0);
  await expect(page.getByRole("row", { name: /UC-08/ })).not.toContainText("1/2 đạt");
});
