import { expect, test } from "@playwright/test";

test("admin runs one sample and can inspect actual and expected annotations", async ({ page }) => {
  const title = "Chọn kệ màn hình";
  const nextTitle = "Dùng giá đỡ trên bàn làm việc";
  const expectedExcerpt = "Đoạn đầu chưa trả lời thẳng câu hỏi.";
  const phrase = "Nhận định chưa có bằng chứng";
  const actualExcerpt = "Đoạn sau có câu: " + phrase + ".";
  const passedExcerpt = "Bạn có thể cân nhắc loại kệ vừa với chiều ngang của bàn.";
  const lastExcerpt = "Cuối bài, hãy thử đặt màn hình lên kệ và kiểm tra độ chắc.";
  const draft = {
    title, excerpt: "Chọn kệ dựa vào kích thước của chân màn hình.", metaDescription: "Mô tả cách chọn kệ.", keyword: "chọn kệ",
    content: [{ heading: "Đo kích thước trước khi chọn", level: 2, paragraphs: [
      expectedExcerpt, actualExcerpt, passedExcerpt, ...Array(14).fill(passedExcerpt), lastExcerpt,
    ] }],
    targetPrompts: [],
  };
  const expectedFindings = [{ ruleId: "geo-direct-answer", method: "llm", location: "content.0.paragraphs.0",
    reason: "Đây là vị trí được gán trong bộ mẫu." }];
  let runs = 0;
  let polls = 0;
  let suiteStarted = false;
  let suitePolls = 0;

  await page.route("**/api/admin/evaluations/editorial-cases", (route) => route.fulfill({
    json: [{ id: "uc05-05", title }, { id: "uc05-06", title: nextTitle }],
  }));
  await page.route("**/api/admin/evaluations/editorial-cases/uc05-06", (route) => route.fulfill({
    json: { article: { ...draft, title: nextTitle }, expectedVerdict: "pass", expectedFindings: [], review: null,
      progress: null, unavailable: null, error: null },
  }));
  await page.route("**/api/admin/evaluations/editorial-model", (route) => {
    if (route.request().method() === "POST") {
      suiteStarted = true;
      return route.fulfill({ status: 202, json: { started: true } });
    }
    if (!suiteStarted) return route.fulfill({ json: { unavailable: null, progress: null, report: null } });
    if (suitePolls++ === 0) return route.fulfill({ json: { progress: { completed: 0, total: 11 }, report: null } });
    return route.fulfill({ json: { progress: null, report: {
      runId: "test-suite", finishedAt: "2026-11-24T10:00:00Z", model: "Model giả lập", providerCalls: 11,
      labelStatus: "proposed-for-team-review", error: null, total: 11, cases: [],
      agreement: { matched: 56, total: 66 }, detected: { matched: 5, total: 8 },
    } } });
  });
  await page.route("**/api/admin/evaluations/editorial-cases/uc05-05", (route) => {
    if (route.request().method() === "POST") {
      runs += 1;
      return route.fulfill({ status: 202, json: { started: true } });
    }
    const pending = runs > 0 && polls++ === 0;
    return route.fulfill({ json: {
      article: draft, expectedVerdict: "revise", expectedFindings, unavailable: null, error: null,
      progress: pending ? { completed: 0, total: 1, caseId: "uc05-05" } : null,
      review: runs && !pending ? {
        source: "single", score: 76, verdict: "revise", model: "Model giả lập", finishedAt: "2026-11-24T10:00:00Z",
        findings: [{ ruleId: "geo-direct-answer", method: "llm", location: "content.0.paragraphs.1",
          message: "Cần sửa “" + phrase + "”.", suggestion: "Đưa câu trả lời lên đầu." }],
        checks: [{ ruleId: "brand-voice", passed: true, location: "content.0.paragraphs.2", message: "Giọng văn nhất quán." }],
        passedRules: [{ ruleId: "seo-meta", locations: ["metaDescription"] }], error: null,
      } : null,
    } });
  });

  await page.goto("/#admin/evaluations/UC-05/bai/uc05-05");
  await page.locator("#login-username").fill("admin");
  await page.locator("#login-password").fill("123");
  await page.locator("form button[type=submit]").click();
  await expect(page.getByRole("heading", { name: title, level: 1 })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Bài mẫu" })).toHaveValue("uc05-05");
  const expectedMark = page.getByRole("button", { name: expectedExcerpt });
  await expect(expectedMark).toHaveAttribute("data-source", "expected");
  await page.getByRole("button", { name: "Chấm bài này với Bé Cám" }).click();
  await expect(page.getByRole("status")).toContainText("Bé Cám đang chấm");
  const actualMark = page.getByRole("button", { name: actualExcerpt });
  await expect(actualMark).toHaveAttribute("data-source", "found");
  await expect(actualMark.locator("mark")).toHaveText(phrase);
  expect(runs).toBe(1);

  const sidebar = page.getByRole("complementary", { name: "Nhận xét theo vị trí" });
  await expect(sidebar.getByRole("combobox", { name: "Bài mẫu" })).toBeVisible();
  await expectedMark.click();
  await expect(sidebar.locator("#uc05-annotation-detail")).toContainText("Vị trí kỳ vọng");
  await actualMark.click();
  await expect(sidebar.locator("#uc05-annotation-detail")).toContainText("Lệch vị trí");
  await expect(sidebar.locator("#uc05-annotation-detail")).toContainText("Đưa câu trả lời lên đầu.");
  await expect(sidebar.getByRole("button", { name: /Đoạn mở H2.*Lệch vị trí/ })).toHaveAttribute("aria-pressed", "true");
  const passedMark = page.getByRole("button", { name: passedExcerpt });
  await expect(passedMark).toHaveAttribute("data-source", "passed");
  await passedMark.click();
  await expect(sidebar.locator("#uc05-annotation-detail")).toContainText("Giọng văn nhất quán.");
  await page.getByRole("button", { name: draft.metaDescription }).click();
  await expect(sidebar.locator("#uc05-annotation-detail")).toContainText("Độ dài mô tả tìm kiếm");
  await expect(sidebar.locator("#uc05-annotation-detail")).toContainText("Luật tự động · Đạt");
  const article = await page.getByRole("article").boundingBox();
  const notes = await sidebar.boundingBox();
  expect(notes!.x).toBeGreaterThan(article!.x + article!.width);

  await sidebar.getByText("Chấm cả bộ bài mẫu", { exact: true }).click();
  await sidebar.getByRole("button", { name: "Chấm cả bộ với Bé Cám" }).click();
  await expect(sidebar.getByText("Đã chấm 0/11 bài.")).toBeVisible();
  await expect(sidebar.getByText("56/66")).toBeVisible();
  await page.getByText(lastExcerpt, { exact: true }).scrollIntoViewIfNeeded();
  await expect(sidebar.getByRole("combobox", { name: "Bài mẫu" })).toBeInViewport();
  await sidebar.getByRole("button", { name: "Bài mẫu tiếp theo" }).click();
  await expect(page.getByRole("heading", { name: nextTitle, level: 1 })).toBeVisible();
  await expect(sidebar.getByRole("combobox", { name: "Bài mẫu" })).toHaveValue("uc05-06");

  await page.setViewportSize({ width: 390, height: 820 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
