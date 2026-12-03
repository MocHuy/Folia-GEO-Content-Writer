import { expect, test } from "@playwright/test";
import type { OutlinePlan, Section, Workspace } from "../../src/types";

const headings = [
  "Cách pha ca cao sữa tại nhà không bị vón cục",
  "Nguyên liệu và định lượng cho một ly",
  "Các bước khuấy bột ca cao với một ít sữa",
  "Bảng lựa chọn nguyên liệu cơ bản",
  "Câu hỏi thường gặp",
  "Tại sao bột ca cao dễ vón cục khi pha?",
  "Có cần dùng nước nóng khi pha ca cao sữa không?",
  "Làm sao để khuấy bột ca cao mịn hơn?",
];
const sections: Section[] = headings.map((heading, index) => ({
  id: `toc-${index}`,
  heading,
  level: index >= 5 ? 3 : 2,
  paragraphs: Array.from({ length: 4 }, () =>
    "Đoạn văn mẫu để kiểm tra điều hướng. Tiêu đề dài vẫn phải đọc được khi mục lục nằm trong cột hẹp.",
  ),
}));
const outline: OutlinePlan = {
  title: headings[0],
  meta_description: "Bản thảo mẫu kiểm tra mục lục bài viết.",
  primary_keyword: "ca cao sữa",
  secondary_keywords: [],
  target_prompts: [],
  sections: sections.map((section, index) => ({
    id: `toc-${index}`,
    heading: section.heading,
    level: section.level ?? 2,
    answer_first: section.paragraphs[0],
    points: [],
    format: "paragraph",
    needs_citation: false,
    target_prompt_ids: [],
  })),
  faq: [],
};

test.beforeEach(async ({ page }) => {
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
        ...article, title: headings[0], engine: "ai", status: "review", stageIndex: 3,
        content: sections, outline, claims: [],
      } : article),
    } });
  });
});

test("article contents align long headings and follow the reading position", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#articles/a4");
  const toc = page.getByRole("navigation", { name: "Mục lục bài viết" });
  await expect(toc).toBeVisible();
  await expect(toc.locator("ol > li")).toHaveCount(5);
  await expect(toc.locator("ol > li").last().locator("ul > li")).toHaveCount(3);
  await expect(toc.locator(".article-rail-toc-number")).toHaveText(["01", "02", "03", "04", "05"]);
  const first = toc.getByRole("button", { name: headings[0], exact: true });
  expect(await first.evaluate((element) => {
    const [number, label] = Array.from(element.children, (child) => child.getBoundingClientRect());
    return getComputedStyle(element).textAlign === "start" && number.right <= label.left &&
      Math.abs(number.top - label.top) <= 2 && label.height > 18 &&
      element.closest("nav")!.getBoundingClientRect().width <= 225;
  })).toBe(true);

  const sectionButton = toc.getByRole("button", { name: headings[5], exact: true });
  await sectionButton.focus();
  await page.keyboard.press("Enter");
  const target = page.getByRole("heading", { name: headings[5], exact: true, level: 3 });
  await expect(target).toBeFocused();
  await expect(target).toBeInViewport();
  await expect(sectionButton).toHaveAttribute("aria-current", "location");
  await toc.screenshot({ path: testInfo.outputPath("article-toc-desktop.png"), animations: "disabled" });

  const previousHeading = page.getByRole("heading", { name: headings[2], exact: true, level: 2 });
  await previousHeading.evaluate((element) => element.scrollIntoView({ block: "start" }));
  await expect(toc.getByRole("button", { name: headings[2], exact: true })).toHaveAttribute("aria-current", "location");
  await expect(toc.locator('[aria-current="location"]')).toHaveCount(1);
});

test("article contents fit mobile and still open the outline", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#articles/a4");
  const toc = page.getByRole("navigation", { name: "Mục lục bài viết" });
  await expect(toc).toBeVisible();
  const row = toc.getByRole("button", { name: headings[0], exact: true });
  expect((await row.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await toc.screenshot({ path: testInfo.outputPath("article-toc-mobile.png"), animations: "disabled" });
  await toc.getByRole("button", { name: "Dàn ý", exact: true }).click();
  const outlineDialog = page.getByRole("dialog", { name: "Dàn ý của Bé Mè" });
  await expect(outlineDialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(outlineDialog).not.toBeVisible();

  const last = toc.getByRole("button", { name: headings[7], exact: true });
  await last.click();
  const target = page.getByRole("heading", { name: headings[7], exact: true, level: 3 });
  await expect(target).toBeFocused();
  await expect(target).toBeInViewport();
  await expect(last).toHaveAttribute("aria-current", "location");
});
