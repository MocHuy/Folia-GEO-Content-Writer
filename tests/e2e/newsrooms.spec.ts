import { test, expect, type Page } from "@playwright/test";

const brandDetails = {
  description: "Thương hiệu trà thảo mộc của nhóm",
  audience: "Người thích pha trà tại nhà",
  voice: "Gần gũi",
};

async function fillBrand(page: Page, name: string) {
  await page.getByLabel("Tên thương hiệu", { exact: true }).fill(name);
  await page.getByLabel("Giới thiệu thương hiệu", { exact: true }).fill(brandDetails.description);
  await page.getByLabel("Độc giả mục tiêu", { exact: true }).fill(brandDetails.audience);
  await page.getByLabel("Giọng văn", { exact: true }).fill(brandDetails.voice);
}

test("navigation keeps the main tools and the account shortcut", async ({ page }) => {
  await page.goto("/#articles");
  await page.getByLabel("Tài khoản", { exact: true }).fill("user");
  await page.getByLabel("Mật khẩu").fill("123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  const navigation = page.getByRole("navigation", { name: "Điều hướng chính" });
  const articles = navigation.getByRole("button", { name: "Bài viết", exact: true });
  await expect(page.getByRole("banner").getByRole("navigation", { name: "Điều hướng chính" })).toBeVisible();
  await expect(articles).toHaveAttribute("aria-current", "page");
  await navigation.getByText("Thêm", { exact: true }).click();
  const promptDedup = navigation.getByRole("button", { name: "Lọc trùng prompt" });
  await expect(promptDedup).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Thử nghiệm từ khóa" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Nhật ký hoạt động" })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Tài liệu", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Thương hiệu", exact: true })).toHaveCount(0);
  await expect(navigation.getByRole("button", { name: "Hồ sơ", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Xem trước giao diện" })).toHaveCount(0);
  await promptDedup.click();
  await expect(page).toHaveURL(/#prompt-dedup$/);
  const more = navigation.locator("summary");
  await expect(more).toHaveAttribute("data-active", "true");
  await page.getByRole("button", { name: "Xem hồ sơ cá nhân" }).click();
  await expect(page).toHaveURL(/#profile$/);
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
  await page.getByRole("button", { name: "Tải lại danh sách" }).click();
  await expect(page.getByRole("button", { name: "Tạo tòa soạn", exact: true })).toBeVisible();
  await navigation.getByRole("button", { name: "Hồ sơ", exact: true }).click();
  await expect(page.getByText("@user", { exact: true })).toBeVisible();
});

test("newsroom suggestion can be reviewed and edited before creation", async ({ page }) => {
  const username = `tea_${Date.now().toString(36)}`;
  await page.goto("/#newsrooms/new");
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(username);
  await page.getByLabel("Mật khẩu").fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  const website = "https://tea.example/about";
  await page.route("**/api/newsrooms/suggest", async (route) => {
    expect(route.request().postDataJSON()).toMatchObject({
      website, description: "Tụi mình viết về trà.", voice: "Gần gũi",
    });
    await route.fulfill({ json: {
      name: "Bàn biên tập Hiên Trà", brand: { name: "Hiên Trà", ...brandDetails },
      sourceUrl: website, origin: "fixture",
    } });
  });
  await page.getByLabel("Giới thiệu thương hiệu", { exact: true }).fill("Tụi mình viết về trà.");
  await page.getByLabel("Website", { exact: true }).fill(website);
  await page.getByLabel("Giọng văn", { exact: true }).fill("Gần gũi");
  await page.getByRole("button", { name: "Gợi ý bằng AI" }).click();
  await expect(page.getByRole("status")).toContainText("Gợi ý từ dữ liệu mẫu");
  await expect(page.getByRole("link", { name: "Website đã tham khảo" })).toHaveAttribute("href", website);
  expect(await (await page.request.get("/api/newsrooms")).json()).toEqual([]);
  await page.getByLabel("Tên tòa soạn", { exact: true }).fill("Góc trà");
  await page.getByRole("button", { name: "Tạo tòa soạn", exact: true }).click();
  await expect(page).toHaveURL(/#newsrooms\/[a-f0-9]{32}$/);
  await page.getByRole("navigation", { name: "Điều hướng chính" }).getByRole("button", { name: "Trang chủ" }).click();
  await expect(page.getByRole("heading", { name: "Góc trà" })).toBeVisible();
  await expect(page.getByRole("link", { name: "tea.example" })).toHaveAttribute("href", website);

  await page.setViewportSize({ width: 360, height: 780 });
  await expect(page.getByRole("banner").getByRole("navigation", { name: "Điều hướng chính" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
});

test("home opens a branded newsroom and its writer finds the shared draft in collaboration", async ({ page }) => {
  const suffix = Date.now().toString(36);
  const writer = `writer_${suffix}`;
  const owner = `owner_${suffix}`;

  await page.goto("/");
  const navigation = page.getByRole("navigation", { name: "Điều hướng chính" });
  await expect(navigation).toHaveCount(0);
  const homeActions = page.locator(".home-actions");
  await expect(homeActions.getByRole("button", { name: "Cộng tác" })).toBeVisible();
  await homeActions.getByRole("button", { name: "Mở tòa soạn" }).click();
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(writer);
  await page.getByLabel("Mật khẩu").fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Bắt đầu với tòa soạn" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Bắt đầu với tòa soạn" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Được mời vào tòa soạn?" })).toContainText(writer);
  await expect(page.getByRole("region", { name: "Hoạt động gần đây" })).toHaveCount(0);
  await page.getByRole("button", { name: "Xem bài mẫu", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Cách bảo quản trà thảo mộc tại nhà" })).toBeVisible();
  await expect(navigation).toBeVisible();
  await page.getByRole("button", { name: "← Trang chủ" }).click();
  await expect(homeActions).toHaveCount(0);
  await navigation.getByRole("button", { name: "Cộng tác", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Cộng tác" })).toBeVisible();
  await navigation.getByRole("button", { name: "Tòa soạn", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Tòa soạn của tôi" })).toBeAttached();
  await expect(page.getByLabel("Tên tòa soạn", { exact: true })).toHaveCount(0);
  await navigation.getByRole("button", { name: "Hồ sơ", exact: true }).click();
  await expect(page.getByText(`@${writer}`, { exact: true })).toBeVisible();
  await expect(page.getByText("Thành viên", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Đăng xuất" }).click();

  await homeActions.getByRole("button", { name: "Mở tòa soạn" }).click();
  await page.getByRole("button", { name: "Chưa có tài khoản? Đăng ký" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(owner);
  await page.getByLabel("Mật khẩu").fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await page.getByRole("button", { name: "Tạo tòa soạn đầu tiên", exact: true }).click();
  await expect(page).toHaveURL(/#newsrooms\/new$/);
  await page.getByRole("button", { name: "Tự điền hồ sơ" }).click();
  await page.getByLabel("Tên tòa soạn", { exact: true }).fill("Tòa soạn thử nghiệm");
  await fillBrand(page, "Hiên Trà");
  await page.getByRole("button", { name: "Tạo tòa soạn" }).click();
  await expect(page).toHaveURL(/#newsrooms\/[a-f0-9]{32}$/);
  const newsroomHash = new URL(page.url()).hash;
  const newsroomId = newsroomHash.split("/")[1];
  const filters = page.getByRole("group", { name: "Lọc nhanh trạng thái" });
  await expect(page.getByText("Tòa soạn chưa có bài viết", { exact: true })).toBeVisible();
  await expect(filters).toHaveCount(0);
  const headers = { "X-Folio-Newsroom": newsroomId };
  const workspace = await page.request.get("/api/workspace", { headers });
  expect(await workspace.json()).toMatchObject({ brand: { name: "Hiên Trà", ...brandDetails }, articles: [] });
  await page.getByRole("button", { name: /^Nguồn tài liệu/ }).click();
  const sources = page.getByRole("dialog", { name: "Nguồn tài liệu" });
  await expect(sources.getByText("Tòa soạn chưa có tài liệu")).toBeVisible();
  await sources.getByRole("button", { name: "Đóng", exact: true }).click();
  await page.getByRole("button", { name: "Cài đặt tòa soạn", exact: true }).click();
  const settings = page.getByRole("dialog", { name: "Cài đặt tòa soạn" });
  await expect(settings.getByLabel(/Giới thiệu thương hiệu/)).toHaveValue(brandDetails.description);
  await expect(settings.getByRole("tab", { name: "Kết nối WordPress" })).toBeVisible();
  await settings.getByRole("button", { name: "Đóng", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${newsroomHash}$`));
  await page.getByRole("button", { name: "Tạo bài viết", exact: true }).click();
  await page.getByPlaceholder("Ví dụ: Cách pha trà thảo mộc tại nhà").fill("Bài cùng phát triển");
  await page.getByRole("button", { name: "Lưu bản nháp" }).click();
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
  await page.getByRole("tab", { name: "Nội dung", exact: true }).click();
  await expect(page.getByRole("button", { name: "Bắt đầu tạo bài" })).toBeDisabled();
  await expect(page.getByRole("region", { name: "Tiến độ tạo bài" })).toBeVisible();
  expect((await (await page.request.get(`/api/articles/${articleHash.split("/").at(-1)}`, { headers })).json()).engine).toBe("ai");
  await expect(navigation.getByRole("button", { name: "Tòa soạn", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("button", { name: "Bài viết", exact: true })).toHaveCount(0);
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
  await expect(page.getByText("Tòa soạn chưa có bài viết", { exact: true })).toBeVisible();
  await expect(filters).toHaveCount(0);
  await page.goBack();
  await expect(filters.getByRole("button", { name: /Tất cả\s*1/ })).toBeVisible();

  await navigation.getByRole("button", { name: "Tòa soạn", exact: true }).click();
  const newsroomRow = page.locator(".newsrooms-row").filter({ hasText: "Tòa soạn thử nghiệm" });
  await newsroomRow.getByRole("button", { name: "Thành viên", exact: true }).click();
  await page.getByLabel("Thêm bằng tên tài khoản").fill(writer);
  await page.getByRole("button", { name: "Thêm người viết" }).click();
  await expect(page.getByText(writer, { exact: true })).toBeVisible();
  await page.goto(`/${articleHash}`);
  await expect(page.getByText(`Tạo bởi ${owner}`, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Giao bài", exact: true })).toHaveCount(0);
  await navigation.getByRole("button", { name: "Hồ sơ", exact: true }).click();
  await page.getByRole("button", { name: "Đăng xuất" }).click();

  await homeActions.getByRole("button", { name: "Cộng tác" }).click();
  await page.getByLabel("Tài khoản", { exact: true }).fill(writer);
  await page.getByLabel("Mật khẩu").fill("password123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.getByRole("button", { name: /Việc của tôi\s*1/ }).click();
  const shared = page.getByRole("region", { name: "Tòa soạn thử nghiệm" });
  await expect(shared.getByText(`Tạo bởi ${owner}`, { exact: false })).toBeVisible();
  await shared.getByRole("button", { name: /Bài cùng phát triển/ }).click();
  await expect(page).toHaveURL(new RegExp(`${articleHash}$`));
  await expect(page.getByRole("button", { name: "Tòa soạn thử nghiệm" })).toBeVisible();
  await page.evaluate((name) => sessionStorage.removeItem(`folio.newsroom.${name}`), writer);
  await page.reload();
  await expect(page.getByRole("button", { name: "Tòa soạn thử nghiệm" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Bài cùng phát triển", exact: true })).toBeAttached();
  await page.getByRole("button", { name: "Folia — về trang chủ" }).click();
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
  await page.getByLabel("Mật khẩu").fill("password123");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await page.getByRole("button", { name: "Tạo tòa soạn", exact: true }).click();
  await page.getByRole("button", { name: "Tự điền hồ sơ" }).click();
  await page.getByLabel("Tên tòa soạn", { exact: true }).fill("Tòa soạn solo");
  await fillBrand(page, "Thương hiệu solo");
  await page.getByRole("button", { name: "Tạo tòa soạn" }).click();
  await expect(page.getByRole("button", { name: "Tạo bài viết", exact: true })).toBeVisible();
  const newsroomId = await page.evaluate((name) => sessionStorage.getItem(`folio.newsroom.${name}`), username);
  expect(newsroomId).toBeTruthy();
  const fixture = await page.request.post(`/api/__qa/newsroom-fixture?newsroom=${newsroomId}`);
  expect(fixture.ok()).toBeTruthy();
  const { articleId } = await fixture.json();
  await page.goto(`/#newsrooms/${newsroomId}/articles/${articleId}`);
  await page.getByRole("tab", { name: "WordPress", exact: true }).click();
  const panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await expect(page.getByText("Dữ liệu mẫu", { exact: false }).first()).toBeVisible();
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
  await expect(panel.getByText("publish · Hoàn tất")).toBeVisible();
});
