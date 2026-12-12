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
  expect((await submit(page)).targetPrompts).toEqual([{ id: "p1", text: questions[0] }]);
});

test("secondary questions require explicit selection and can be removed", async ({ page }) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  await page.getByRole("button", { name: "1 câu mục tiêu" }).click();
  const dialog = page.getByRole("dialog", { name: "Nhóm câu hỏi mục tiêu" });
  const secondary = dialog.getByRole("checkbox", { name: questions[1] });
  await expect(secondary).not.toBeChecked();
  await secondary.check();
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

async function useOfflineLibrary(page: Page, sources: unknown[], ready = true) {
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

test("saved sources allow library writing without web search configuration", async ({ page }) => {
  await useOfflineLibrary(page, [savedSource]);
  await page.getByLabel("Chủ đề bài viết", { exact: true }).fill(questions[0]);
  await expect(page.getByRole("combobox", { name: "Nguồn nghiên cứu" })).toHaveValue("library");
  await expect(page.getByRole("option", { name: "Tìm thêm trên web" })).toBeDisabled();
  expect(await submit(page)).toMatchObject({ researchMode: "library", run: true });
});

test("library without usable sources keeps generation blocked but allows saving a draft", async ({ page }) => {
  await useOfflineLibrary(page, [
    { ...savedSource, id: "duplicate", duplicateOf: "original" },
    { ...savedSource, id: "unsafe", chunks: [{ id: "unsafe-chunk", quote: "Mẫu", security: { suspicious: true } }] },
    { ...savedSource, id: "incomplete", extraction: { status: "incomplete" } },
    { ...savedSource, id: "empty", chunks: [] },
  ]);
  await page.getByLabel("Chủ đề bài viết", { exact: true }).fill(questions[0]);
  await expect(page.getByRole("button", { name: "Tạo bản thảo", exact: true })).toBeDisabled();
  await expect(page.getByText("Chưa có nguồn dùng chung sẵn sàng.", { exact: false })).toBeVisible();
  const request = page.waitForRequest(r => new URL(r.url()).pathname === "/api/articles" && r.method() === "POST");
  await page.getByRole("button", { name: "Lưu bản nháp", exact: true }).click();
  expect((await request).postDataJSON()).toMatchObject({ researchMode: "library", run: false });
});

test("library mode still requires thirty customer questions", async ({ page }) => {
  await page.route("**/api/b04/inputs", route => route.fulfill({ json: [
    { origin: "provider", prompt_set: { topics: ["Sản phẩm Sony"], prompts: prompts.slice(0, 29) } },
  ] }));
  await useOfflineLibrary(page, [savedSource], false);
  await expect(page.getByLabel("Chủ đề bài viết", { exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Tạo bản thảo", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Lưu bản nháp", exact: true })).toBeDisabled();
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
      const source = box.getByRole("combobox", { name: "Nguồn nghiên cứu", exact: true });
      await expect(source).toBeVisible();
      await page.evaluate(() => document.fonts.ready.then(() => true));
      await box.screenshot({ path: testInfo.outputPath("composer.png"), animations: "disabled" });
      const [first, select, save, create] = await box.locator(
        ".composer-topic-btn, .composer-lock-pill, .composer-source-mode select, .composer-actions button",
      ).evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().toJSON()));
      const contentLeft = await box.locator("textarea").evaluate(el =>
        el.getBoundingClientRect().left + parseFloat(getComputedStyle(el).paddingLeft));
      expect(Math.abs(first.left - contentLeft)).toBeLessThanOrEqual(1);
      const beside = select.left - first.right;
      const below = select.top - first.bottom;
      if (width === 1280) expect(beside).toBeGreaterThanOrEqual(7);
      else expect(Math.max(beside, below)).toBeGreaterThanOrEqual(7);
      expect(Math.abs(save.top - create.top)).toBeLessThanOrEqual(1);
      expect(create.left - save.right).toBeGreaterThanOrEqual(7);
      for (const control of locked ? [save, create] : [first, save, create]) {
        expect(Math.abs(control.height - select.height)).toBeLessThanOrEqual(1);
      }
      if (!locked) expect(Math.abs(first.top - select.top)).toBeLessThanOrEqual(1);
      else {
        const lines = await box.getByRole("status").locator("span").evaluate(el => {
          const range = document.createRange();
          range.selectNodeContents(el);
          return range.getClientRects().length;
        });
        expect(lines).toBe(1);
      }
      if (width === 1280) {
        expect(select.height).toBe(36);
        expect(Math.abs(select.top - save.top)).toBeLessThanOrEqual(1);
      } else {
        expect(save.top - select.bottom).toBeGreaterThanOrEqual(8);
        expect(await box.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      }
    });
  }
}
