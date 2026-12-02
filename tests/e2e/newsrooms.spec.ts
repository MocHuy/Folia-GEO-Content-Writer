import { test, expect, type Page } from "@playwright/test";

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

async function completeOnboarding(
  page: Page,
  { roomName, brandName, website = "https://tea.example/about" }: { roomName: string; brandName: string; website?: string },
) {
  const routePattern = "**/api/newsrooms/suggest/stream";
  await page.route(routePattern, async (route) => {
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
  await page.getByLabel("Website thương hiệu", { exact: true }).fill(website);
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  await page.getByLabel("Tên tòa soạn", { exact: true }).fill(roomName);
  await fillBrand(page, brandName);
  await page.getByRole("button", { name: "Tạo tòa soạn và bắt đầu", exact: true }).click();
  await expect(page).toHaveURL(/#newsrooms\/[a-f0-9]{32}$/);
  await page.unroute(routePattern);
}

test("newsroom shows the brand profile and saves and starts a content calendar", async ({ page }) => {
  const account = { username: `profile_${Date.now().toString(36)}`, password: "password123" };
  expect((await page.request.post("/api/auth/register", { data: account })).status()).toBe(201);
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
  const profile = page.getByRole("complementary", { name: "Hồ sơ thương hiệu" });
  await expect(profile).toContainText("Hiên Trà thử");
  await expect(profile).toContainText(brandDetails.audience);
  await expect(profile).toContainText("Tuyên bố chưa kiểm chứng");
  await expect(profile.getByRole("textbox")).toHaveCount(0);
  const table = page.getByRole("table");
  const profileBox = await profile.boundingBox();
  const tableBox = await table.boundingBox();
  expect(tableBox!.x + tableBox!.width).toBeLessThan(profileBox!.x);

  const schedule = page.getByRole("button", { name: "Lập lịch nội dung" });
  await schedule.click();
  const calendar = page.getByRole("dialog", { name: "Lập lịch nội dung" });
  await expect(calendar).toContainText("Tòa soạn chưa có bộ prompt UC-01");
  await page.keyboard.press("Escape");
  await expect(schedule).toBeFocused();
  await schedule.click();
  await calendar.getByRole("button", { name: "Mở Lọc trùng prompt" }).click();
  await expect(page).toHaveURL(new RegExp(`#newsrooms/${room.id}/prompt-dedup$`));
  await page.getByText("Nhập JSON B01/B03 mới và kiểm tra phía server").click();
  await page.getByRole("button", { name: "Điền mẫu B01/B03 viết sẵn" }).click();
  const savedPrompt = page.waitForResponse((response) =>
    response.url().endsWith("/api/b04/inputs") && response.request().method() === "POST");
  await page.getByRole("button", { name: "Kiểm tra và lưu phiên bản" }).click();
  expect((await savedPrompt).ok()).toBeTruthy();

  await page.goto(`/#newsrooms/${room.id}`);
  await schedule.click();
  await expect(calendar.getByLabel("Bộ prompt UC-01")).toContainText("Pha trà tại nhà");
  await calendar.getByLabel("Ngày bắt đầu", { exact: true }).first().click();
  const datePicker = calendar.getByRole("group", { name: "Ngày bắt đầu", exact: true });
  await datePicker.getByRole("button", { name: /^\d{4}-\d{2}-23$/ }).click();
  await datePicker.getByRole("button", { name: "Áp dụng", exact: true }).click();
  await calendar.getByLabel("Cách tạo bài").selectOption("demo");
  await calendar.getByRole("button", { name: "Lưu và xem lịch" }).click();
  await expect(calendar.getByRole("heading", { name: /^Tuần [1-4]$/ })).toHaveCount(4);
  await expect(calendar.getByRole("listitem")).toHaveCount(8);
  await expect(calendar).toContainText("Đã lưu · Dữ liệu mẫu · 8 bài");
  await page.keyboard.press("Escape");
  await expect(table.getByRole("row")).toHaveCount(2);
  await schedule.click();
  await expect(calendar.getByRole("listitem")).toHaveCount(8);
  await calendar.getByRole("button", { name: "Bắt đầu tạo 8 bài" }).click();
  await expect(calendar).toContainText("Đang tạo bài · Dữ liệu mẫu · 8 bài");
  await expect(calendar.getByRole("listitem").first()).toContainText(/Tìm nguồn|Đang xử lý|Chờ duyệt/);
  await page.keyboard.press("Escape");
  await expect(table.getByRole("row", { name: /Pha trà tại nhà cần chuẩn bị/ })).toBeVisible();

  await profile.getByRole("button", { name: "Chỉnh sửa" }).click();
  const settings = page.getByRole("dialog", { name: "Cài đặt tòa soạn" });
  await settings.getByLabel("Thông điệp thương hiệu").fill("Thử vị trà mỗi ngày");
  await settings.getByRole("button", { name: "Lưu hồ sơ" }).click();
  await expect(settings.getByText("Hồ sơ thương hiệu đã đồng bộ với máy chủ.")).toBeVisible();
  await settings.getByRole("button", { name: "Đóng" }).click();
  await expect(settings).toBeHidden();
  await expect(profile).toContainText("Thử vị trà mỗi ngày");

  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await expect(schedule).toBeVisible();
});

test("navigation keeps the main tools and the account shortcut", async ({ page }) => {
  await page.goto("/#articles");
  await page.getByLabel("Tài khoản", { exact: true }).fill("user");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  const articles = navigation.getByRole("button", { name: "Bài viết", exact: true });
  await expect(navigation).toBeVisible();
  await expect(articles).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("button", { name: "Trang chủ", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Câu hỏi khách hàng", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: /^Kho nguồn/ })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Lọc trùng prompt" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Thử nghiệm từ khóa" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Nhật ký hoạt động" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Tài liệu", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Thương hiệu", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Xem trước giao diện" })).toHaveCount(0);
  await page.goto("/#prompt-dedup");
  await expect(page).toHaveURL(/#prompt-dedup$/);
  await expect(page.getByLabel("Tập prompt và phiên bản đã lưu")).toBeVisible();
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
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(username);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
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
  await page.getByLabel("Website thương hiệu", { exact: true }).fill(website);
  await page.getByRole("button", { name: "Gần gũi, nhẹ nhàng", exact: true }).click();
  await page.getByRole("button", { name: "Tiếp tục", exact: true }).click();
  const sourcesToggle = page.getByRole("button", { name: /Phác thảo hồ sơ\s*Đã đọc 1 trang/ });
  await expect(sourcesToggle).toBeVisible();
  await sourcesToggle.click();
  await expect(page.getByRole("link", { name: "/about" })).toHaveAttribute("href", website);
  expect(await (await page.request.get("/api/newsrooms")).json()).toEqual([]);
  await page.getByLabel("Tên tòa soạn", { exact: true }).fill("Góc trà");
  await page.getByRole("button", { name: "Tạo tòa soạn và bắt đầu", exact: true }).click();
  await expect(page).toHaveURL(/#newsrooms\/[a-f0-9]{32}$/);
  await page.getByRole("navigation", { name: "Điều hướng tòa soạn" }).getByRole("button", { name: "Trang chủ", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Góc trà" })).toBeVisible();
  await expect(page.getByRole("link", { name: "tea.example" })).toHaveAttribute("href", website);

  await page.setViewportSize({ width: 360, height: 780 });
  await expect(page.getByRole("button", { name: "Mở thanh điều hướng" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});

test("home opens a branded newsroom and its writer finds the shared draft in collaboration", async ({ page }) => {
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...args: unknown[]) {
      if (type.startsWith("webgl") || type === "experimental-webgl") return null;
      return Reflect.apply(getContext, this, [type, ...args]);
    } as typeof getContext;
  });
  const suffix = Date.now().toString(36);
  const writer = `writer_${suffix}`;
  const owner = `owner_${suffix}`;

  await page.goto("/");
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  await expect(navigation).toHaveCount(0);
  const scene = page.frameLocator(".folia-experience iframe");
  await expect(scene.getByRole("heading", { level: 1 })).toContainText("Viết có căn cứ.");
  await scene.getByRole("link", { name: "Đăng nhập", exact: true }).first().click();
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(writer);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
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
  const writerHandle = await accountHandle.innerText();
  await expect(page.getByText("Thành viên", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Đăng xuất" }).click();

  await expect(scene.getByRole("heading", { level: 1 })).toContainText("Viết có căn cứ.");
  await scene.getByRole("link", { name: "Đăng nhập", exact: true }).first().click();
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(owner);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await completeOnboarding(page, { roomName: "Tòa soạn thử nghiệm", brandName: "Hiên Trà" });
  const newsroomHash = new URL(page.url()).hash;
  const newsroomId = newsroomHash.split("/")[1];
  const filters = page.getByRole("group", { name: "Lọc nhanh trạng thái" });
  await expect(page.getByRole("heading", { name: "Bạn muốn viết về chủ đề gì?" })).toBeVisible();
  await expect(filters).toHaveCount(0);
  const headers = { "X-Folio-Newsroom": newsroomId };
  const workspace = await page.request.get("/api/workspace", { headers });
  expect(await workspace.json()).toMatchObject({ brand: { name: "Hiên Trà", ...brandDetails }, articles: [] });
  await navigation.getByRole("button", { name: /^Kho nguồn/ }).click();
  const sources = page.getByRole("dialog", { name: "Nguồn tài liệu" });
  await expect(sources.getByText("Tòa soạn chưa có tài liệu")).toBeVisible();
  await sources.getByRole("button", { name: "Đóng", exact: true }).click();
  await page.getByRole("complementary", { name: "Hồ sơ thương hiệu" }).getByRole("button", { name: "Chỉnh sửa" }).click();
  const settings = page.getByRole("dialog", { name: "Cài đặt tòa soạn" });
  await expect(settings.getByLabel(/Giới thiệu thương hiệu/)).toHaveValue(brandDetails.description);
  await expect(settings.getByRole("tab", { name: "Kết nối WordPress" })).toBeVisible();
  await settings.getByRole("button", { name: "Đóng", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}$`));
  await page.getByLabel("Chủ đề bài viết", { exact: true }).fill("Bài cùng phát triển");
  await page.getByRole("button", { name: "Lưu nháp", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}/articles/[a-f0-9-]+$`));
  const articleHash = new URL(page.url()).hash;
  await expect(page.getByRole("tab", { name: "Kiểm tra và lịch sử" })).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "Quá trình làm bài" })).toBeVisible();
  await page.getByRole("button", { name: "Lịch sử", exact: true }).click();
  const history = page.getByRole("dialog", { name: "Lịch sử bài viết" });
  await history.getByRole("button", { name: "Phiên bản", exact: true }).click();
  const revisions = page.getByLabel("Xem bản đã lưu");
  await expect(revisions.locator("option")).toHaveCount(2);
  await revisions.selectOption({ index: 1 });
  await expect(page.getByText("Bản này chưa có nội dung.")).toBeVisible();
  await history.getByRole("button", { name: "Đóng", exact: true }).click();
  await expect(page.getByRole("button", { name: "Bắt đầu tạo bài" })).toBeDisabled();
  await expect(page.getByRole("region", { name: "Tiến độ tạo bài" })).toBeVisible();
  expect((await (await page.request.get(`/api/articles/${articleHash.split("/").at(-1)}`, { headers })).json()).engine).toBe("ai");
  await page.goto(`/${newsroomHash}`);
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}$`));
  await expect(filters.getByRole("button", { name: /Tất cả\s*1/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Bài cùng phát triển/ })).toBeVisible();

  const other = await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn riêng", brand: { name: "Thương hiệu riêng", ...brandDetails } },
  });
  expect(other.status()).toBe(201);
  const { id: otherId } = await other.json();
  await page.goto(`/#newsrooms/${otherId}`);
  await expect(page.getByRole("heading", { name: "Bạn muốn viết về chủ đề gì?" })).toBeVisible();
  await expect(filters).toHaveCount(0);
  await page.goBack();
  await expect(filters.getByRole("button", { name: /Tất cả\s*1/ })).toBeVisible();

  await navigation.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await page.getByRole("button", { name: "Thành viên", exact: true }).click();
  const members = page.getByRole("dialog", { name: "Thành viên tòa soạn" });
  await expect(members.getByText("@", { exact: true })).toBeVisible();
  const invitee = members.getByLabel("Tên tài khoản");
  await invitee.fill(writerHandle);
  await expect(invitee).toHaveValue(writer);
  const invitedRole = members.getByLabel("Vai trò khi tham gia");
  await expect(invitedRole).toHaveValue("writer");
  await expect(members.getByRole("checkbox")).toHaveCount(0);
  await invitedRole.selectOption({ label: "Người duyệt" });
  await expect(members.getByText("Duyệt, bình luận và đăng bài.")).toBeVisible();
  await invitedRole.selectOption({ label: "Biên tập trưởng" });
  await members.getByRole("button", { name: "Gửi lời mời" }).click();
  await expect(members.getByText(`Đã gửi lời mời cho ${writerHandle}. Đang chờ xác nhận.`)).toBeVisible();
  await expect(members.getByText(writer, { exact: true })).toHaveCount(0);
  await members.getByRole("button", { name: "Đóng", exact: true }).click();
  await page.goto(`/${articleHash}`);
  await expect(page.getByText(`Tạo bởi ${owner}`, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Giao bài", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: new RegExp(`Tài khoản ${owner}`, "i") }).click();
  await page.getByRole("menuitem", { name: "Đăng xuất" }).click();

  await expect(scene.getByRole("heading", { level: 1 })).toContainText("Viết có căn cứ.");
  await page.goto("/#newsrooms");
  await page.getByLabel("Tài khoản", { exact: true }).fill(writer);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Bắt đầu với thương hiệu của bạn" })).toBeVisible();
  await page.getByRole("button", { name: "Thông báo, 1 lời mời mới" }).click();
  const notifications = page.getByRole("dialog", { name: "Thông báo" });
  await expect(notifications).toContainText(owner);
  await expect(notifications).toContainText("Tòa soạn thử nghiệm");
  await expect(notifications).toContainText("Biên tập trưởng · Được đăng bài");
  await notifications.getByRole("button", { name: "Chấp nhận" }).click();
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}$`));
  await expect(page.getByRole("button", { name: "Tạo bài viết", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Thông báo", exact: true })).toBeVisible();
  await navigation.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await expect(page.getByRole("button", { name: "Thành viên", exact: true })).toHaveCount(0);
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
  await recent.getByRole("button", { name: /Bài cùng phát triển/ }).click();
  await expect(page).toHaveURL(new RegExp(`${articleHash}$`));
  await page.goto(`/#newsrooms/${otherId}`);
  await expect(page.getByRole("heading", { name: "Không mở được tòa soạn" })).toBeVisible();
  await expect(filters).toHaveCount(0);
});

test("newsroom owner reviews and publishes a labelled fixture", async ({ page }) => {
  const username = `solo_${Date.now().toString(36)}`;
  await page.goto("/#newsrooms");
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(username);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await completeOnboarding(page, { roomName: "Tòa soạn solo", brandName: "Thương hiệu solo" });
  const newsroomId = await page.evaluate((name) => sessionStorage.getItem(`folio.newsroom.${name}`), username);
  expect(newsroomId).toBeTruthy();
  const fixture = await page.request.post(`/api/__qa/newsroom-fixture?newsroom=${newsroomId}`);
  expect(fixture.ok()).toBeTruthy();
  const { articleId } = await fixture.json();
  await page.goto(`/#newsrooms/${newsroomId}/articles/${articleId}`);
  await expect(page.getByRole("tabpanel", { name: "Nội dung", exact: true }).getByText("Dữ liệu mẫu", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  const panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
  await panel.getByLabel("Nhận xét quyết định").fill("Đã kiểm tra báo cáo mẫu");
  await panel.getByRole("button", { name: "Duyệt nội dung", exact: true }).click();
  await expect(panel.getByText("Nội dung đã được duyệt cho bản hiện tại.")).toBeVisible();
  await panel.getByRole("button", { name: "Sinh và kiểm tra JSON-LD" }).click();
  await panel.getByLabel("Thao tác", { exact: true }).selectOption("publish");
  await panel.getByRole("button", { name: "Lập yêu cầu WordPress" }).click();
  await panel.getByRole("button", { name: "Xem và xác nhận đích" }).click();
  const modal = page.getByRole("dialog");
  await modal.getByLabel("Lý do xác nhận").fill("Đã kiểm tra đích giả lập");
  await modal.getByRole("button", { name: "Xác nhận đích và nội dung" }).click();
  await panel.getByRole("button", { name: "Gửi thao tác đã xác nhận" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Xác nhận gửi" }).click();
  const history = panel.getByRole("region", { name: "Lịch sử yêu cầu" });
  await expect(history.getByRole("heading", { name: "Xuất bản", exact: true })).toBeVisible();
  await expect(history.getByText("Hoàn tất", { exact: true })).toBeVisible();
});
