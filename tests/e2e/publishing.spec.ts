import { test, expect, Page } from "@playwright/test";
async function login(page: Page, user: string) {
  await page.goto("/#articles");
  await page.locator("#login-username").fill(user);
  await page.locator("#login-password").fill("123");
  await page.locator("form button[type=submit]").click();
  await expect(page.locator("#login-username")).toHaveCount(0);
}
test.beforeEach(async ({ context }) => {
  await context.route("**/*", (route) => {
    const host = new URL(route.request().url()).hostname;
    return ["127.0.0.1", "localhost"].includes(host)
      ? route.continue()
      : route.abort();
  });
});

test("login, search, unsaved form, keyboard, permissions and mobile", async ({
  page,
}) => {
  await page.goto("/#articles");
  await page.locator("#login-username").fill("user");
  await page.locator("#login-password").fill("incorrect");
  await page.locator("form button[type=submit]").click();
  await expect(page.getByRole("alert")).toContainText(/Sai.*tài khoản.*mật khẩu/);
  await login(page, "user");
  await page
    .getByRole("textbox", { name: "Tìm bài viết", exact: true })
    .fill("qa-no-such-title-987");
  await expect(page.getByText("Không tìm thấy bài phù hợp")).toBeVisible();
  await page.getByRole("button", { name: "Tạo bài viết", exact: true }).click();
  await page
    .getByPlaceholder("Ví dụ: Cách pha trà thảo mộc tại nhà")
    .fill("QA chưa lưu nội dung");
  page.once("dialog", (d) => d.dismiss());
  await page.getByRole("button", { name: "Về bài viết", exact: true }).click();
  await expect(
    page.getByPlaceholder("Ví dụ: Cách pha trà thảo mộc tại nhà"),
  ).toHaveValue("QA chưa lưu nội dung");
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Về bài viết", exact: true }).click();
  await page.goto("/#profile");
  await page.keyboard.press("Control+k");
  await expect(
    page.getByRole("textbox", { name: "Tìm bài viết", exact: true }),
  ).toBeFocused();
  expect((await page.request.get("/api/admin/users")).status()).toBe(403);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("content approval -> markup -> target confirmation -> uncertain -> reconciliation", async ({
  page,
  browser,
}) => {
  await login(page, "user");
  await page.goto("/#articles/a1");
  await page.getByRole("tab", { name: "WordPress", exact: true }).click();
  const panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await expect(
    panel.getByRole("button", { name: "Sinh và kiểm tra JSON-LD" }),
  ).toBeDisabled();
  await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
  await expect(
    panel.getByText("Bản hiện tại đã gửi người duyệt."),
  ).toBeVisible();
  const reviewer = await browser.newContext({ baseURL: new URL(page.url()).origin });
  await reviewer.route("**/*", (r) =>
    ["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname)
      ? r.continue()
      : r.abort(),
  );
  const rp = await reviewer.newPage();
  await login(rp, "user2");
  await rp.goto("/#articles/a1");
  await rp.getByRole("tab", { name: "WordPress", exact: true }).click();
  const review = rp.getByRole("region", { name: "Duyệt và xuất bản" });
  await review
    .getByLabel("Nhận xét quyết định")
    .fill("Đã xem bản hiện tại và báo cáo fixture");
  await review
    .getByRole("button", { name: "Duyệt nội dung", exact: true })
    .click();
  await expect(
    review.getByText("Nội dung đã được duyệt cho bản hiện tại."),
  ).toBeVisible();
  await expect(
    panel.getByRole("button", { name: "Sinh và kiểm tra JSON-LD" }),
  ).toBeEnabled();
  await panel.getByRole("button", { name: "Sinh và kiểm tra JSON-LD" }).click();
  await expect(
    panel.getByText("JSON-LD hợp lệ cho bản hiện tại.", { exact: true }),
  ).toBeVisible();
  await panel.getByLabel("Thao tác", { exact: true }).selectOption("publish");
  await panel.getByRole("button", { name: "Lập yêu cầu WordPress" }).click();
  await expect(panel.getByText("publish · Chờ xác nhận đích")).toBeVisible();
  expect(
    (await (await page.request.get("http://127.0.0.1:3101/__qa/calls")).json())
      .writes,
  ).toBe(0);
  await expect(
    review.getByRole("button", { name: "Xem và xác nhận đích" }),
  ).toBeVisible();
  await review.getByRole("button", { name: "Xem và xác nhận đích" }).click();
  const modal = rp.getByRole("dialog");
  await expect(modal).toContainText("https://n5-example.wordpress.com");
  await modal
    .getByLabel("Lý do xác nhận")
    .fill("Đúng bản, đích và thao tác fixture");
  await modal
    .getByRole("button", { name: "Xác nhận đích và nội dung" })
    .click();
  await expect(
    review.getByRole("button", { name: "Gửi thao tác đã xác nhận" }),
  ).toBeVisible();
  await review
    .getByRole("button", { name: "Gửi thao tác đã xác nhận" })
    .click();
  await rp
    .getByRole("dialog")
    .getByRole("button", { name: "Xác nhận gửi" })
    .click();
  await expect(
    review.getByText("publish · Chưa rõ kết quả — cần đối soát"),
  ).toBeVisible();
  await expect(
    review.getByRole("button", { name: "Gửi thao tác đã xác nhận" }),
  ).toHaveCount(0);
  await review
    .getByRole("button", { name: "Đối soát kết quả (chỉ đọc)" })
    .click();
  await expect(review.getByText("publish · Hoàn tất")).toBeVisible();
  const calls = await (
    await rp.request.get("http://127.0.0.1:3101/__qa/calls")
  ).json();
  expect(calls.writes).toBe(1);
  expect(calls.realNetworkCalls).toBe(0);
  await rp.evaluate(() =>
    window.scrollTo(
      0,
      (document.getElementById("article-decision")?.offsetTop || 0) - 110,
    ),
  );
  await rp.screenshot({ path: ".local/e2e/publication-complete.png" });
  await rp.setViewportSize({ width: 390, height: 844 });
  await rp.evaluate(() =>
    window.scrollTo(0, document.documentElement.scrollHeight),
  );
  await rp.screenshot({ path: ".local/e2e/publication-mobile.png" });
  await reviewer.close();
});

test("reject, withdraw and pre-publication blockers remain authoritative", async ({
  page,
}) => {
  await login(page, "user");
  await page.goto("/#articles/e2e-reject");
  await page.getByRole("tab", { name: "WordPress", exact: true }).click();
  let panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
  await expect(
    panel.getByText("Bản hiện tại đã gửi người duyệt."),
  ).toBeVisible();
  await page.request.post("/api/auth/logout");
  await login(page, "user2");
  await page.goto("/#articles/e2e-reject");
  await page.getByRole("tab", { name: "WordPress", exact: true }).click();
  panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await panel
    .getByLabel("Nhận xét quyết định")
    .fill("Cần sửa trước khi gửi lại");
  await panel.getByRole("button", { name: "Trả về sửa" }).click();
  await expect(
    panel.getByText("user2 · reject: Cần sửa trước khi gửi lại"),
  ).toHaveCount(1);
  await page.request.post("/api/auth/logout");
  await login(page, "user");
  await page.goto("/#articles/e2e-reject");
  await page.getByRole("tab", { name: "WordPress", exact: true }).click();
  await panel.getByRole("button", { name: "Rút bản gửi duyệt" }).click();
  await expect(
    panel.getByRole("button", { name: "Gửi duyệt nội dung" }),
  ).toBeEnabled();
  await page.goto("/#articles/e2e-blocked");
  await page.getByRole("tab", { name: "WordPress", exact: true }).click();
  await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
  await page.request.post("/api/auth/logout");
  await login(page, "user2");
  await page.goto("/#articles/e2e-blocked");
  await page.getByRole("tab", { name: "WordPress", exact: true }).click();
  await panel
    .getByLabel("Nhận xét quyết định")
    .fill("Không thể duyệt khi thiếu nhãn");
  await expect(
    panel.getByRole("button", { name: "Duyệt nội dung", exact: true }),
  ).toBeDisabled();
  await panel.getByText(/mục cần xử lý trước khi duyệt/, { exact: true }).click();
  await expect(
    panel.getByText("Thiếu nhãn AI.", { exact: true }).first(),
  ).toBeVisible();
});
