import { expect, test } from "@playwright/test";

const password = "Folia sample password 2026!";
const brand = { name: "Hiên Trà", description: "Thông tin và kiến thức về trà thảo mộc", audience: "Bạn đọc quan tâm đến trà", voice: "Rõ ràng, gần gũi" };

for (const width of [1280, 390]) {
  test(`owner confirms deletion in three steps at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    const username = `delete_${width}_${Date.now().toString(36)}`;
    const credentials = { username, password };
    expect((await page.request.post("/api/auth/register", { data: credentials })).status()).toBe(201);
    expect((await page.request.post("/api/auth/login", { data: credentials })).ok()).toBeTruthy();
    const name = "Tòa soạn cần xóa";
    const created = await page.request.post("/api/newsrooms", { data: { name, brand } });
    expect(created.status()).toBe(201);
    const { id } = await created.json();
    const headers = { "X-Folio-Newsroom": id };
    expect((await page.request.post("/api/articles", { headers, data: {
      title: "Bài nháp sẽ bị xóa", keyword: "trà", engine: "demo", run: false,
    } })).status()).toBe(201);
    await page.goto(`/#newsrooms/${id}`);
    await expect(page.getByRole("button", { name: /^Bài nháp sẽ bị xóa/ })).toBeVisible();
    if (width === 390) await page.getByRole("button", { name: "Mở thanh điều hướng" }).click();
    await page.getByRole("button", { name: /mở menu tài khoản$/ }).click();
    await page.getByRole("menuitem", { name: "Cài đặt tòa soạn" }).click();
    const settings = page.getByRole("dialog", { name: "Cài đặt tòa soạn" });
    await settings.getByRole("tab", { name: "Vùng nguy hiểm" }).click();
    await settings.getByRole("button", { name: "Xóa tòa soạn", exact: true }).click();
    await expect(settings.getByRole("heading", { name: "Dữ liệu sẽ bị xóa" })).toBeFocused();
    await expect(settings.getByText("Bước 1/3")).toBeVisible();
    await settings.getByRole("button", { name: "Tiếp tục" }).click();
    await expect(settings.getByText("Bước 2/3")).toBeVisible();
    await expect(settings.getByText(/WordPress sẽ không bị xóa/)).toBeVisible();
    await expect(settings.getByRole("button", { name: "Tiếp tục" })).toBeDisabled();
    await settings.getByRole("checkbox").check();
    await settings.getByRole("button", { name: "Tiếp tục" }).click();
    await expect(settings.getByText("Bước 3/3")).toBeVisible();
    await expect(settings.getByRole("heading", { name: "Xác thực để xóa tòa soạn" })).toBeFocused();
    const submit = settings.getByRole("button", { name: "Xóa vĩnh viễn tòa soạn" });
    const confirmName = settings.getByLabel("Tên tòa soạn");
    const passwordField = settings.getByLabel("Mật khẩu");
    await confirmName.fill(name.toUpperCase());
    await passwordField.fill("sai-mat-khau");
    await expect(submit).toBeDisabled();
    await confirmName.fill(name);
    await submit.click();
    await expect(settings.getByRole("alert")).toHaveText("Mật khẩu không đúng.");
    await expect(passwordField).toHaveValue("");
    await passwordField.fill(password);
    await submit.click();
    await expect(page).toHaveURL(/#home$/);
    await expect(page.getByRole("status").filter({ hasText: "Đã xóa tòa soạn vĩnh viễn." })).toBeVisible();
    await expect(settings).toHaveCount(0);
    expect((await page.request.get("/api/workspace", { headers })).status()).toBe(404);
    expect(await (await page.request.get("/api/newsrooms")).json()).toEqual([]);
    expect(await page.evaluate(key => sessionStorage.getItem(key), `folio.newsroom.${username}`)).toBeNull();
  });
}
