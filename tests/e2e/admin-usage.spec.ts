import { expect, test } from "@playwright/test";
import { mockUsage } from "./admin-usage-fixture";

for (const width of [1280, 390]) {
  test.describe(`AI usage at ${width}px`, () => {
    test.use({ viewport: { width, height: width === 1280 ? 900 : 844 }, timezoneId: "Asia/Ho_Chi_Minh" });
    test("dashboard and log use offline fixtures", async ({ page }) => {
      await mockUsage(page);
      await page.goto("/#admin/users");
      await page.locator("#login-username").fill("admin");
      await page.locator("#login-password").fill("123");
      await page.locator("form button[type=submit]").click();
      await page.getByRole("button", { name: "Sử dụng AI", exact: true }).click();
      await expect(page).toHaveURL(/#admin\/usage$/);
      await expect(page.getByRole("img", { name: "Lượt gọi theo giờ" })).toBeVisible();
      await expect(page.getByRole("img", { name: "Token theo giờ" })).toBeVisible();
      await expect(page.getByRole("heading", { name: "Phân bố theo giờ trong ngày" })).toHaveCount(0);
      await expect(page.getByRole("heading", { name: "Theo model" })).toBeVisible();
      await expect(page.getByRole("table", { name: "Lượt gọi gần đây" }).locator("tbody tr")).toHaveCount(8);
      await expect(page.getByText("61 lần gửi, gồm thử lại", { exact: false })).toBeVisible();
      await expect(page.getByText("12,96%")).toBeVisible();
      const refreshed = page.waitForResponse((response) => response.url().includes("/api/admin/usage?"));
      await page.getByRole("button", { name: "Tải lại" }).click();
      expect((await refreshed).status()).toBe(200);

      const chart = page.getByRole("region", { name: "Token theo giờ" });
      const chartData = chart.getByText("Xem số liệu: Token theo giờ", { exact: true });
      await chartData.click();
      await expect(chart.getByRole("table").getByText("Chưa có", { exact: true }).first()).toBeVisible();
      await chartData.click();
      await page.getByRole("button", { name: "7 ngày" }).click();
      await expect(page.getByRole("img", { name: "Lượt gọi theo ngày" })).toBeVisible();
      await expect(page.getByRole("img", { name: "Phân bố theo giờ trong ngày" })).toBeVisible();
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await page.screenshot({ path: `.local/test-artifacts/admin-ai-usage-dashboard-${width}.png`, fullPage: true });

      await page.getByRole("link", { name: "Nhật ký lượt gọi", exact: true }).click();
      await expect(page).toHaveURL(/#admin\/usage\/nhat-ky$/);
      await expect(page.getByRole("button", { name: "Sử dụng AI", exact: true })).toHaveAttribute("aria-current", "page");
      await expect(page.getByRole("navigation", { name: "Đường dẫn điều hướng" }).getByText("Nhật ký lượt gọi")).toBeVisible();
      await expect(page.getByRole("button", { name: "7 ngày" })).toHaveAttribute("aria-pressed", "true");
      const log = page.getByRole("table", { name: "Nhật ký lượt gọi" });
      await expect(log.getByRole("columnheader")).toHaveCount(7);
      await expect(log.locator("tbody tr")).toHaveCount(50);
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await page.screenshot({ path: `.local/test-artifacts/admin-ai-usage-log-${width}.png` });
      await page.getByRole("button", { name: "Xem thêm" }).click();
      await expect(log.locator("tbody tr")).toHaveCount(55);
      await expect(page.getByRole("button", { name: "Xem thêm" })).toHaveCount(0);

      const status = page.getByRole("combobox", { name: "Trạng thái" });
      await status.selectOption("error");
      await expect(log.locator("tbody tr")).toHaveCount(7);
      await expect(log.getByText("HTTP 429").first()).toBeVisible();
      await expect(log.getByText("2 lần gửi").first()).toBeVisible();
      const search = page.getByRole("searchbox");
      await search.fill("PROVIDER_HTTP");
      const searched = page.waitForResponse((response) => new URL(response.url()).searchParams.get("q") === "PROVIDER_HTTP");
      await search.press("Enter");
      await searched;
      await expect(log.locator("tbody tr")).toHaveCount(7);
      await status.selectOption("blocked");
      await expect(page.getByText("Không có lượt gọi khớp bộ lọc.")).toBeVisible();
      await search.clear();
      await expect(log.locator("tbody tr")).toHaveCount(1);
      await expect(log.getByText("context_length_exceeded")).toBeVisible();
      await status.selectOption("success");
      await expect(log.locator("tbody tr")).toHaveCount(47);
      await page.getByRole("link", { name: "Tổng quan" }).click();
      await expect(page).toHaveURL(/#admin\/usage$/);
      await expect(page.getByRole("img", { name: "Lượt gọi theo ngày" })).toBeVisible();
      await page.getByRole("button", { name: "30 ngày" }).click();
      await expect(page.getByText("Chưa ghi nhận lượt gọi model trong khoảng này.").first()).toBeVisible();
      await expect(page.getByRole("heading", { name: "Theo model" })).toHaveCount(0);
    });
  });
}
