import { expect, test, type Page } from "@playwright/test";
import type { Article, OutlinePlan, Workspace } from "../../src/types";

const outline: OutlinePlan = {
  title: "Bản thảo pha trà kiểm thử",
  meta_description: "Bản thảo mẫu dùng để kiểm thử lưu nội dung.",
  primary_keyword: "pha trà",
  secondary_keywords: [],
  target_prompts: [],
  sections: [],
  faq: [],
};

async function openEditor(page: Page, overrides: Partial<Article> = {}) {
  const login = await page.request.post("/api/auth/login", { data: { username: "user", password: "123" } });
  expect(login.ok()).toBeTruthy();
  const workspace: Workspace = await (await page.request.get("/api/workspace")).json();
  const original: Article = {
    ...workspace.articles.find((article) => article.id === "a3")!,
    title: outline.title,
    engine: "ai", status: "review", stageIndex: 3,
    contentVersion: 4, contentHash: "editor-fixture-before", writerContractVersion: 1,
    claims: [], citations: [], outline, approvalCurrent: false,
    secondaryKeywords: ["trà, cà phê"],
    content: [{ id: "prepare", heading: "Chuẩn bị dụng cụ", level: 2, targetPromptIds: [],
      paragraphs: ["Chuẩn bị cốc sạch trước khi pha."], list: ["Rửa cốc."] }],
    ...overrides,
  };
  let saved = original;
  let delayWorkspaceUpdate = true;
  let rejectSave = false;
  let rejectRefresh = false;
  const writes: Partial<Article>[] = [];
  await page.route("**/api/workspace", (route) => {
    if (rejectRefresh && saved !== original) {
      return route.fulfill({ status: 503, json: { error: "Không tải được dữ liệu tòa soạn." } });
    }
    return route.fulfill({ json: {
      ...workspace,
      articles: workspace.articles.map((article) => article.id === original.id
        ? (delayWorkspaceUpdate ? original : saved) : article),
    } });
  });
  await page.route("**/api/articles/a3/edit", (route) => {
    const payload = route.request().postDataJSON();
    writes.push(payload);
    if (rejectSave) return route.fulfill({ status: 409, json: { error: "Phiên bản bài đã đổi. Tải lại trước khi lưu." } });
    saved = { ...original, ...payload, contentVersion: 5, contentHash: "editor-fixture-after" };
    return route.fulfill({ json: saved });
  });
  await page.goto("/#articles/a3");
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  const editor = page.locator(".article-editor");
  return {
    editor,
    save: editor.getByRole("button", { name: "Lưu bài", exact: true }),
    writes,
    releaseWorkspaceUpdate: () => { delayWorkspaceUpdate = false; },
    rejectSave: () => { rejectSave = true; },
    rejectRefresh: () => { rejectRefresh = true; },
  };
}

for (const viewport of [{ width: 1280, height: 720 }, { width: 1440, height: 900 }]) {
  test(`article save shows returned text despite stale workspace at ${viewport.width}px and survives reload`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const { editor, save, writes, releaseWorkspaceUpdate } = await openEditor(page);
    const title = "Bản thảo pha trà sau chỉnh sửa";
    const paragraph = "Rửa bình và để ráo trước khi pha.";
    await editor.getByLabel("Tiêu đề bài", { exact: true }).fill(title);
    await editor.getByLabel("Nội dung mục 1").fill(paragraph);
    await save.scrollIntoViewIfNeeded();
    expect(await save.evaluate((button) => {
      const { x, y, width, height } = button.getBoundingClientRect();
      return button.contains(document.elementFromPoint(x + width / 2, y + height / 2));
    })).toBe(true);
    await save.click();
    await expect(editor).toHaveCount(0);
    await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await expect(page.getByText(paragraph, { exact: true })).toBeVisible();
    expect(writes).toEqual([expect.objectContaining({ title, contentVersion: 4,
      content: [expect.objectContaining({ paragraphs: [paragraph] })],
      secondaryKeywords: ["trà, cà phê"],
    })]);
    releaseWorkspaceUpdate();
    await page.reload();
    await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await expect(page.getByText(paragraph, { exact: true })).toBeVisible();
  });
}

test("article save keeps the saved text and warns when refresh fails", async ({ page }) => {
  const { editor, save, rejectRefresh, writes } = await openEditor(page);
  rejectRefresh();
  const title = "Bản thảo đã lưu dù chưa tải lại";
  await editor.getByRole("textbox", { name: "Tiêu đề bài", exact: true }).fill(title);
  await save.click();
  await expect(editor).toHaveCount(0);
  await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
  await expect(page.getByText("Bài đã lưu nhưng chưa tải lại được: Không tải được dữ liệu tòa soạn.", { exact: true })).toBeVisible();
  expect(writes).toHaveLength(1);
});

test("edited article persists through the real save API and reload", async ({ page }) => {
  const account = { username: `save_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const roomResponse = await page.request.post("/api/newsrooms", { data: {
    name: "Tòa soạn kiểm thử lưu bài", brand: {
      name: "Hiên Trà", description: "Thương hiệu trà thảo mộc của nhóm",
      audience: "Người thích pha trà tại nhà", voice: "Gần gũi, nhẹ nhàng",
    },
  } });
  expect(roomResponse.ok()).toBeTruthy();
  const room = await roomResponse.json();
  const fixture = await page.request.post(`/api/__qa/newsroom-fixture?newsroom=${room.id}&scenario=editable-draft`);
  expect(fixture.ok()).toBeTruthy();
  const { articleId } = await fixture.json();
  const path = `/api/articles/${articleId}`;
  await page.goto(`/#newsrooms/${room.id}/articles/${articleId}`);
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  const editor = page.locator(".article-editor");
  const title = "Cách pha trà với dụng cụ sẵn có";
  const paragraph = "Đọc nhãn nguyên liệu trước khi pha trà.";
  await editor.getByRole("textbox", { name: "Tiêu đề bài", exact: true }).fill(title);
  await editor.getByRole("textbox", { name: /^Nội dung mục 1\b/ }).fill(paragraph);
  const saved = page.waitForResponse((response) => new URL(response.url()).pathname === `${path}/edit`
    && response.request().method() === "POST");
  await editor.getByRole("button", { name: "Lưu bài", exact: true }).click();
  const response = await saved;
  expect(response.ok(), await response.text()).toBeTruthy();
  await expect(editor).toHaveCount(0);
  const stored = await page.request.get(path, { headers: { "X-Folio-Newsroom": room.id } });
  expect(stored.ok()).toBeTruthy();
  expect(await stored.json()).toMatchObject({ title, content: expect.arrayContaining([
    expect.objectContaining({ paragraphs: [paragraph] }),
  ]) });
  await page.reload();
  await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
  await expect(page.getByText(paragraph, { exact: true })).toBeVisible();
});

test("article save explains invalid fields, including fields in closed settings", async ({ page }) => {
  const { editor, save, writes } = await openEditor(page, {
    excerpt: "m".repeat(1300), metaDescription: "m".repeat(501),
  });
  const title = editor.getByLabel("Tiêu đề bài", { exact: true });
  await title.fill("");
  await save.click();
  await expect(editor.getByRole("alert")).toContainText("Tiêu đề bài cần từ 8 đến 180 ký tự.");
  await expect(title).toBeFocused();
  await title.fill("Tiêu đề đã được sửa");

  const excerpt = editor.getByRole("textbox", { name: "Mở bài", exact: true });
  await expect(excerpt).toHaveValue("m".repeat(1300));
  await save.click();
  await expect(editor.getByRole("alert")).toContainText("Mở bài cần từ 1 đến 1200 ký tự.");
  await expect(excerpt).toBeFocused();
  await excerpt.fill("Mở bài đã được sửa.");

  const heading = editor.getByRole("textbox", { name: "Tiêu đề mục 1", exact: true });
  await heading.fill("  ");
  await save.click();
  await expect(editor.getByRole("alert")).toContainText("Nhập tiêu đề mục 1.");
  await expect(heading).toBeFocused();
  await heading.fill("Chuẩn bị dụng cụ");

  const meta = editor.locator('textarea[data-edit-location="metaDescription"]');
  await expect(meta).toHaveCount(1);
  await expect(meta).toBeHidden();
  await save.click();
  await expect(editor.getByRole("alert")).toContainText("Meta description không được vượt quá 500 ký tự.");
  await expect(meta).toBeFocused();
  expect(writes).toHaveLength(0);
});

test("article save preserves typed list lines, keyword spaces and rejected changes", async ({ page }) => {
  const { editor, save, writes, rejectSave } = await openEditor(page);
  rejectSave();
  const list = editor.getByLabel("Danh sách mục 1");
  await list.press("End");
  await list.press("Enter");
  await list.pressSequentially("Lau kho.");
  await expect(list).toHaveValue("Rửa cốc.\nLau kho.");
  await editor.getByText("Mô tả bài và từ khóa", { exact: true }).click();
  const keywords = editor.getByLabel("Từ khóa phụ", { exact: true });
  await keywords.fill("trà");
  await keywords.press("Space");
  await keywords.pressSequentially("xanh");
  await expect(keywords).toHaveValue("trà xanh");
  await save.click();
  await expect(editor.getByRole("alert")).toContainText("Phiên bản bài đã đổi.");
  await expect(list).toHaveValue("Rửa cốc.\nLau kho.");
  expect(writes).toEqual([expect.objectContaining({ secondaryKeywords: ["trà xanh"],
    content: [expect.objectContaining({ list: ["Rửa cốc.", "Lau kho."] })],
  })]);
});
