import { test, expect, type Page, type Request } from "@playwright/test";
import { readFileSync } from "node:fs";

async function registerByEmail(page: Page, username: string) {
  const email = `${username}@example.org`;
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Email cá nhân").fill(email);
  await page.getByLabel("Tên hiển thị").fill("Mộc Huy");
  await expect(page.getByLabel("Tên tài khoản", { exact: true })).toHaveValue("MocHuy");
  await page.getByLabel("Tên tài khoản", { exact: true }).fill(username);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("Folia sample password 2026!");
  await page.locator('#register-confirm').fill('Folia sample password 2026!');
  await page.getByRole("button", { name: "Gửi mã OTP" }).click();
  await expect(page.getByLabel("Mã OTP", { exact: true })).toBeVisible();
  const { otp } = await (await page.request.get("/api/__qa/otp", { params: { email } })).json();
  await page.getByLabel("Mã OTP", { exact: true }).fill(otp);
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await page.locator('.password-security').getByRole('button').last().click();
}

const brandDetails = {
  description: "Thương hiệu trà thảo mộc của nhóm",
  audience: "Người thích pha trà tại nhà",
  voice: "Gần gũi, nhẹ nhàng",
};

function sseSuggestion(payload: Record<string, unknown>, sourceUrl: string) {
  const url = new URL(sourceUrl);
  const path = url.pathname || "/";
  return [
    `event: mapped\ndata: ${JSON.stringify({ mappedCount: 1, url: sourceUrl, title: "Hiên Trà", host: url.hostname, path })}\n\n`,
    `event: checked\ndata: ${JSON.stringify({ url: sourceUrl, title: "Hiên Trà", path })}\n\n`,
    `event: drafting\ndata: ${JSON.stringify({ count: 1 })}\n\n`,
    `event: done\ndata: ${JSON.stringify(payload)}\n\n`,
  ].join("");
}

async function fillBrand(page: Page, name: string) {
  await page.getByLabel("Tên thương hiệu", { exact: true }).fill(name);
  await page.getByLabel("Giới thiệu thương hiệu", { exact: true }).fill(brandDetails.description);
  await page.getByLabel("Độc giả mục tiêu", { exact: true }).fill(brandDetails.audience);
  await page.getByLabel("Giọng văn", { exact: true }).fill(brandDetails.voice);
}

const samplePlan = {
  personas: [
    { name: "Lan, nhân viên văn phòng", need: "Cần trà thảo mộc dễ pha tại nơi làm việc." },
    { name: "Minh, người mới pha trà", need: "Muốn hiểu cách chọn trà dịu nhẹ cho buổi tối." },
  ],
  topics: [
    "Cách pha trà thảo mộc tại nhà",
    "Chọn trà thảo mộc cho người mới",
    "Bảo quản trà nguyên lá đúng cách",
  ],
  competitors: [
    { name: "Lá Xanh", aliases: [] },
    { name: "Trà Mây", aliases: [] },
  ],
  origin: "fixture",
};

/** The server job that generates, saves and dedups; finished once `released` resolves. */
async function stubPromptJob(page: Page, released: Promise<void> = Promise.resolve(), check?: (topics: string[]) => void) {
  let job: Record<string, unknown> | null = null;
  await page.route("**/api/brand-profiles/*/versions/*/prompt-jobs", async (route) => {
    const { topics } = route.request().postDataJSON() as { topics: string[] };
    check?.(topics);
    const match = /\/brand-profiles\/([^/]+)\/versions\/(\d+)\/prompt-jobs/.exec(route.request().url());
    job = { id: "job-1", phase: "generating", topics, profile: { id: match?.[1], version: Number(match?.[2]) },
      updatedAt: new Date().toISOString() };
    void released.then(() => { job = { ...job, phase: "done", promptCount: 30, inputKey: "onboarding-stub-key" }; });
    await route.fulfill({ status: 202, json: { job: { ...job } } });
  });
  await page.route("**/api/prompt-jobs/latest", (route) => route.fulfill({ json: { job } }));
}

async function completeOnboarding(
  page: Page,
  { roomName, brandName, website = "https://tea.example/about" }: { roomName: string; brandName: string; website?: string },
) {
  const streamPattern = "**/api/newsrooms/suggest/stream";
  const planPattern = "**/api/newsrooms/suggest-plan";
  const topicsPattern = "**/api/newsrooms/suggest-topics";

  await page.route(streamPattern, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: sseSuggestion(
        {
          name: roomName,
          brand: { name: brandName, ...brandDetails },
          sourceUrl: website,
          sources: [{ url: website, title: brandName, path: new URL(website).pathname || "/" }],
          origin: "fixture",
        },
        website,
      ),
    });
  });
  await page.route(planPattern, async (route) => {
    await route.fulfill({ status: 200, json: samplePlan });
  });
  await page.route(topicsPattern, async (route) => {
    await route.fulfill({ status: 200, json: { topics: samplePlan.topics, origin: "fixture" } });
  });
  await stubPromptJob(page);

  await page.getByLabel("Website thương hiệu", { exact: true }).fill(website);
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  await page.getByLabel("Tên tòa soạn", { exact: true }).fill(roomName);
  await fillBrand(page, brandName);
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await expect(page.getByText(samplePlan.personas[0].name, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await page.getByRole("button", { name: samplePlan.topics[0], exact: true }).click();
  await page.getByRole("button", { name: "Tạo tòa soạn và bắt đầu", exact: true }).click();
  const welcome = page.getByRole("region", { name: /^Chào/ });
  await expect(welcome).toContainText(`${roomName} đã sẵn sàng.`);
  await expect(welcome.getByRole("list", { name: "Bắt đầu với tòa soạn" }).getByRole("listitem")).toHaveCount(3);
  await expect(welcome.getByRole("button", { name: "Vào tòa soạn" })).toHaveCount(0);
  await expect(page).toHaveURL(/#home$/);
  await expect(welcome).toBeHidden();

  await page.unroute(streamPattern);
  await page.unroute(planPattern);
  await page.unroute(topicsPattern);
}

test("articles use full width and keep scheduling, while Brand owns profile editing", async ({ page }, testInfo) => {
  const account = { username: `profile_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const roomResponse = await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn thử", brand: { name: "Hiên Trà thử", ...brandDetails, forbidden: "Tuyên bố chưa kiểm chứng" } },
  });
  expect(roomResponse.ok()).toBeTruthy();
  const room = await roomResponse.json();
  const article = await page.request.post("/api/articles", {
    headers: { "X-Folio-Newsroom": room.id },
    data: { title: "Bản thảo hướng dẫn pha trà", engine: "demo", run: false },
  });
  expect(article.status()).toBe(201);

  await page.goto(`/#newsrooms/${room.id}`);
  const table = page.getByRole("table");
  await expect(table).toBeVisible();
  await expect(page.getByRole("complementary", { name: "Hồ sơ thương hiệu", exact: true })).toHaveCount(0);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: testInfo.outputPath("articles-1440.png"), animations: "disabled" });

  const sidebar = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  const sidebarCalendar = sidebar.getByRole("button", { name: "Lịch nội dung", exact: true });
  const calendar = page.getByRole("dialog", { name: "Lập lịch nội dung" });
  await page.route(`**/api/newsrooms/${room.id}/overview`, async (route) => {
    const original = await route.fetch();
    const overview = await original.json();
    await route.fulfill({ response: original, json: {
      ...overview, description: "Tòa soạn thử với một đoạn giới thiệu đủ dài. ".repeat(120),
    } });
  });
  await page.route("**/api/newsrooms/activity", (route) => route.fulfill({
    json: Array.from({ length: 25 }, (_, i) => ({
      newsroomId: room.id, newsroomName: room.name, articleId: `fixture-${i}`,
      title: `Bản thảo mẫu ${i + 1}`, message: "Chờ duyệt", sample: true,
      at: new Date(Date.UTC(2026, 11, 1, 7, i)).toISOString(),
    })),
  }));
  await page.getByRole("button", { name: "Trang chủ", exact: true }).click();
  const homeActions = page.locator(".workspace-home-header-actions");
  const dossier = homeActions.getByRole("button", { name: "Hồ sơ tòa soạn", exact: true });
  const homeActivity = homeActions.getByRole("button", { name: "Hoạt động", exact: true });
  await expect(dossier).toBeVisible();
  await expect(homeActivity).toBeVisible();
  await expect(homeActions.getByRole("button", { name: "Lịch nội dung", exact: true })).toHaveCount(0);
  await expect(sidebarCalendar).toHaveCount(0);
  const editorialItems = ["Bài viết", "Kho tri thức", "Thương hiệu", "Câu hỏi khách hàng"];
  for (const name of editorialItems) {
    await expect(sidebar.getByRole("button", { name: new RegExp(`^${name}(?:\\s|$)`) })).toBeVisible();
  }
  const activityBox = await homeActivity.boundingBox();
  const dossierBox = await dossier.boundingBox();
  expect(activityBox!.x + activityBox!.width).toBeLessThan(dossierBox!.x);
  expect(activityBox!.y).toBe(dossierBox!.y);
  expect(Math.abs(activityBox!.width - dossierBox!.width)).toBeLessThan(1);
  await homeActions.screenshot({ path: testInfo.outputPath("home-actions-desktop.png"), animations: "disabled" });
  await page.setViewportSize({ width: 375, height: 812 });
  await expect(homeActivity).toBeInViewport();
  await expect(dossier).toBeInViewport();
  const mobileDossierBox = await dossier.boundingBox();
  expect(mobileDossierBox!.x + mobileDossierBox!.width).toBeLessThanOrEqual(375);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await homeActivity.click();
  const calendarDrawer = page.getByRole("complementary", { name: "Lịch nội dung", exact: true });
  const activityDrawer = page.getByRole("region", { name: "Hoạt động gần đây", exact: true });
  await expect(activityDrawer.getByRole("list", {name: "Tất cả hoạt động"}).getByRole("listitem")).toHaveCount(25);
  await expect(calendarDrawer).toHaveCount(0);
  const allActivity = activityDrawer.getByRole("list", {name: "Tất cả hoạt động"});
  await allActivity.hover();
  await page.mouse.wheel(0, 240);
  await expect.poll(() => allActivity.evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
  await page.locator(".workspace-home-drawer").getByRole("button", {name: "Lịch nội dung", exact: true}).click();
  await expect(calendarDrawer).toContainText("Tòa soạn chưa có bộ câu hỏi khách hàng");
  await expect(activityDrawer).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollHeight <= innerHeight + 1)).toBe(true);
  await expect(calendar).toHaveCount(0);
  await expect(page).toHaveURL(/#home$/);
  await expect(homeActivity).toHaveAttribute("aria-expanded", "true");
  await dossier.click();
  await expect(activityDrawer).toHaveCount(0);
  await expect(calendarDrawer).toHaveCount(0);
  const dossierDrawer = page.getByRole("complementary", { name: "Tòa soạn thử", exact: true });
  await expect(dossierDrawer.getByRole("heading", { name: "Tòa soạn thử", exact: true })).toBeVisible();
  await expect(dossierDrawer.getByRole("button", { name: "Thành viên", exact: true })).toHaveCount(0);
  await expect(dossierDrawer.getByRole("button", { name: "Hồ sơ thương hiệu", exact: true })).toHaveCount(0);
  await expect(dossierDrawer.getByRole("button", { name: "Cài đặt xuất bản", exact: true })).toHaveCount(0);
  await expect(dossierDrawer).toContainText("một đoạn giới thiệu đủ dài");
  const membersPane = page.getByRole("complementary", { name: "Thành viên", exact: true });
  await expect(membersPane.getByText(`@${account.username}`, { exact: true })).toBeVisible();
  await expect(membersPane.getByText("Chủ tòa soạn", { exact: true })).toBeVisible();
  await expect.poll(async () => {
    const profile = await dossierDrawer.boundingBox();
    const members = await membersPane.boundingBox();
    return members!.y > profile!.y + profile!.height
      && Math.abs(members!.x - profile!.x) < 2 && Math.abs(members!.width - profile!.width) < 2;
  }).toBeTruthy();
  const inviteButton = membersPane.getByRole("button", { name: "Mời thành viên", exact: true });
  await expect(membersPane.getByLabel("Tên tài khoản", { exact: true })).toHaveCount(0);
  await inviteButton.click();
  const membershipDialog = page.getByRole("dialog", { name: "Thành viên tòa soạn" });
  await expect(membershipDialog.getByLabel("Tên tài khoản", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(inviteButton).toBeFocused();
  await page.locator(".workspace-home-drawer-inner").screenshot({ path: testInfo.outputPath("profile-members-1440.png"), animations: "disabled" });

  await page.getByRole("button", { name: "Bài viết", exact: true }).first().click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}$`));
  await expect(sidebarCalendar).toHaveCount(0);
  for (const name of editorialItems) {
    await expect(sidebar.getByRole("button", { name: new RegExp(`^${name}(?:\\s|$)`) })).toBeVisible();
  }
  await sidebar.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await homeActivity.click();
  await page.locator(".workspace-home-drawer").getByRole("button", {name: "Lịch nội dung", exact: true}).click();
  await calendarDrawer.getByRole("button", { name: "Mở Câu hỏi khách hàng" }).click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}/prompt-dedup$`));
  await expect(page.getByRole("navigation", { name: "Điều hướng tòa soạn" })
    .getByRole("button", { name: "Câu hỏi khách hàng", exact: true })).toHaveAttribute("aria-current", "page");
  // The owner's page is the guided flow; the authored sample set is saved directly for the calendar.
  const savedPrompt = await page.request.post("/api/b04/inputs", {
    headers: { "X-Folio-Newsroom": room.id },
    data: {
      brand: JSON.parse(readFileSync("data/runtime/b04-trial-brand.json", "utf8")),
      prompt_set: JSON.parse(readFileSync("data/runtime/b04-trial-prompts.json", "utf8")),
      origin: "authored_fixture",
    },
  });
  expect(savedPrompt.ok(), await savedPrompt.text()).toBeTruthy();

  await page.goto("/#home");
  await homeActivity.click();
  await page.locator(".workspace-home-drawer").getByRole("button", {name: "Lịch nội dung", exact: true}).click();
  await expect(calendarDrawer.getByRole("group", {name: "Chọn ngày bắt đầu lên lịch"})).toBeVisible();
  await page.locator("#workspace-home-updates").screenshot({ path: testInfo.outputPath("activity-drawer-1440.png"), animations: "disabled" });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await calendarDrawer.screenshot({ path: testInfo.outputPath("calendar-drawer-390.png"), animations: "disabled" });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await calendarDrawer.getByRole("group", {name: "Chọn ngày bắt đầu lên lịch"})
    .locator('button[data-start-day]:not(:disabled)[aria-pressed="true"]').click();
  await calendarDrawer.getByRole("button", { name: "Gợi ý 8 ngày" }).click();
  await expect(calendarDrawer.getByRole("heading", { name: /^Tuần [1-4]$/ })).toHaveCount(4);
  await expect(calendarDrawer.getByRole("listitem")).toHaveCount(8);
  await expect(calendarDrawer.getByRole("button", {name: "Xem 8 chủ đề"})).toBeEnabled();
  await expect(page).toHaveURL(/#home$/);
  await page.goto(`/#newsrooms/${room.id}`);
  await expect(table.getByRole("row")).toHaveCount(2);
  await sidebar.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await homeActivity.click();
  await page.locator(".workspace-home-drawer").getByRole("button", {name: "Lịch nội dung", exact: true}).click();
  await expect(calendarDrawer.getByRole("listitem")).toHaveCount(8);
  await calendarDrawer.getByRole("button", { name: "Xem 8 chủ đề" }).click();
  await expect(page.getByRole("heading", {name: "Chủ đề theo lịch"})).toBeVisible();
  await page.getByRole("button", {name: "Tạo 8 bài", exact: true}).click();
  await expect(calendarDrawer.getByRole("status").filter({ hasText: "0/8" })).toBeVisible();
  await sidebar.getByRole("button", { name: "Bài viết", exact: true }).click();
  await expect(table.getByRole("row", { name: /Pha trà tại nhà cần chuẩn bị/ })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole("button", { name: "Mở thanh điều hướng", exact: true }).click();
  await expect(sidebarCalendar).toHaveCount(0);
  await expect(sidebar.getByRole("button", { name: "Bài viết", exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("articles-390.png"), animations: "disabled" });
  await page.setViewportSize({ width: 1440, height: 1000 });

  await page.getByRole("navigation", { name: "Điều hướng tòa soạn" }).getByRole("button", { name: "Thương hiệu", exact: true }).click();
  const profile = page.getByRole("region", { name: "Thông tin hồ sơ", exact: true });
  await expect(profile).toContainText(brandDetails.audience);
  await expect(profile).toContainText("Tuyên bố chưa kiểm chứng");
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  await profile.getByRole("textbox", { name: "Khẩu hiệu", exact: true }).fill("Thử vị trà mỗi ngày");
  await profile.getByRole("button", { name: "Lưu thay đổi", exact: true }).click();
  await page.getByRole("dialog", { name: "Lưu thay đổi hồ sơ?" }).getByRole("button", { name: "Xác nhận lưu" }).click();
  await expect(profile).toContainText("Thử vị trà mỗi ngày");
  const state = await page.request.get("/api/workspace", { headers: { "X-Folio-Newsroom": room.id } });
  expect(await state.json()).toMatchObject({ brand: { tagline: "Thử vị trà mỗi ngày" } });
});

test("navigation keeps the main tools and the account shortcut", async ({ page }) => {
  await page.goto("/#articles");
  await page.getByLabel("Email hoặc Tên tài khoản", { exact: true }).fill("user");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  const articles = navigation.getByRole("button", { name: "Bài viết", exact: true });
  await expect(navigation).toBeVisible();
  await expect(articles).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("button", { name: "Trang chủ", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Câu hỏi khách hàng", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: /^Kho tri thức/ })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Lọc trùng prompt" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Thử nghiệm từ khóa" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Nhật ký hoạt động" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Tài liệu", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Thương hiệu", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Đo độ hiện diện", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Xem trước giao diện" })).toHaveCount(0);
  await page.goto("/#prompt-dedup");
  await expect(page).toHaveURL(/#prompt-dedup$/);
  await expect(page.getByLabel("Bộ câu hỏi đã lưu")).toBeVisible();
  await page.getByRole("button", { name: /Tài khoản User/ }).click();
  await page.getByRole("menuitem", { name: "Hồ sơ cá nhân" }).click();
  await expect(page).toHaveURL(/#profile$/);
  await expect(page.getByText("@user", { exact: true })).toBeVisible();
  let requests = 0;
  await page.route("**/api/newsrooms", async (route) => {
    requests += 1;
    if (requests === 1) {
      await route.fulfill({ status: 404, json: { error: "Không tìm thấy đường dẫn." } });
    } else {
      await route.continue();
    }
  });
  await page.goto("/#newsrooms");
  await expect(page.getByRole("alert")).toContainText("khởi động lại backend Folia");
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Bắt đầu với thương hiệu của bạn" })).toBeVisible();
});

test("newsroom suggestion can be reviewed and edited before creation", async ({ page }) => {
  const username = `tea_${Date.now().toString(36)}`;
  await page.goto("/#newsrooms/new");
  await registerByEmail(page, username);
  const website = "https://tea.example/about";
  await page.route("**/api/newsrooms/suggest/stream", async (route) => {
    expect(route.request().postDataJSON()).toMatchObject({
      website,
      voice: "Gần gũi, nhẹ nhàng",
    });
    await route.fulfill({
      status: 200,
      contentType: "text/event-stream",
      body: sseSuggestion(
        {
          name: "Bàn biên tập Hiên Trà",
          brand: { name: "Hiên Trà", ...brandDetails },
          sourceUrl: website,
          sources: [{ url: website, title: "Hiên Trà", path: "/about" }],
          origin: "fixture",
        },
        website,
      ),
    });
  });
  await page.route("**/api/newsrooms/suggest-plan", async (route) => {
    await route.fulfill({ status: 200, json: samplePlan });
  });
  await page.route("**/api/newsrooms/suggest-topics", async (route) => {
    const body = route.request().postDataJSON() as { personas: { name: string }[]; suggestionCount: number };
    expect(body.suggestionCount).toBe(5);
    expect(body.personas.map((p) => p.name)).toContain("Hương, chủ tiệm bánh");
    await route.fulfill({ status: 200, json: { topics: [...samplePlan.topics, "So sánh độ đậm của trà", "Kết hợp trà với bánh"], origin: "fixture" } });
  });
  await page.route("**/api/newsrooms/suggest-persona", async (route) => {
    await route.fulfill({
      status: 200,
      json: {
        persona: {
          name: "Hương, chủ tiệm bánh",
          need: "Muốn chọn dòng trà thảo mộc kết hợp cùng bánh ngọt.",
        },
        origin: "fixture",
      },
    });
  });
  const releasePrompts = Promise.withResolvers<void>();
  await stubPromptJob(page, releasePrompts.promise, (topics) =>
    expect(topics).toEqual([samplePlan.topics[0], "Trà thảo mộc cho dân văn phòng"]));

  await page.getByLabel("Website thương hiệu", { exact: true }).fill(website);
  await page.getByRole("button", { name: "Gần gũi, nhẹ nhàng", exact: true }).click();
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  const sourcesToggle = page.getByRole("button", { name: /Đã đọc 1 trang/ });
  await expect(sourcesToggle).toBeVisible();
  await sourcesToggle.click();
  await expect(page.getByRole("link", { name: "/about" })).toHaveAttribute("href", website);
  expect(await (await page.request.get("/api/newsrooms")).json()).toEqual([]);
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  await page.getByLabel("Tên tòa soạn", { exact: true }).fill("Góc trà");
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();

  await expect(page.getByText(samplePlan.personas[0].name, { exact: true })).toBeVisible();
  await expect(page.getByText("Lá Xanh", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Thêm chân dung", exact: true }).click();
  const thirdPersona = page.getByLabel("Tên hoặc nhãn chân dung", { exact: true }).nth(2);
  await thirdPersona.fill("Chân dung đang soạn");
  await page.getByRole("button", { name: "Thoát chỉnh sửa", exact: true }).click();
  await expect(page.getByText("Chân dung đang soạn", { exact: true })).toBeVisible();
  await expect(page.getByText("Chưa nhập nhu cầu", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Tiếp tục", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  await expect(thirdPersona).toHaveValue("Chân dung đang soạn");
  await page.getByRole("button", { name: "Gợi ý", exact: true }).last().click();
  await expect(page.getByLabel("Tên hoặc nhãn chân dung", { exact: true }).nth(2)).toHaveValue("Hương, chủ tiệm bánh");
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();

  await expect(page.getByRole("button", { name: "Kết hợp trà với bánh", exact: true })).toBeVisible();
  const topicInput = page.getByLabel("Hoặc nhập chủ đề riêng", { exact: true });
  await topicInput.fill("Trà thảo mộc cho dân văn phòng");
  await topicInput.press("Enter");
  await topicInput.fill("So sánh trà hoa cúc và trà sen");
  await topicInput.press("Enter");
  await page.getByRole("button", { name: samplePlan.topics[0], exact: true }).click();

  await expect(page.getByText("3/3 chủ đề", { exact: true })).toBeVisible();
  await expect(topicInput).toBeDisabled();
  await expect(page.getByRole("button", { name: "Kết hợp trà với bánh", exact: true })).toBeDisabled();
  await expect(page.getByRole("button", { name: samplePlan.topics[1], exact: true })).toBeDisabled();

  await page.getByRole("button", { name: "Xóa chủ đề So sánh trà hoa cúc và trà sen", exact: true }).click();
  await expect(page.getByText("2/3 chủ đề", { exact: true })).toBeVisible();
  await expect(topicInput).toBeEnabled();

  await page.getByRole("button", { name: "Tạo tòa soạn và bắt đầu", exact: true }).click();
  await expect(page).toHaveURL(/#home$/);
  const questions = page.getByRole("navigation", { name: "Điều hướng tòa soạn" })
    .getByRole("button", { name: "Câu hỏi khách hàng", exact: true });
  await expect(questions).toContainText("Đang sinh câu hỏi");
  await expect(questions).toContainText("45%");
  releasePrompts.resolve();
  await expect(questions).toContainText("Đã lưu 30 câu hỏi");
  await page.getByRole("navigation", { name: "Điều hướng tòa soạn" }).getByRole("button", { name: "Trang chủ", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Góc trà" })).toBeVisible();
  await expect(page.getByRole("link", { name: "tea.example" })).toHaveAttribute("href", website);

  await page.setViewportSize({ width: 360, height: 780 });
  await expect(page.getByRole("button", { name: "Mở thanh điều hướng" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});

test("late unauthorized responses do not sign out a newly logged-in account", async ({ page }) => {
  const suffix = Date.now().toString(36);
  const previous = { username: `previous_${suffix}`, password: "Folia sample password 2026!" };
  const current = { username: `current_${suffix}`, password: "Folia sample password 2026!" };
  for (const account of [previous, current]) {
    expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  }
  expect((await page.request.post("/api/auth/login", { data: previous })).ok()).toBeTruthy();

  const collaborationPath = "**/api/newsrooms/collaboration";
  const held = Promise.withResolvers<Request>();
  const release = Promise.withResolvers<void>();
  await page.route(collaborationPath, async (route) => {
    held.resolve(route.request());
    await release.promise;
    await route.fulfill({ status: 401, json: { error: "Phiên đăng nhập đã hết hạn." } });
  }, { times: 1 });

  try {
    await page.goto("/#collaboration");
    const request = await held.promise;
    await page.goto("/#home");
    await page.getByRole("button", { name: "Xem tên tài khoản" }).click();
    await expect(page.getByText(`@${previous.username}`, { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
    await expect(page).toHaveURL(/\/#?$/);

    await page.goto("/#login");
    await page.getByLabel("Email hoặc Tên tài khoản", { exact: true }).fill(current.username);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(current.password);
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    const website = page.getByLabel("Website thương hiệu", { exact: true });
    await expect(website).toBeVisible();

    const lateResponse = page.waitForResponse((response) => response.request() === request);
    release.resolve();
    const response = await lateResponse;
    expect(response.status()).toBe(401);
    await response.finished();
    await expect(website).toBeVisible();
    await website.fill("https://tea.example/about");
    await page.getByRole("button", { name: "Xem tên tài khoản" }).click();
    await expect(page.getByText(`@${current.username}`, { exact: true })).toBeVisible();

    await page.route(collaborationPath, (route) =>
      route.fulfill({ status: 401, json: { error: "Phiên đăng nhập đã hết hạn." } }));
    await page.goto("/#collaboration");
    await expect(page.getByRole("button", { name: "Đăng nhập", exact: true })).toBeVisible();
  } finally {
    release.resolve();
  }
});

test("public home registration opens first-time onboarding and the sample article", async ({ page }) => {
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...args: unknown[]) {
      if (type.startsWith("webgl") || type === "experimental-webgl") return null;
      return Reflect.apply(getContext, this, [type, ...args]);
    } as typeof getContext;
  });
  const writer = `writer_${Date.now().toString(36)}`;

  await page.goto("/");
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  await expect(navigation).toHaveCount(0);
  const scene = page.frameLocator(".folia-experience iframe");
  await expect(scene.getByRole("heading", { level: 1 })).toContainText("Viết có căn cứ.");
  await scene.getByRole("link", { name: "Đăng nhập", exact: true }).first().click();
  await registerByEmail(page, writer);
  await expect(page.getByRole("heading", { name: "Bắt đầu với thương hiệu của bạn" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Bắt đầu với thương hiệu của bạn" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Hoạt động gần đây" })).toHaveCount(0);
  await page.getByRole("button", { name: "Xem bài mẫu", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Cách bảo quản trà thảo mộc tại nhà" })).toBeVisible();
  await expect(navigation).toBeVisible();
  await page.getByRole("button", { name: "← Trang chủ" }).click();
  await expect(page.getByRole("heading", { name: "Bắt đầu với thương hiệu của bạn" })).toBeVisible();
  await page.goto("/#collaboration");
  await expect(page.getByRole("heading", { name: "Cộng tác" })).toBeVisible();
  await page.goto("/#home");
  await page.getByRole("button", { name: "Xem tên tài khoản" }).click();
  const accountHandle = page.getByText(`@${writer}`, { exact: true });
  await expect(accountHandle).toBeVisible();
  await expect(page.getByText("Thành viên", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(scene.getByRole("heading", { level: 1 })).toContainText("Viết có căn cứ.");
});

test("new newsroom hides the article list until its first draft is saved", async ({ page }) => {
  const account = { username: `owner_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  await page.goto("/#home");
  await completeOnboarding(page, { roomName: "Tòa soạn thử nghiệm", brandName: "Hiên Trà" });
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  const newsroomId = await page.evaluate((name) => sessionStorage.getItem(`folio.newsroom.${name}`), account.username);
  expect(newsroomId).toBeTruthy();
  const newsroomHash = `#newsrooms/${newsroomId}`;
  const filters = page.getByRole("group", { name: "Lọc nhanh trạng thái" });
  const articleMenu = navigation.getByRole("button", { name: "Bài viết", exact: true });
  await expect(page.getByRole("heading", { name: "Bạn muốn viết về chủ đề gì?" })).toBeVisible();
  await expect(filters).toHaveCount(0);
  await expect(articleMenu).toHaveCount(0);
  await page.goto(`/${newsroomHash}`);
  await expect(page).toHaveURL(/#home$/);
  const headers = { "X-Folio-Newsroom": newsroomId! };
  const workspace = await page.request.get("/api/workspace", { headers });
  expect(await workspace.json()).toMatchObject({ brand: { name: "Hiên Trà", ...brandDetails }, articles: [] });
  await navigation.getByRole("button", { name: /^Kho tri thức/ }).click();
  await expect(page.getByRole("region", { name: "Kho tri thức", exact: true })).toBeVisible();
  await expect(articleMenu).toHaveCount(0);
  await page.getByRole("button", { name: /mở menu tài khoản$/ }).click();
  await page.getByRole("menuitem", { name: "Cài đặt tòa soạn" }).click();
  const settings = page.getByRole("dialog", { name: "Cài đặt tòa soạn" });
  await expect(settings.getByLabel(/Giới thiệu thương hiệu/)).toHaveValue(brandDetails.description);
  await expect(settings.getByRole("tab", { name: "Kết nối WordPress" })).toBeVisible();
  await settings.getByRole("button", { name: "Đóng", exact: true }).click();
  await navigation.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await expect(page).toHaveURL(/#home$/);
  // Create an empty draft offline; AI writing remains gated by the 30-question requirement.
  const firstDraft = await page.request.post('/api/articles', { headers, data: {
    title: 'Bài cùng phát triển', keyword: 'Bài cùng phát triển', intent: 'informational', engine: 'ai', run: false,
  } });
  expect(firstDraft.status()).toBe(201);
  const firstArticle = await firstDraft.json();
  await page.goto(`/${newsroomHash}/articles/${firstArticle.id}`);
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}/articles/[a-f0-9-]+$`));
  const articleHash = new URL(page.url()).hash;
  await expect(page.getByRole("tab", { name: "Kiểm tra và lịch sử" })).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "Quá trình làm bài" })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Bài cùng phát triển', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Chưa có bản thảo', exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Bắt đầu tạo bài" })).toBeDisabled();
  expect((await (await page.request.get(`/api/articles/${articleHash.split("/").at(-1)}`, { headers })).json()).engine).toBe("ai");
  await navigation.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await expect(articleMenu).toBeVisible();
  await articleMenu.click();
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}$`));
  await expect(filters.getByRole("button", { name: /Tất cả\s*1/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Bài cùng phát triển/ })).toBeVisible();

  const other = await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn riêng", brand: { name: "Thương hiệu riêng", ...brandDetails } },
  });
  expect(other.status()).toBe(201);
  const { id: otherId } = await other.json();
  await page.goto(`/#newsrooms/${otherId}`);
  await expect(page).toHaveURL(/#home$/);
  await expect(page.getByRole("heading", { name: "Bạn muốn viết về chủ đề gì?" })).toBeVisible();
  await expect(filters).toHaveCount(0);
  await expect(articleMenu).toHaveCount(0);
  await page.goBack();
  await expect(filters.getByRole("button", { name: /Tất cả\s*1/ })).toBeVisible();
});

test("an invited editor finds the shared draft in collaboration without access to private newsrooms", async ({ page }) => {
  const suffix = Date.now().toString(36);
  const writer = `collaborator_${suffix}`;
  const owner = `host_${suffix}`;
  const password = "Folia sample password 2026!";
  for (const username of [writer, owner]) {
    expect((await page.request.post("/api/__qa/account", { data: { username, password } })).status()).toBe(201);
  }
  expect((await page.request.post("/api/auth/login", { data: { username: owner, password } })).ok()).toBeTruthy();
  const createRoom = async (name: string, brandName: string) => {
    const response = await page.request.post("/api/newsrooms", { data: { name, brand: { name: brandName, ...brandDetails } } });
    expect(response.status()).toBe(201);
    const { id } = await response.json();
    return id;
  };
  const roomId = await createRoom("Tòa soạn thử nghiệm", "Hiên Trà");
  const otherId = await createRoom("Tòa soạn riêng", "Thương hiệu riêng");
  const newsroomHash = `#newsrooms/${roomId}`;
  const draft = await page.request.post("/api/articles", {
    headers: { "X-Folio-Newsroom": roomId },
    data: { title: "Bài cùng phát triển", engine: "ai", run: false },
  });
  expect(draft.status()).toBe(201);
  const articleHash = `${newsroomHash}/articles/${(await draft.json()).id}`;
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  const filters = page.getByRole("group", { name: "Lọc nhanh trạng thái" });
  await page.goto(`/${newsroomHash}`);
  await expect(filters.getByRole("button", { name: /Tất cả\s*1/ })).toBeVisible();
  await navigation.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await page.getByRole("button", { name: "Hồ sơ tòa soạn", exact: true }).click();
  await page.getByRole("complementary", { name: "Thành viên", exact: true })
    .getByRole("button", { name: "Mời thành viên", exact: true }).click();
  const members = page.getByRole("dialog", { name: "Thành viên tòa soạn" });
  await expect(members.getByText("@", { exact: true })).toBeVisible();
  const invitee = members.getByLabel("Tên tài khoản", { exact: true });
  await invitee.fill(`@${writer}`);
  await expect(invitee).toHaveValue(writer);
  await members.getByRole("button", { name: "Kiểm tra", exact: true }).click();
  await expect(members.getByText("Đã có tài khoản", { exact: true })).toBeVisible();
  const permissions = members.getByRole("group", { name: "Quyền khi tham gia" });
  const writing = permissions.getByRole("checkbox", { name: "Viết bài", exact: false });
  const reviewing = permissions.getByRole("checkbox", { name: "Duyệt bài", exact: false });
  await expect(writing).toBeChecked();
  await expect(writing).toBeDisabled();
  await reviewing.check();
  await writing.uncheck();
  await expect(permissions.getByText("Người duyệt", { exact: true })).toBeVisible();
  await expect(reviewing).toBeDisabled();
  await writing.check();
  await expect(permissions.getByText("Biên tập trưởng", { exact: true })).toBeVisible();
  await members.getByRole("button", { name: "Gửi lời mời" }).click();
  await expect(members.getByText("Đã gửi 1 lời mời. Người nhận sẽ xuất hiện trong danh sách sau khi chấp nhận.")).toBeVisible();
  await expect(members.getByText(writer, { exact: true })).toHaveCount(0);
  await page.goto(`/${articleHash}`);
  await expect(page.getByText(`Tạo bởi ${owner}`, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Giao bài", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: new RegExp(`Tài khoản ${owner}`, "i") }).click();
  await page.getByRole("menuitem", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL(/\/#?$/);
  await page.goto("/#newsrooms");
  await page.getByLabel("Email hoặc Tên tài khoản", { exact: true }).fill(writer);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("Folia sample password 2026!");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Bắt đầu với thương hiệu của bạn" })).toBeVisible();
  const invitation = page.getByRole("region", { name: "Lời mời cộng tác" });
  await expect(invitation).toContainText(owner);
  await expect(invitation).toContainText("Tòa soạn thử nghiệm");
  await expect(invitation).toContainText("Biên tập trưởng");
  await invitation.getByRole("button", { name: "Chấp nhận và vào tòa soạn" }).click();
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}$`));
  await expect(page.getByRole("button", { name: "Tạo bài viết", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Thông báo", exact: true })).toBeVisible();
  await navigation.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await page.getByRole("button", { name: "Hồ sơ tòa soạn", exact: true }).click();
  await expect(page.getByRole("complementary", { name: "Thành viên", exact: true })).toHaveCount(0);
  await page.goto("/#collaboration");
  await page.getByRole("button", { name: /Việc của tôi\s*1/ }).click();
  const shared = page.getByRole("region", { name: "Tòa soạn thử nghiệm" });
  await expect(shared.getByText(`Tạo bởi ${owner}`, { exact: false })).toBeVisible();
  await shared.getByRole("button", { name: /Bài cùng phát triển/ }).click();
  await expect(page).toHaveURL(new RegExp(`${articleHash}$`));
  const draftHeading = page.getByRole("heading", { name: "Bài cùng phát triển", exact: true });
  await expect(draftHeading).toBeVisible();
  await page.evaluate((name) => sessionStorage.removeItem(`folio.newsroom.${name}`), writer);
  await page.reload();
  await expect(page).toHaveURL(new RegExp(`${articleHash}$`));
  await expect(draftHeading).toBeVisible();
  await page.getByRole("button", { name: "Folia, về trang chủ" }).click();
  await expect(page.getByRole("region", { name: "Tòa soạn thử nghiệm" })).toContainText(brandDetails.description);
  const recent = page.getByRole("region", { name: "Hoạt động gần đây" });
  await recent.getByRole("list", {name: "Tất cả hoạt động"}).getByRole("button", { name: /Bài cùng phát triển/ }).click();
  await expect(page).toHaveURL(new RegExp(`${articleHash}$`));
  await page.goto(`/#newsrooms/${otherId}`);
  await expect(page.getByRole("heading", { name: "Không mở được tòa soạn" })).toBeVisible();
  await expect(filters).toHaveCount(0);
});

test("newsroom owner reviews and publishes a labelled fixture", async ({ page }) => {
  const account = { username: `solo_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const room = await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn solo", brand: { name: "Thương hiệu solo", ...brandDetails } },
  });
  expect(room.ok()).toBeTruthy();
  const { id: newsroomId } = await room.json();
  const fixture = await page.request.post(`/api/__qa/newsroom-fixture?newsroom=${newsroomId}`);
  expect(fixture.ok()).toBeTruthy();
  const { articleId } = await fixture.json();
  await page.goto(`/#newsrooms/${newsroomId}/articles/${articleId}`);
  // Refresh the workspace after seeding the article outside the UI.
  await page.reload();
  await page.getByRole("button", { name: "Mở bước duyệt nội dung", exact: true }).click();
  const panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
  await panel.getByLabel("Nhận xét quyết định").fill("Đã kiểm tra báo cáo mẫu");
  const approveButton = panel.getByRole("button", { name: "Duyệt nội dung", exact: true });
  await approveButton.click();
  const approval = page.getByRole("dialog", { name: "Xác nhận duyệt nội dung" });
  await expect(approval).toContainText("https://n5-example.wordpress.com");
  await expect(approval).toContainText("Tiêu đề dài. Rút gọn tiêu đề.");
  await approval.getByRole("button", { name: "Quay lại" }).click();
  await expect(approveButton).toBeFocused();
  const publications = `/api/articles/${articleId}/publication`;
  const headers = { "X-Folio-Newsroom": newsroomId! };
  expect((await (await page.request.get(publications, { headers })).json()).items).toHaveLength(0);
  await approveButton.click();
  await approval.getByRole("button", { name: "Xác nhận duyệt và gửi nháp" }).click();
  await expect(panel.getByText("Nội dung đã được duyệt cho bản hiện tại.")).toBeVisible();
  await expect(panel.getByRole("heading", { name: "Đã đăng công khai" })).toHaveCount(0);
  await expect(panel.getByText("JSON-LD hợp lệ cho bản hiện tại.")).toBeHidden();
  await panel.getByText("Thông tin kỹ thuật", { exact: true }).click();
  await expect(panel.getByLabel("Mã JSON-LD", { exact: true })).toContainText('"@graph"');
  await expect(panel.getByText("JSON-LD hợp lệ cho bản hiện tại.")).toBeVisible();
  await expect(panel.getByText("Đã gửi bản nháp WordPress.")).toBeVisible();
  const { items: [draft] } = await (await page.request.get(publications, { headers })).json();
  expect(draft.result.status).toBe("draft");
  const preview = panel.getByRole("region", { name: "Xem trước bài viết" });
  await expect(preview.locator(".publication-story h2[id^='folio-']").first()).toBeVisible();
  await expect(preview.getByText(/Nội dung có AI hỗ trợ/)).toHaveCount(1);
  // Legacy seed uses unbound markers, not a verified source mapping.
  await expect(preview.locator(".publication-story a[href^='#ref-']")).toHaveCount(0);
  await page.route("https://media.example/tra.jpg", (route) => route.fulfill({
    contentType: "image/gif", body: Buffer.from("R0lGODlhAQABAIABAAAAAP///yH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==", "base64"),
  }));
  await panel.getByText("Ảnh, chuyên mục, thẻ và liên kết (tùy chọn)", { exact: true }).click();
  await panel.getByLabel("ID ảnh có sẵn trong thư viện WordPress").fill("55");
  await panel.getByRole("button", { name: "Xem và chọn ảnh" }).click();
  await expect(preview.getByRole("img", { name: "Chén trà đặt trên bàn gỗ" })).toHaveCount(1);
  await panel.getByRole("button", { name: "Tải chuyên mục, thẻ và liên kết" }).click();
  await panel.getByRole("checkbox", { name: /^Trà/ }).check();
  await panel.getByRole("checkbox", { name: /^Thử trà/ }).check();
  await panel.getByRole("button", { name: "Xem lại trước khi đăng" }).click();
  const modal = page.getByRole("dialog");
  await expect(modal).toContainText("Mô tả ảnh: Chén trà đặt trên bàn gỗ");
  await expect(modal).toContainText("Chuyên mục: Trà");
  await expect(modal).toContainText("Thẻ: Thử trà");
  await modal.getByRole("textbox", { name: "Lý do xác nhận", exact: true }).fill("Đã kiểm tra đích giả lập");
  await modal.getByRole("button", { name: "Xác nhận đích và nội dung" }).click();
  await panel.getByRole("button", { name: "Gửi thao tác đã xác nhận" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Xác nhận gửi" }).click();
  const history = panel.getByRole("region", { name: "Lịch sử yêu cầu" });
  await expect(panel.getByRole("heading", { name: "Đã đăng công khai" })).toBeVisible();
  await history.getByText(/Lịch sử yêu cầu WordPress/).click();
  const publicJob = history.locator(".publication-job").filter({ has: page.getByRole("heading", { name: "Xuất bản", exact: true }) });
  await expect(publicJob.getByText("Hoàn tất", { exact: true })).toBeVisible();
  const { items } = await (await page.request.get(publications, { headers })).json();
  expect(items[1].result).toMatchObject({ remoteId: draft.result.remoteId, status: "publish" });
});

for (const scenario of ["invalid-schema", "uncertain", "blocked", "blocked-reviewer", "disconnected", "stale", "review-only"]) {
  test(`newsroom draft approval: ${scenario}`, async ({ page }) => {
    const asReviewer = scenario === "review-only" || scenario === "blocked-reviewer";
    const account = { username: `draft_${scenario.slice(0, 6)}_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
    expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
    expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
    const room = await (await page.request.post("/api/newsrooms", {
      data: { name: "Tòa soạn nháp", brand: { name: "Thương hiệu nháp", ...brandDetails } },
    })).json();
    const fixture = await page.request.post(`/api/__qa/newsroom-fixture?newsroom=${room.id}&scenario=${scenario}`);
    expect(fixture.ok()).toBeTruthy();
    const { articleId } = await fixture.json();
    const base = `/api/articles/${articleId}`;
    const headers = { "X-Folio-Newsroom": room.id };
    const getJobs = async () => (await (await page.request.get(`${base}/publication`, { headers })).json()).items;
    if (asReviewer) {
      const { revisionId } = await (await page.request.get(`${base}/submission`, { headers })).json();
      expect((await page.request.post(`${base}/submit`, { headers, data: { revisionId } })).ok()).toBeTruthy();
      const reviewer = { ...account, username: `review_${Date.now().toString(36)}` };
      expect((await page.request.post("/api/__qa/account", { data: reviewer })).status()).toBe(201);
      const invitation = await page.request.post(`/api/newsrooms/${room.id}/invitations`, {
        data: { username: reviewer.username, role: "reviewer" },
      });
      expect(invitation.status()).toBe(201);
      const { id } = await invitation.json();
      expect((await page.request.post("/api/auth/login", { data: reviewer })).ok()).toBeTruthy();
      expect((await page.request.post(`/api/newsrooms/invitations/${id}/respond`, { data: { decision: "accept" } })).ok()).toBeTruthy();
      expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
      expect((await page.request.put(`/api/newsrooms/${room.id}/members/${reviewer.username}`, {
        data: { role: "reviewer", canPublish: false },
      })).ok()).toBeTruthy();
      expect((await page.request.post("/api/auth/login", { data: reviewer })).ok()).toBeTruthy();
    }
    await page.goto(`/#newsrooms/${room.id}/articles/${articleId}`);
    await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
    const panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
    if (!asReviewer) await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
    await panel.getByLabel("Nhận xét quyết định").fill("Đã kiểm tra báo cáo mẫu");
    const approve = panel.getByRole("button", { name: "Duyệt nội dung", exact: true });
    if (scenario === "blocked" || scenario === "blocked-reviewer") {
      await panel.getByText(/mục cần xử lý trước khi duyệt/).click();
      await expect(panel.getByText("Thiếu nhãn AI.", { exact: true })).toBeVisible();
      if (asReviewer) {
        await expect(approve).toBeDisabled();
      } else {
        await approve.click();
        const internal = page.getByRole("dialog", { name: "Xác nhận duyệt nội bộ" });
        await expect(internal).toContainText("Thiếu nhãn AI.");
        await expect(internal).toContainText("Không gửi WordPress");
        await internal.getByRole("button", { name: "Quay lại" }).click();
        const submission = await (await page.request.get(`${base}/submission`, { headers })).json();
        expect(submission.decisions).toHaveLength(0);
        await expect(approve).toBeFocused();
        await approve.click();
        await internal.getByRole("button", { name: "Vẫn duyệt nội bộ" }).click();
        await expect(panel.getByText("Đã duyệt nội bộ, còn mục cần xử lý")).toBeVisible();
        await expect(panel.getByRole("button", { name: "Xem lại trước khi đăng" })).toHaveCount(0);
        await expect(approve).toBeDisabled();
        await page.reload();
        await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
        await expect(panel.getByText("Đã duyệt nội bộ, còn mục cần xử lý")).toBeVisible();
        await panel.getByText("Lịch sử quyết định", { exact: true }).click();
        await expect(panel.getByText(/Duyệt nội bộ\): Đã kiểm tra báo cáo mẫu/)).toBeVisible();
      }
      expect(await getJobs()).toHaveLength(0);
      return;
    }
    await approve.click();
    const modal = page.getByRole("dialog", { name: "Xác nhận duyệt nội dung" });
    if (scenario === "stale") {
      await page.route(`**${base}/decide`, async (route) => {
        const response = await route.fetch({ postData: { ...route.request().postDataJSON(), revisionId: "rev-old" } });
        await route.fulfill({ response });
      });
    }
    if (scenario === "review-only") await expect(modal).toContainText("không có quyền gửi bản nháp WordPress");
    const confirm = ["disconnected", "review-only"].includes(scenario) ? "Xác nhận duyệt" : "Xác nhận duyệt và gửi nháp";
    await modal.getByRole("button", { name: confirm, exact: true }).click();
    if (scenario === "stale") {
      await expect(modal.getByRole("alert")).toContainText("Phiên bản đã đổi");
      expect(await getJobs()).toHaveLength(0);
      return;
    }
    await expect(panel.getByText("Nội dung đã được duyệt cho bản hiện tại.")).toBeVisible();
    if (scenario === "uncertain") {
      await expect(panel.getByText(/Chưa rõ kết quả gửi bản nháp/)).toBeVisible();
      await expect(panel.getByRole("button", { name: "Xem lại trước khi đăng" })).toHaveCount(0);
      await panel.getByRole("button", { name: "Đối soát kết quả (chỉ đọc)" }).click();
      await expect(panel.getByText("Đã gửi bản nháp WordPress.")).toBeVisible();
      const jobs = await getJobs();
      expect(jobs).toHaveLength(1);
      expect(jobs[0]).toMatchObject({ state: "succeeded", attempt: 1, result: { status: "draft" } });
    } else {
      expect(await getJobs()).toHaveLength(0);
      if (scenario === "invalid-schema") {
        await expect(panel.getByText("Chưa gửi bản nháp WordPress: JSON-LD chưa hợp lệ.")).toBeVisible();
        await page.reload();
        await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
        await expect(panel.getByText("Chưa gửi bản nháp WordPress: JSON-LD chưa hợp lệ.")).toBeVisible();
      }
    }
  });
}

test("mobile Home slides its three drawers without extending the page", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 400, height: 658 });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const account = { username: `mobile_${Date.now().toString(36)}`, password: "Password123!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const created = await page.request.post("/api/newsrooms", { data: { name: "Tòa soạn điện thoại", brand: { name: "Thương hiệu điện thoại", ...brandDetails } } });
  expect(created.status()).toBe(201);
  await page.route("**/api/b04/inputs", route => route.fulfill({ json: [{
    key: "offline-prompts", origin: "authored_fixture", brand: { name: "Thương hiệu điện thoại" },
    prompt_set: JSON.parse(readFileSync("data/runtime/b04-trial-prompts.json", "utf8")),
  }] }));
  await page.goto("/#home");
  const profile = page.getByRole("button", { name: "Hồ sơ tòa soạn", exact: true });
  const activity = page.getByRole("button", { name: "Hoạt động", exact: true });
  const burger = page.getByRole("button", { name: "Mở thanh điều hướng", exact: true });
  const right = page.locator(".workspace-home-drawer");
  const left = page.locator(".ws-sidebar-drawer");
  await expect(profile).toBeVisible();
  await expect(page.getByLabel("Chủ đề bài viết", { exact: true })).toBeEnabled();
  await expect(page.getByText("Enter để tạo", { exact: true })).toHaveCount(0);
  const translate = (locator: typeof right) => locator.evaluate(element => {
    const transform = getComputedStyle(element).transform;
    return transform === "none" ? 0 : new DOMMatrixReadOnly(transform).m41;
  });
  const pageHeight = () => page.evaluate(() => document.documentElement.scrollHeight);
  const height = await pageHeight();
  expect(await translate(right)).toBeGreaterThan(0);
  expect(await translate(left)).toBeLessThan(0);

  await profile.click();
  const profileDrawer = page.getByRole("dialog", { name: "Hồ sơ tòa soạn", exact: true });
  await expect(profileDrawer.getByRole("button", { name: "Đóng bảng bên phải" })).toBeFocused();
  await expect(profileDrawer.getByRole("heading", { name: "Thành viên", exact: true })).toBeVisible();
  await expect.poll(() => translate(right)).toBe(0);
  expect((await profileDrawer.boundingBox())!.x).toBeGreaterThan(0);
  await page.screenshot({ path: testInfo.outputPath("profile-drawer-mobile.png") });
  await page.keyboard.press("Escape");
  await expect(profile).toBeFocused();
  await expect.poll(() => translate(right)).toBeGreaterThan(0);

  await activity.click();
  const activityDrawer = page.getByRole("dialog", { name: "Hoạt động", exact: true });
  await expect(activityDrawer.getByRole("heading", { name: "Hoạt động gần đây" })).toBeVisible();
  await activityDrawer.getByRole("button", {name: "Lịch nội dung", exact: true}).click();
  await expect(activityDrawer.getByRole("heading", { name: "Hoạt động gần đây" })).toHaveCount(0);
  await expect(activityDrawer.locator(".workspace-home-calendar")).toBeVisible();
  await expect.poll(() => translate(right)).toBe(0);
  await page.mouse.click(12, 300);
  await expect(activity).toBeFocused();
  await expect.poll(() => translate(right)).toBeGreaterThan(0);

  await burger.click();
  const navigation = page.getByRole("dialog", { name: "Thanh điều hướng di động" });
  await expect(navigation.getByRole("button", { name: "Đóng thanh điều hướng" })).toBeFocused();
  await expect.poll(() => translate(left)).toBe(0);
  expect((await navigation.boundingBox())!.x).toBe(0);
  await page.screenshot({ path: testInfo.outputPath("navigation-drawer-mobile.png") });
  await page.keyboard.press("Escape");
  await expect(burger).toBeFocused();
  await expect.poll(() => translate(left)).toBeLessThan(0);
  expect(await pageHeight()).toBe(height);
  const emptyTail = await page.locator(".composer-suggestions").evaluate(el =>
    document.documentElement.scrollHeight - Math.max(innerHeight, el.getBoundingClientRect().bottom + scrollY));
  expect(emptyTail).toBeLessThanOrEqual(24);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(400);

  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect.poll(() => right.evaluate(el => getComputedStyle(el).transitionDuration)).toBe("0s");
  await expect.poll(() => left.evaluate(el => getComputedStyle(el).transitionDuration)).toBe("0s");
});

test("notification popover stays by the bell on mobile and desktop", async ({ page }) => {
  const account = { username: `bell_${Date.now().toString(36)}`, password: "Password123!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const room = await page.request.post("/api/newsrooms", { data: { name: "Tòa soạn thử",
    brand: { name: "Thương hiệu thử", ...brandDetails } } });
  expect(room.ok()).toBeTruthy();
  await page.route("**/api/newsrooms/invitations", route => route.fulfill({ json: [{
    id: "example", newsroomName: "Tòa soạn thử", invitedBy: "test", role: "writer", canPublish: false,
  }] }));
  await page.setViewportSize({ width: 400, height: 658 });
  await page.goto("/#home");
  for (const width of [400, 1280]) {
    await page.setViewportSize({ width, height: 658 });
    const bell = page.getByRole("button", { name: /^Thông báo, 1 lời mời mới$/ });
    const popover = page.getByRole("dialog", { name: "Thông báo", exact: true });
    await bell.click();
    await expect(popover.getByRole("button", { name: "Từ chối", exact: true })).toBeVisible();
    await expect(popover).toHaveAttribute("popover", "auto");
    const box = (await popover.boundingBox())!;
    const anchor = (await bell.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width);
    expect(Math.min(Math.abs(box.y - anchor.y - anchor.height), Math.abs(anchor.y - box.y - box.height))).toBeLessThanOrEqual(12);
    await page.keyboard.press("Escape");
    await expect(popover).not.toBeVisible();
    await expect(bell).toBeFocused();
  }
});

test("empty Knowledge list and all tabs fit on a narrow phone", async ({ page }, testInfo) => {
  const account = { username: `knowledge_${Date.now().toString(36)}`, password: "Password123!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const response = await page.request.post("/api/newsrooms", { data: { name: "Tòa soạn nguồn",
    brand: { name: "Thương hiệu nguồn", ...brandDetails } } });
  expect(response.ok()).toBeTruthy();
  const room = await response.json();
  await page.route("**/api/research/manage/list**", route => route.fulfill({ json: { domains: [], urls: [], topics: [], articles: [] } }));
  await page.goto(`/#newsrooms/${room.id}/knowledge`);
  for (const width of [320, 400]) {
    await page.setViewportSize({ width, height: 658 });
    const tabs = page.getByRole("navigation", { name: "Kho tri thức", exact: true });
    await expect(tabs.getByRole("button", { name: "Tài liệu thương hiệu" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Thêm tài liệu", exact: true })).toBeVisible();
    await page.getByRole("button", { name: /^URL/ }).click();
    const empty = page.getByText("Chưa có tài liệu phù hợp", { exact: true });
    await expect(empty).toBeVisible();
    const box = (await empty.boundingBox())!;
    expect(Math.abs(box.x + box.width / 2 - width / 2)).toBeLessThanOrEqual(4);
    expect(await tabs.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
  }
  await page.screenshot({ path: testInfo.outputPath("knowledge-mobile.png") });
});


test("populated Knowledge tabs and controls stay inside the phone viewport", async ({ page }, testInfo) => {
  const account = { username: `knowledge_full_${Date.now().toString(36)}`, password: "Password123!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const response = await page.request.post("/api/newsrooms", { data: { name: "Tòa soạn tài liệu",
    brand: { name: "Thương hiệu nguồn", ...brandDetails } } });
  expect(response.ok()).toBeTruthy();
  const room = await response.json();
  const title = "Hồ sơ tài liệu dùng thử trên giao diện điện thoại";
  const host = "tailieu-thu-nghiem-ten-mien-dai.example.test";
  const article = { id: "test-article", title: "Chọn sản phẩm phù hợp cho nhu cầu sử dụng hằng ngày trong gia đình có trẻ nhỏ và người lớn tuổi" };
  await page.route("**/api/research/manage/list**", route => route.fulfill({ json: {
    urls: [{ id: "test-url", articleId: article.id, articleTitle: article.title, domain: host,
      title, categories: [], citations: [], sourceKind: "external_source", contentStatus: "ready", cited: true },
      { id: "test-url-2", articleId: article.id, articleTitle: article.title, domain: host,
        title: "Tài liệu dùng thử thứ hai có tiêu đề rất dài để xuống ba dòng trong một thẻ hẹp", categories: [], citations: [], sourceKind: "external_source", contentStatus: "ready", cited: false }],
    domains: [{ domain: host, categories: [], policyStatus: "allowlist", urlCount: 2, articleCount: 1, citingArticleIds: [article.id] }],
    articles: [article], topics: [],
  } }));
  await page.route("**/api/research/manage/stats**", route => route.fulfill({ json: {
    domains: [{ label: host, count: 1, records: [{ articleId: article.id, articleTitle: article.title }] }],
  } }));
  await page.route("**/api/research/manage/detail", route => route.fulfill({ json: { usedExcerpts: [], history: [] } }));
  await page.goto(`/#newsrooms/${room.id}/knowledge`);
  const tabs = page.getByRole("navigation", { name: "Kho tri thức", exact: true });
  for (const width of [320, 393, 430]) {
    await page.setViewportSize({ width, height: 852 });
    const aligned = async (selector: string) => {
      const item = page.locator(selector).first();
      await expect(item).toBeVisible();
      const box = (await item.boundingBox())!;
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(width + 1);
      expect(await item.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    };
    await tabs.getByRole("button", { name: "Danh sách tài liệu" }).click();
    await page.getByRole("button", { name: /^URL/ }).click();
    await expect(page.getByRole("button", { name: title, exact: true })).toBeVisible();
    await aligned(".source-page-header");
    const add = page.getByRole("button", { name: "Thêm tài liệu", exact: true });
    await expect(add).toHaveCount(1);
    const addBox = (await add.boundingBox())!;
    const switchBox = (await page.locator(".source-kind-tabs").boundingBox())!;
    expect(addBox.x).toBeGreaterThan(switchBox.x + switchBox.width);
    expect(Math.abs(addBox.y + addBox.height / 2 - switchBox.y - switchBox.height / 2)).toBeLessThan(2);
    await aligned(".source-toolbar-end");
    await aligned(".source-table-wrap");
    await page.getByRole("button", { name: "Chi tiết " + title, exact: true }).click();
    await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await page.getByRole("button", { name: /^Tên miền/ }).click();
    await expect(page.getByRole("button", { name: host, exact: true })).toBeVisible();
    await aligned(".source-table-wrap");
    const citations = page.getByRole("button", { name: `1 bài trích dẫn từ ${host}`, exact: true });
    await expect(citations).toBeVisible();
    const citationBox = (await citations.boundingBox())!;
    const hostBox = (await page.getByRole("button", { name: host, exact: true }).boundingBox())!;
    expect(Math.abs(citationBox.y - hostBox.y)).toBeLessThan(4);
    expect(citationBox.x).toBeGreaterThanOrEqual(hostBox.x + hostBox.width);
    const detailBox = (await page.getByRole("button", { name: "Chi tiết " + host, exact: true }).boundingBox())!;
    expect(detailBox.x).toBeGreaterThanOrEqual(citationBox.x + citationBox.width);
    if (width === 393) await page.screenshot({ path: testInfo.outputPath("knowledge-domains.png") });
    if (width === 393) {
      await citations.click();
      await expect(page.getByRole("heading", { name: `${host} (1)`, exact: true })).toBeVisible();
      await expect(page.getByRole("link", { name: article.title, exact: true })).toBeVisible();
    }
    await tabs.getByRole("button", { name: "Thống kê" }).click();
    await expect(add).toHaveCount(0);
    await expect(page.getByRole("button", { name: host + ": 1 bài" })).toBeVisible();
    await aligned(".source-stat-grid");
    await page.getByText("Bộ lọc thống kê", { exact: false }).first().click();
    await aligned(".source-view-popover");
    const filter = await page.locator(".source-view-menu > summary").boundingBox();
    const popover = await page.locator(".source-view-popover").boundingBox();
    expect(popover!.y).toBeGreaterThan(filter!.y + filter!.height);
    await page.getByRole("button", { name: "Xong", exact: true }).click();
    if (width === 393) await page.screenshot({ path: testInfo.outputPath("knowledge-stats.png") });
    await tabs.getByRole("button", { name: "Tài liệu thương hiệu" }).click();
    await expect(add).toHaveCount(0);
    await aligned(".source-shared-content");
    if (width === 393) await page.screenshot({ path: testInfo.outputPath("knowledge-brand.png") });
  }
  await page.setViewportSize({ width: 1280, height: 852 });
  await tabs.getByRole("button", { name: "Danh sách tài liệu" }).click();
  await page.getByRole("button", { name: /^URL/ }).click();
  const cards = page.locator(".source-data-table tbody tr");
  await expect(cards).toHaveCount(2);
  const firstCard = (await cards.first().boundingBox())!;
  const secondCard = (await cards.last().boundingBox())!;
  expect(secondCard.y).toBe(firstCard.y);
  expect(secondCard.x).toBeGreaterThan(firstCard.x + firstCard.width);
  await expect(cards.first().locator(".source-card-label").filter({ hasText: "Độ tin cậy" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(1280);
  // Wrapped titles must grow the card; a fixed cell height lets text spill over the next label.
  for (const tab of ["URL", "Tên miền"]) {
    await page.getByRole("button", { name: new RegExp(`^${tab}`) }).click();
    const clipped = await page.locator(".source-data-table tbody tr").evaluateAll(rows => rows.flatMap(row =>
      [row, ...row.querySelectorAll("td")].filter(el => el.scrollHeight > el.clientHeight + 1).map(el => el.textContent?.slice(0, 40))));
    expect(clipped, `${tab} cards clip their content`).toEqual([]);
  }
  await page.getByRole("button", { name: /^URL/ }).click();
  await page.screenshot({ path: testInfo.outputPath("knowledge-desktop-cards.png") });
  await page.getByRole("button", { name: "Chi tiết " + title, exact: true }).click();
  await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
});

test("account profile omits the shortcut reference on phone and desktop", async ({ page }) => {
  expect((await page.request.post("/api/auth/login", { data: { username: "user", password: "123" } })).ok()).toBeTruthy();
  await page.goto("/#profile");
  const profile = page.locator(".profile-page-container");
  for (const width of [393, 1280]) {
    await page.setViewportSize({ width, height: 852 });
    await expect(profile.getByRole("button", { name: "Hướng dẫn sử dụng" })).toHaveCount(0);
    await expect(profile.getByRole("button", { name: "Cài đặt tài khoản" })).toBeVisible();
    await expect(profile.getByRole("button", { name: "Đổi mật khẩu" })).toHaveCount(0);
    await expect(profile.getByRole("button", { name: "Đăng xuất" })).toBeVisible();
    await expect(profile.getByText("Phím tắt và điều hướng")).toHaveCount(0);
    await expect(profile.locator("kbd")).toHaveCount(0);
  }
});

test("profile updates its displayed account code and changes password with an email OTP", async ({ page }, testInfo) => {
  const username = `account_${Date.now().toString(36)}`;
  const email = `${username}@example.org`;
  const credentials = { username, password: "account-original123" };
  expect((await page.request.post("/api/auth/otp", { data: { email } })).ok()).toBeTruthy();
  const mailbox = async () => (await (await page.request.get("/api/__qa/otp", { params: { email } })).json()).otp;
  const OTP = await mailbox();
  expect((await page.request.post("/api/auth/register", {
    data: { ...credentials, email, displayName: "Tên cũ", otp: OTP },
  })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: credentials })).ok()).toBeTruthy();
  await page.setViewportSize({ width: 393, height: 852 });
  const created = await page.request.post("/api/newsrooms", { data: {
    name: "Tòa soạn xác thực", brand: { name: "Thương hiệu hồ sơ", ...brandDetails },
  } });
  expect(created.ok()).toBeTruthy();
  const { id } = await created.json();
  await page.goto(`/#newsrooms/${id}/profile`);
  const profile = page.locator(".profile-page-container");
  await expect(profile.getByRole("heading", { name: "Không gian làm việc" })).toBeVisible();
  await expect(profile.getByText("Bạn quản lý thành viên, hồ sơ và quy trình duyệt của tòa soạn.")).toHaveCount(0);
  const accountCard = profile.locator(".profile-user-card");
  const workCard = profile.locator(".profile-workspace-card");
  const mobileAccount = (await accountCard.boundingBox())!;
  const mobileWork = (await workCard.boundingBox())!;
  expect(mobileWork.y).toBeGreaterThan(mobileAccount.y + mobileAccount.height);
  await profile.getByRole("button", { name: "Cài đặt tài khoản", exact: true }).click();
  const edit = page.getByRole("dialog", { name: "Cài đặt tài khoản" });
  const code = `${username}.moi`;
  await edit.getByLabel("Tên hiển thị").fill("Tên mới");
  await edit.getByLabel("Mã tài khoản").fill(code);
  await edit.getByLabel("Mật khẩu hiện tại").fill(credentials.password);
  await edit.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(edit).toHaveCount(0);
  await expect(profile.getByText(`@${code}`, { exact: true })).toBeVisible();
  await expect(profile.getByRole("heading", { name: "Tên mới", exact: true })).toBeVisible();
  await page.reload();
  await expect(profile.getByText(`@${code}`, { exact: true })).toBeVisible();
  await profile.getByRole("button", { name: "Cài đặt tài khoản", exact: true }).click();
  const change = page.getByRole("dialog", { name: "Cài đặt tài khoản" });
  await change.getByRole("button", { name: "Đổi mật khẩu", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(1);
  await expect(change.getByText(email, { exact: true })).toBeVisible();
  await expect(change.getByLabel("Mật khẩu mới", { exact: true })).toHaveCount(0);
  const sendCode = change.getByRole("button", { name: "Gửi mã OTP" });
  const verify = change.getByRole("button", { name: "Xác nhận mật khẩu" });
  await expect(sendCode).toBeDisabled();
  await change.getByLabel("Mật khẩu hiện tại").fill("mật khẩu sai");
  await verify.click();
  await expect(change.getByRole("alert")).toContainText("Mật khẩu hiện tại không đúng");
  await expect(sendCode).toBeDisabled();
  await change.getByLabel("Mật khẩu hiện tại").fill(credentials.password);
  await verify.click();
  await expect(sendCode).toBeEnabled();
  await page.screenshot({ path: testInfo.outputPath("account-otp-mobile.png") });
  await sendCode.click();
  await expect(change.getByText("Đã gửi mã 6 số.", { exact: false })).toBeVisible();
  const codeFromEmail = await mailbox();
  const password = "Account-updated123!";
  await change.getByLabel("Mật khẩu mới", { exact: true }).fill(password);
  await change.getByLabel("Nhập lại mật khẩu mới", { exact: true }).fill(password);
  const save = change.getByRole("button", { name: "Lưu mật khẩu mới" });
  await change.getByLabel("Mã OTP").fill("12345");
  await expect(save).toBeDisabled();
  await change.getByLabel("Mã OTP").fill(codeFromEmail);
  await save.click();
  await expect(change).toHaveCount(0);
  await expect(profile.getByText("Đã đổi mật khẩu.", { exact: false })).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 852 });
  const desktopAccount = (await accountCard.boundingBox())!;
  const desktopWork = (await workCard.boundingBox())!;
  expect(desktopAccount.y).toBe(desktopWork.y);
  expect(Math.abs(desktopAccount.width - desktopWork.width)).toBeLessThan(2);
  expect(Math.abs(desktopAccount.height - desktopWork.height)).toBeLessThan(2);
  await page.screenshot({ path: testInfo.outputPath("account-desktop-balanced.png") });
  await expect(profile.getByText(`@${code}`, { exact: true })).toBeVisible();
  expect((await page.request.post("/api/auth/login", { data: { username: code, password: credentials.password } })).status()).toBe(401);
  expect((await page.request.post("/api/auth/login", { data: { username: code, password } })).ok()).toBeTruthy();
});
