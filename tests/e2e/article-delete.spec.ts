import { expect, test } from "@playwright/test";

const brand = { name: "Hiên Trà", description: "Thông tin và kiến thức về trà thảo mộc", audience: "Bạn đọc quan tâm đến trà", voice: "Rõ ràng, gần gũi" };

test("only newsroom owner sees and can confirm article deletion", async ({ page, browser, baseURL }) => {
  const stamp = Date.now().toString(36);
  const owner = { username: `delete_owner_${stamp}`, password: "Folia sample password 2026!" };
  const editor = { username: `delete_editor_${stamp}`, password: "Folia sample password 2026!" };
  const editorContext = await browser.newContext({ baseURL });
  try {
    const editorPage = await editorContext.newPage();
    for (const [client, credentials] of [[page, owner], [editorPage, editor]] as const) {
      expect((await client.request.post("/api/__qa/account", { data: credentials })).status()).toBe(201);
      expect((await client.request.post("/api/auth/login", { data: credentials })).ok()).toBeTruthy();
    }
    const roomResponse = await page.request.post("/api/newsrooms", { data: { name: "Tòa soạn thử xóa bài", brand } });
    expect(roomResponse.status()).toBe(201);
    const { id } = await roomResponse.json();
    const headers = { "X-Folio-Newsroom": id };
    const title = "Bản nháp cần xóa khỏi danh sách";
    const otherTitle = "Bản nháp cần giữ lại";
    const created = await page.request.post("/api/articles", { headers, data: { title, engine: "demo", run: false } });
    expect(created.status()).toBe(201);
    const target = `/api/articles/${(await created.json()).id}`;
    expect((await page.request.post("/api/articles", { headers, data: { title: otherTitle, engine: "demo", run: false } })).status()).toBe(201);

    const invitation = await page.request.post(`/api/newsrooms/${id}/invitations`, { data: { username: editor.username, role: "editor_in_chief" } });
    expect(invitation.status()).toBe(201);
    expect((await editorPage.request.post(`/api/newsrooms/invitations/${(await invitation.json()).id}/respond`, {
      data: { decision: "accept" },
    })).ok()).toBeTruthy();
    const roomUrl = `/#newsrooms/${id}`;
    await editorPage.goto(roomUrl);
    await expect(editorPage.getByRole("button", { name: new RegExp(`^${title}`) })).toBeVisible();
    await expect(editorPage.getByRole("button", { name: /^Xóa bài viết:/ })).toHaveCount(0);

    await page.setViewportSize({ width: 390, height: 820 });
    await page.goto(roomUrl);
    const trigger = page.getByRole("button", { name: `Xóa bài viết: ${title}` });
    await trigger.click();
    const dialog = page.getByRole("dialog", { name: "Xóa bài viết?" });
    await expect(dialog).toContainText(title);
    await expect(dialog).toContainText("WordPress, nếu có, không bị xóa.");
    await dialog.getByRole("button", { name: "Hủy", exact: true }).click();
    await expect(dialog).toHaveCount(0);
    await expect(trigger).toBeFocused();
    expect((await page.request.get(target, { headers })).status()).toBe(200);

    await trigger.click();
    await dialog.getByRole("button", { name: "Xóa bài viết", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: "Đã xóa bài viết khỏi tòa soạn." })).toBeVisible();
    await expect(page.getByRole("heading", { name: /^Bài viết:/ })).toBeFocused();
    await expect(page.getByRole("row").filter({ hasText: title })).toHaveCount(0);
    await expect(page.getByRole("row").filter({ hasText: otherTitle })).toBeVisible();
    expect((await page.request.get(target, { headers })).status()).toBe(404);
  } finally {
    await editorContext.close();
  }
});
