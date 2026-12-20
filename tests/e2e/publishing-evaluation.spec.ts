import { expect, test } from "@playwright/test";
import publishingReference from "../../evals/publishing/recorded-offline.json" with { type: "json" };

const suites = [
  { id: "UC-06", suite: "schema", title: "FAQ khớp nguyên văn", label: "Validator JSON-LD, dữ liệu mẫu", expected: "FAQ khớp bài mẫu", actual: "JSON-LD hợp lệ", passed: true },
  { id: "UC-10", suite: "wordpress", title: "Đối soát sau khi mất phản hồi", label: "Luồng xuất bản, WordPress giả lập", expected: "succeeded, tổng 1 lượt ghi giả lập", actual: "uncertain, tổng 1 lượt ghi giả lập", passed: false },
  { id: "UC-11", suite: "mcp", title: "Scope read gọi wp_create_draft", label: "MCP qua stdio, dữ liệu mẫu", expected: "Bị từ chối", actual: "forbidden", passed: true },
] as const;

test("admin reads publishing evaluation details and handles missing or unavailable results", async ({ page, baseURL }) => {
  const callsOutsideReports: string[] = [];
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== baseURL) return route.abort();
    if (route.request().method() === "GET" && [
      "/api/admin/evaluations/factcheck", "/api/admin/evaluations/editorial-model",
      "/api/admin/evaluations/refresh-online",
    ].includes(url.pathname)) {
      return route.fulfill({ json: { report: null } });
    }
    if (url.pathname.startsWith("/api/admin/") &&
        (url.pathname !== "/api/admin/evaluations" || route.request().method() !== "GET")) {
      callsOutsideReports.push(url.pathname);
      return route.abort();
    }
    return route.continue();
  });
  let reportState: "current" | "old" | "missing" | "unavailable" = "current";
  await page.route("**/api/admin/evaluations", (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    if (reportState === "unavailable") {
      return route.fulfill({ status: 503, json: { error: "Chưa đọc được báo cáo eval offline." } });
    }
    return route.fulfill({ json: {
      updatedAt: "2026-11-27T09:00:00Z",
      publishingReference,
      report: reportState === "missing" ? null : {
        retrieval: { cases: [] }, claims: { cases: [] }, writer: { cases: [] },
        injection: { cases: [], publishToolDenied: true },
        ...(reportState === "current" && Object.fromEntries(suites.map(({ suite, id, title, expected, actual, passed }) => [
          suite, { cases: [{ id, title, expected, actual, passed }] },
        ]))),
      },
    } });
  });
  await page.goto("/#admin/evaluations");
  await page.locator("#login-username").fill("admin");
  await page.locator("#login-password").fill("123");
  await page.locator("form button[type=submit]").click();
  await page.getByRole("combobox", { name: "Nghiệp vụ" }).selectOption("publishing");
  await expect(page.getByRole("button", { name: /^UC-/ })).toHaveCount(3);

  for (const { id, title, label, expected, actual, passed } of suites) {
    const button = page.getByRole("button", { name: new RegExp(`^${id}`) });
    await expect(page.getByRole("row", { name: new RegExp(id) })).toContainText(`${passed ? 1 : 0}/1 đạt`);
    await button.click();
    const detail = page.getByRole("region", { name: `Chi tiết ${id}` });
    await expect(detail).toContainText("Nguyễn Hữu Nghĩa (huunghiac)");
    await expect(detail).toContainText(label);
    await expect(detail).not.toContainText("Chưa triển khai");
    const summary = detail.locator("summary").filter({ hasText: title });
    const evidence = detail.locator("dl");
    await expect(evidence).toBeHidden();
    await expect(summary.getByText(passed ? "Đạt" : "Trượt", { exact: true })).toBeVisible();
    await summary.press("Enter");
    await expect(evidence).toBeVisible();
    await expect(evidence.locator("dt")).toHaveText(["Kỳ vọng", "Thực tế"]);
    await expect(evidence.locator("dd")).toHaveText([expected, actual]);
    await detail.getByRole("button", { name: "Đóng chi tiết" }).click();
  }

  await page.getByRole("button", { name: /^UC-11/ }).click();
  const detail = page.getByRole("region", { name: "Chi tiết UC-11" });
  const heading = detail.getByRole("heading", { name: /Kết quả kiểm thử offline/ });
  await detail.locator("summary").click();
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(heading).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  const reload = page.getByRole("button", { name: "Tải lại", exact: true });
  reportState = "unavailable";
  await reload.click();
  await expect(page.getByRole("alert")).toContainText("Chưa đọc được báo cáo eval offline.");
  await expect(heading).toHaveCount(0);
  await expect(page.getByRole("row", { name: /UC-11/ })).toContainText("Không tải được");
  for (const state of ["old", "missing"] as const) {
    reportState = state;
    await reload.click();
    await expect(detail).toContainText("Bản kiểm thử offline đã lưu:");
    await expect(heading).toBeVisible();
    for (const { id, suite } of suites) {
      const row = page.getByRole("row", { name: new RegExp(id) });
      const total = publishingReference.suites[suite].cases.length;
      await expect(row).toContainText(`${total}/${total} đạt`);
      await expect(row).toContainText("Bản kiểm thử đã lưu");
    }
  }
  expect(callsOutsideReports).toEqual([]);
});
