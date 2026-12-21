import { expect, test } from "@playwright/test";

const brand = {
  name: "Hiên Trà",
  tagline: "Trà thảo mộc nguyên lá, pha nhẹ mỗi ngày",
  description: "Chuyên chia sẻ kiến thức chọn trà, cách pha đúng nhiệt độ và bảo quản trà hoa khô tại nhà.",
  audience: "Người yêu trà thảo mộc từ 25 đến 45 tuổi muốn tìm hiểu cách pha chuẩn vị tại nhà.",
  voice: "Gần gũi, điềm tĩnh, ưu tiên hướng dẫn thực tế và dẫn chứng rõ ràng.",
};

test("Home keeps manual profile toggle while Articles auto-opens pure profile and previews clicked articles", async ({ page }, testInfo) => {
  const stamp = Date.now().toString(36);
  const account = { username: `inspector_${stamp}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();

  const roomRes = await page.request.post("/api/newsrooms", {
    data: { name: "Hiên Trà", brand },
  });
  expect(roomRes.status()).toBe(201);
  const room = await roomRes.json();
  const headers = { "X-Folio-Newsroom": room.id };

  const art1Res = await page.request.post("/api/articles", {
    headers,
    data: {
      title: "Trà cúc khô pha nước nóng: mùi thơm nhẹ thế nào?",
      keyword: "trà cúc khô pha nước nóng",
      engine: "ai",
      run: false,
    },
  });
  expect(art1Res.status()).toBe(201);
  const art1 = await art1Res.json();

  const art2Res = await page.request.post("/api/articles", {
    headers,
    data: {
      title: "Cách bảo quản trà hoa khô không bị ẩm mốc",
      keyword: "bảo quản trà hoa khô",
      engine: "demo",
      run: false,
    },
  });
  expect(art2Res.status()).toBe(201);
  const art2 = await art2Res.json();

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/#home");

  const homeProfileBtn = page
    .locator(".workspace-home-header-actions")
    .getByRole("button", { name: "Hồ sơ tòa soạn", exact: true });
  await expect(homeProfileBtn).toBeVisible();
  await expect(homeProfileBtn).toHaveAttribute("aria-expanded", "false");

  // Navigate Home -> Articles with Home profile closed: Articles panel auto-slides open to "Tòa soạn"
  const sidebar = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  await sidebar.getByRole("button", { name: /^Bài viết(?:\s|$)/ }).click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}$`));

  const panel = page.locator("#articles-inspector-drawer");
  await expect(panel).toHaveClass(/is-open/);

  const newsroomTab = panel.getByRole("tab", { name: "Tòa soạn", exact: true });
  const articleTab = panel.getByRole("tab", { name: "Bài viết", exact: true });
  await expect(newsroomTab).toHaveAttribute("aria-selected", "true");
  await expect(articleTab).toHaveAttribute("aria-selected", "false");

  // Pure newsroom profile: includes audience & voice, does NOT include Thành viên list
  await expect(panel).toContainText("Hiên Trà");
  await expect(panel).toContainText("Khách hàng mục tiêu");
  await expect(panel).toContainText(brand.audience);
  await expect(panel).toContainText("Giọng văn");
  await expect(panel).toContainText(brand.voice);
  await expect(panel.getByText("Thành viên", { exact: true })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Mời thành viên" })).toHaveCount(0);

  await page.screenshot({ path: testInfo.outputPath("desktop-articles-newsroom-tab.png"), animations: "disabled" });

  // Single-click article row: stays on Articles list, highlights row, switches panel to "Bài viết" with ArticleWorkflow
  const firstRow = page.getByRole("row").filter({ hasText: art1.title });
  await firstRow.click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}$`));
  await expect(firstRow).toHaveAttribute("data-selected", "true");
  await expect(articleTab).toHaveAttribute("aria-selected", "true");
  await expect(panel).toContainText(art1.title);
  await expect(panel.getByRole("heading", { name: "Tiến độ tạo bài", exact: true })).toBeVisible();
  await expect(panel).toContainText("Bé Lứt");
  await expect(panel).toContainText("Bé Tiêu");
  await expect(panel).toContainText("Bé Cám");

  await page.screenshot({ path: testInfo.outputPath("desktop-articles-article-tab.png"), animations: "disabled" });

  // Switch back to Tòa soạn tab, then back to Bài viết tab
  await newsroomTab.click();
  await expect(newsroomTab).toHaveAttribute("aria-selected", "true");
  await expect(panel).toContainText("Khách hàng mục tiêu");
  await articleTab.click();
  await expect(panel).toContainText(art1.title);

  // Clicking "Mở bài viết" navigates to ArticleDetail
  await panel.getByRole("button", { name: "Mở bài viết" }).click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}/articles/${art1.id}$`));

  // Navigate back Home, manually open Hồ sơ tòa soạn, verify seamless transition to Articles
  await sidebar.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await expect(page).toHaveURL(/#home$/);
  await homeProfileBtn.click();
  await expect(page.locator("#workspace-home-dossier")).toContainText("Khách hàng mục tiêu");
  await expect(page.locator("#workspace-home-dossier")).toContainText("Giọng văn");
  await sidebar.getByRole("button", { name: /^Bài viết(?:\s|$)/ }).click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}$`));
  await expect(panel).toHaveClass(/is-open/);

  // Double-clicking a row still opens ArticleDetail directly
  await page.getByRole("row").filter({ hasText: art2.title }).dblclick();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}/articles/${art2.id}$`));
});

test("Mobile 390px keeps list clean on entry and slides drawer smoothly for profile and article preview", async ({ page }, testInfo) => {
  const stamp = Date.now().toString(36);
  const account = { username: `mobile_insp_${stamp}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();

  const roomRes = await page.request.post("/api/newsrooms", {
    data: { name: "Hiên Trà Mobile", brand },
  });
  expect(roomRes.status()).toBe(201);
  const room = await roomRes.json();
  const headers = { "X-Folio-Newsroom": room.id };

  const artRes = await page.request.post("/api/articles", {
    headers,
    data: {
      title: "Pha trà cúc khô đúng nhiệt độ giữ hương thơm",
      keyword: "pha trà cúc khô",
      engine: "ai",
      run: false,
    },
  });
  expect(artRes.status()).toBe(201);
  const art = await artRes.json();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#newsrooms/${room.id}`);

  const panel = page.locator("#articles-inspector-drawer");
  // Mobile entry starts closed so article list is unobstructed
  await expect(panel).not.toHaveClass(/is-open/);
  await expect(page.getByRole("row").filter({ hasText: art.title })).toBeVisible();

  const overflowInitial = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflowInitial).toBeLessThanOrEqual(1);
  await page.screenshot({ path: testInfo.outputPath("mobile-390-articles-list.png"), animations: "disabled" });

  // Tap Hồ sơ tòa soạn button to open slide-over drawer
  const toggleBtn = page.getByRole("button", { name: "Hồ sơ tòa soạn", exact: true });
  await toggleBtn.click();
  await expect(panel).toHaveClass(/is-open/);
  await expect(panel).toHaveAttribute("role", "dialog");
  await expect(panel).toContainText("Khách hàng mục tiêu");
  await expect(panel).toContainText("Giọng văn");
  const closeBtn = panel.getByRole("button", { name: "Đóng bảng bên phải", exact: true });
  const closeBox = await closeBtn.boundingBox();
  expect(closeBox!.width).toBeGreaterThanOrEqual(44);
  expect(closeBox!.height).toBeGreaterThanOrEqual(44);
  await page.screenshot({ path: testInfo.outputPath("mobile-390-newsroom-drawer.png"), animations: "disabled" });
  await closeBtn.click();
  await expect(panel).not.toHaveClass(/is-open/);

  // Tap article row on mobile -> opens slide-over drawer straight to "Bài viết" tab with ArticleWorkflow
  await page.getByRole("row").filter({ hasText: art.title }).click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}$`));
  await expect(panel).toHaveClass(/is-open/);
  await expect(panel.getByRole("tab", { name: "Bài viết", exact: true })).toHaveAttribute("aria-selected", "true");
  await expect(panel).toContainText(art.title);
  await expect(panel).toContainText("Tiến độ tạo bài");
  await expect(panel).toContainText("Bé Lứt");
  await page.screenshot({ path: testInfo.outputPath("mobile-390-article-drawer.png"), animations: "disabled" });

  // Tap Mở bài viết navigates into the article
  await panel.getByRole("button", { name: "Mở bài viết" }).click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}/articles/${art.id}$`));
});
