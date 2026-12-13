import { expect, test, type Page } from "@playwright/test";

const questions = [
  "Điện thoại XPERIA bền bỉ và chống va đập thế nào?",
  "Điện thoại giúp quản lý lịch hẹn và CRM như thế nào?",
  "Tai nghe văn phòng hỗ trợ ANC và ENC như thế nào?",
];
const prompts = Array.from({ length: 30 }, (_, index) => ({
  id: `p${index + 1}`,
  text: questions[index] ?? `Câu hỏi kiểm thử thứ ${index + 1} về Sony?`,
  topic: "Sản phẩm Sony",
  intent: "informational",
}));

test.beforeEach(async ({ page }) => {
  await page.request.post("/api/auth/login", { data: { username: "user", password: "123" } });
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace = await response.json();
    await route.fulfill({ response, json: { ...workspace,
      ai: { ...workspace.ai, configured: true },
      research: { ...workspace.research, configured: true },
    } });
  });
  await page.route("**/api/b04/inputs", (route) => route.fulfill({ json: [
    { origin: "provider", prompt_set: { topics: ["Sản phẩm Sony"], prompts } },
  ] }));
  // The 30-question gate counts only sets that passed B04.
  await page.route("**/api/b04/runs", (route) => route.fulfill({ json: [
    { status: "passed", input: { origin: "provider" }, result: { prompt_set: { topics: ["Sản phẩm Sony"], prompts } } },
  ] }));
  await page.route("**/api/articles", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 400, json: { error: "Đã nhận payload kiểm thử ngoại tuyến." } })
    : route.continue());
  await page.goto("/#articles/new");
  await expect(page.getByLabel("Chủ đề bài viết", { exact: true })).toBeEnabled();
});

test.afterEach(async ({ page }) => {
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

async function submit(page: Page) {
  const pending = page.waitForRequest((request) => new URL(request.url()).pathname === "/api/articles" && request.method() === "POST");
  await page.getByRole("button", { name: "Tạo bản thảo", exact: true }).click();
  return (await pending).postDataJSON();
}

test("picking one question sends only that question", async ({ page }) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  await expect(page.getByRole("button", { name: "1 câu mục tiêu" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Nguồn nghiên cứu" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Lưu bản nháp", exact: true })).toHaveCount(0);
  expect(await submit(page)).toMatchObject({
    researchMode: "web", run: true,
    targetPrompts: [{ id: "p1", text: questions[0] }],
  });
});

test("secondary questions require explicit selection and can be removed", async ({ page }) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  await page.getByRole("button", { name: "1 câu mục tiêu" }).click();
  const dialog = page.getByRole("dialog", { name: "Nhóm câu hỏi mục tiêu" });
  const secondary = dialog.getByRole("checkbox", { name: questions[1] });
  await expect(secondary).not.toBeChecked();
  await secondary.check();
  await dialog.getByRole("button", { name: "Đóng câu hỏi mục tiêu" }).click();
  await expect(page.getByRole("button", { name: "2 câu mục tiêu" })).toBeFocused();
  await page.getByRole("button", { name: "2 câu mục tiêu" }).click();
  await expect(secondary).toBeChecked();
  expect((await submit(page)).targetPrompts).toEqual([
    { id: "p1", text: questions[0] }, { id: "p2", text: questions[1] },
  ]);
  await expect(page.getByRole("alert")).toBeVisible();
  await page.getByRole("button", { name: "2 câu mục tiêu" }).click();
  await secondary.uncheck();
  expect((await submit(page)).targetPrompts).toEqual([{ id: "p1", text: questions[0] }]);
});

test("typing a new topic clears previous automatic context", async ({ page }) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  const text = "Vật liệu vỏ Xperia 10 VI có đặc điểm gì?";
  await page.getByLabel("Chủ đề bài viết", { exact: true }).fill(text);
  expect((await submit(page)).targetPrompts).toEqual([{ id: "topic", text }]);
});

const savedSource = {
  id: "saved-brand", title: "Tài liệu thương hiệu đã lưu", origin: "web",
  sourceKind: "brand_material", originalUrl: "https://example.org/guide",
  content: "Tài liệu mẫu về cách chọn điện thoại.",
  chunks: [{ id: "saved-chunk", quote: "Tài liệu mẫu về cách chọn điện thoại." }],
};

async function useUnavailableSearch(page: Page, sources: unknown[], ready = true) {
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace = await response.json();
    await route.fulfill({ response, json: { ...workspace, sources,
      ai: { ...workspace.ai, configured: true },
      research: { ...workspace.research, configured: false },
    } });
  });
  await page.reload();
  if (ready) await expect(page.getByLabel("Chủ đề bài viết", { exact: true })).toBeEnabled();
  else await expect(page.getByLabel("Chủ đề bài viết", { exact: true })).toBeDisabled();
}

for (const [label, sources] of [["with saved sources", [savedSource]], ["without saved sources", []]] as const) {
  test(`unavailable web search blocks generation ${label}`, async ({ page }) => {
    await useUnavailableSearch(page, [...sources]);
    await page.getByLabel("Chủ đề bài viết", { exact: true }).fill(questions[0]);
    await expect(page.getByRole("combobox", { name: "Nguồn nghiên cứu" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Tạo bản thảo", exact: true })).toBeDisabled();
    await expect(page.getByText("Tìm kiếm web chưa sẵn sàng.", { exact: false })).toBeVisible();
    await expect(page.getByRole("button", { name: "Lưu bản nháp", exact: true })).toHaveCount(0);
  });
}

test("generating still requires thirty customer questions", async ({ page }) => {
  await page.route("**/api/b04/inputs", route => route.fulfill({ json: [
    { origin: "provider", prompt_set: { topics: ["Sản phẩm Sony"], prompts: prompts.slice(0, 29) } },
  ] }));
  await useUnavailableSearch(page, [savedSource], false);
  await expect(page.getByLabel("Chủ đề bài viết", { exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Tạo bản thảo", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Lưu bản nháp", exact: true })).toHaveCount(0);
});

test("target picker fits desktop and mobile and separates closing from clearing", async ({ page }, testInfo) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  for (const [name, width, height] of [["desktop", 1440, 900], ["compact", 1280, 600], ["mobile", 390, 780]] as const) {
    await page.setViewportSize({ width, height });
    await page.getByRole("button", { name: "1 câu mục tiêu" }).click();
    const dialog = page.getByRole("dialog", { name: "Nhóm câu hỏi mục tiêu" });
    const help = dialog.getByRole("button", { name: "Giải thích câu hỏi mục tiêu" });
    const tooltip = dialog.getByRole("tooltip");
    await expect(tooltip).not.toBeVisible();
    await help.hover();
    await expect(tooltip).toContainText("Thêm câu hỏi phụ cùng vấn đề");
    await expect(tooltip).toBeVisible();
    await help.focus();
    await page.mouse.move(0, 0);
    await expect(tooltip).toBeVisible();
    const secondary = dialog.getByRole("checkbox", { name: questions[1] });
    await secondary.check();
    await expect(tooltip).not.toBeVisible();
    const visibleRows = await dialog.getByRole("list", { name: "Câu hỏi phụ", exact: true }).evaluate(list => {
      const viewport = list.getBoundingClientRect();
      return [...list.querySelectorAll("li")].filter(row => {
        const box = row.getBoundingClientRect();
        return box.top >= viewport.top && box.bottom <= viewport.bottom + 1;
      }).length;
    });
    expect(visibleRows).toBeGreaterThanOrEqual(3);
    await expect(dialog.getByText("1 đã chọn", { exact: true })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath(`target-questions-${name}.png`) });
    const box = await dialog.boundingBox();
    expect(box).toBeTruthy();
    expect(box!.x).toBeGreaterThanOrEqual(16);
    expect(box!.y).toBeGreaterThanOrEqual(16);
    expect(box!.x + box!.width).toBeLessThanOrEqual(width - 15);
    expect(box!.y + box!.height).toBeLessThanOrEqual(height - 15);
    await dialog.getByRole("button", { name: "Bỏ chọn câu phụ" }).click();
    await expect(secondary).not.toBeChecked();
    await expect(dialog.getByRole("button", { name: "Bỏ chọn câu phụ" })).toBeDisabled();
    await page.keyboard.press("Escape");
    await expect(dialog).not.toBeVisible();
    await expect(page.getByRole("button", { name: "1 câu mục tiêu" })).toBeFocused();
  }
});

for (const width of [1280, 390]) {
  for (const locked of [false, true]) {
    test(`composer layout at ${width}px, ${locked ? "locked" : "ready"}`, async ({ page }, testInfo) => {
      await page.setViewportSize({ width, height: 850 });
      const box = page.locator(".composer-box");
      if (locked) {
        await page.route("**/api/b04/inputs", route => route.fulfill({ json: [
          { origin: "provider", prompt_set: { prompts: prompts.slice(0, 29) } },
        ] }));
        await page.reload();
        await expect(box.getByRole("status")).toContainText("29/30");
      }
      await expect(box.getByRole("combobox", { name: "Nguồn nghiên cứu", exact: true })).toHaveCount(0);
      await expect(box.getByRole("button", { name: "Lưu bản nháp", exact: true })).toHaveCount(0);
      await page.evaluate(() => document.fonts.ready.then(() => true));
      await box.screenshot({ path: testInfo.outputPath("composer.png"), animations: "disabled" });
      const [first, create] = await box.locator(
        ".composer-topic-btn, .composer-lock-pill, .composer-actions button",
      ).evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().toJSON()));
      const contentLeft = await box.locator("textarea").evaluate(el =>
        el.getBoundingClientRect().left + parseFloat(getComputedStyle(el).paddingLeft));
      expect(Math.abs(first.left - contentLeft)).toBeLessThanOrEqual(1);
      expect(create.height).toBe(36);
      if (width === 1280) {
        expect(Math.abs(first.top - create.top)).toBeLessThanOrEqual(1);
        expect(create.left - first.right).toBeGreaterThanOrEqual(7);
      } else {
        expect(await box.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      }
      if (locked) {
        const lines = await box.getByRole("status").locator("span").evaluate(el => {
          const range = document.createRange();
          range.selectNodeContents(el);
          return range.getClientRects().length;
        });
        expect(lines).toBe(1);
      }
    });
  }
}
