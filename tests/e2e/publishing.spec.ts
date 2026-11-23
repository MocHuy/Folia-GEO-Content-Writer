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

test("admin opens a dedicated workspace and can inspect offline evaluation cases", async ({ page }) => {
  await page.route("**/api/admin/agents", (route) => route.fulfill({ json: {
    defaultModel: "model giả lập", models: ["model giả lập"], provider: null, webSearchConfigured: false,
    runningByNode: { editor: 2 }, failuresByNode: { "fact-check": 1 },
  } }));
  let started = false;
  let polls = 0;
  await page.route("**/api/admin/evaluations/editorial-model", (route) => {
    if (route.request().method() === "POST") {
      started = true;
      return route.fulfill({ status: 202, json: { started: true } });
    }
    if (!started) return route.fulfill({ json: { unavailable: null, progress: null, report: null } });
    if (polls++ === 0) return route.fulfill({ json: { progress: { completed: 0, total: 10 }, report: null } });
    return route.fulfill({ json: { progress: null, report: {
      runId: "stub-run", finishedAt: "2026-11-18T10:00:00Z", model: "model giả lập", providerCalls: 1,
      labelStatus: "proposed-for-team-review", error: null, total: 1, agreement: { matched: 1, total: 1 },
      detected: { matched: 0, total: 1 }, cases: [{
        id: "uc05-02", title: "Kết quả chấm đèn bàn", score: 75, verdict: "revise", expectedVerdict: "revise",
        checks: [{ ruleId: "geo-direct-answer", passed: false, expectedPassed: false, location: "content.0.paragraphs.1",
          expectedLocation: "content.0.paragraphs.0", message: "Chấm giả lập.", suggestion: "Trả lời ở đầu mục." }],
      }],
    } } });
  });
  let showCalendarReport = false;
  let calendarStarted = false;
  let calendarPolls = 0;
  let calendarStatusAvailable = false;
  await page.route("**/api/admin/evaluations/calendar-model", (route) => {
    if (route.request().method() === "POST") {
      calendarStarted = true;
      return route.fulfill({ status: 202, json: { started: true } });
    }
    if (!calendarStarted) {
      if (!calendarStatusAvailable)
        return route.fulfill({ status: 404, json: { error: "Không tìm thấy đường dẫn." } });
      return route.fulfill({ json: { unavailable: null, progress: null, report: null } });
    }
    if (calendarPolls++ === 0) return route.fulfill({ json: { progress: { completed: 1, total: 2 }, report: null } });
    return route.fulfill({ json: { progress: null, report: {
      finishedAt: "2026-11-18T10:00:00Z", model: "model giả lập", providerCalls: 2, error: null,
      cases: [{ id: "deleted", title: "Phiên sau khi xóa ghi nhớ A", notes: ["Giữ câu kết."],
        paragraph: "Rửa dụng cụ trước khi pha.", passed: false,
        checks: [{ label: "Kết đoạn theo ghi nhớ B", expected: "Kết thúc bằng · Hãy thử với dụng cụ sẵn có.", passed: false }],
      }],
    } } });
  });
  await page.route("**/api/admin/evaluations", (route) => route.fulfill({ json: {
    updatedAt: "2026-11-18T10:00:00Z",
    report: {
      retrieval: { cases: [{ id: "r1", hit: true }] },
      claims: { cases: [{ id: "c1", gold: "supported", predicted: "unverifiable" }] },
      writer: { cases: [] },
      injection: { cases: [], publishToolDenied: true },
      ...(showCalendarReport && { calendar: { cases: [
        { id: "calendar-restarts", title: "Tiếp tục từ checkpoint khi mở lại giữa bài 3", passed: true },
        { id: "calendar-forgets", title: "Phiên tiếp theo bỏ qua quy tắc đã xóa", passed: false,
          scenario: "Lưu A và B rồi xóa A.",
          checks: [{ label: "Ghi nhớ nhận được", expected: "B", actual: "A và B", passed: false }],
        },
      ] } }),
      editorial: { cases: [{
        id: "uc05-02", title: "Đặt đèn bàn để dễ đọc tài liệu", excerpt: "Cách thử vị trí đèn",
        expectedVerdict: "revise", passed: true, expectedRules: [], foundRules: [],
        seededFindings: [{ rule_id: "geo-direct-answer", method: "llm", location: "content.0.paragraphs.0",
          reason: "Đoạn đầu hứa giải thích sau.", excerpt: "Phần sau sẽ đi vào cách làm." }],
      }] },
    },
  } }));

  await login(page, "admin");
  await expect(page).toHaveURL(/#admin\/users$/);
  const nav = page.getByRole("navigation", { name: "Điều hướng chính" });
  await expect(nav.getByRole("button")).toHaveCount(4);
  await expect(nav.getByRole("button", { name: "Tòa soạn" })).toHaveCount(0);
  await expect(page.getByText("Bắt đầu với tòa soạn")).toHaveCount(0);
  await page.getByRole("searchbox", { name: "Tìm tài khoản" }).fill("user2");
  await expect(page.getByRole("row", { name: /user2/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /admin/i })).toHaveCount(0);

  await nav.getByRole("button", { name: "Quản lý agent" }).click();
  await expect(page).toHaveURL(/#admin\/agents$/);
  const agents = page.getByRole("region", { name: "Quản lý agent" });
  await expect(agents.getByRole("rowheader")).toHaveText(["Bé Tiêu", "Bé Mè", "Bé Gạo", "Bé Đậu", "Bé Cám"]);
  await expect(agents.getByRole("status")).toContainText("model giả lập");
  await expect(agents.getByRole("row", { name: /Bé Cám/ }).getByRole("cell")).toHaveText(["Rà soát biên tập", "2", "0", "UC-05"]);
  await expect(agents.getByRole("row", { name: /Bé Đậu/ }).getByRole("cell")).toHaveText(["Kiểm chứng", "0", "1", "UC-04"]);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.setViewportSize({ width: 1280, height: 800 });
  await agents.getByRole("link", { name: "Xem đánh giá UC-05 của Bé Cám" }).click();
  await expect(page).toHaveURL(/#admin\/evaluations\/UC-05$/);
  await expect(page.getByRole("region", { name: "Chi tiết UC-05" })).toBeVisible();
  await page.getByRole("button", { name: "Đóng chi tiết" }).click();
  await expect(page).toHaveURL(/#admin\/evaluations$/);

  await nav.getByRole("button", { name: "Nhật ký lỗi" }).click();
  await expect(page.getByText("Chưa ghi nhận lỗi.")).toBeVisible();
  await nav.getByRole("button", { name: "Đánh giá UC" }).click();
  await expect(page.getByRole("button", { name: /^UC-/ })).toHaveCount(11);
  await expect(page.getByRole("row", { name: /UC-05/ })).toContainText("1/1 khớp luật");
  await page.getByRole("row", { name: /UC-04/ }).getByText("Có ca kiểm chứng offline").click();
  const verification = page.getByRole("region", { name: "Chi tiết UC-04" });
  await expect(verification.getByRole("row", { name: /c1/ })).toContainText("Trượt");
  await expect(verification.locator("time")).toHaveAttribute("datetime", "2026-11-18T10:00:00Z");
  const table = await page.getByRole("table").first().boundingBox();
  const details = await verification.boundingBox();
  expect(details!.x).toBeGreaterThan(table!.x + table!.width);
  const domain = page.getByRole("combobox", { name: "Nghiệp vụ" });
  await expect(domain.locator("option")).toHaveText([
    "Tất cả nghiệp vụ", "Thương hiệu và AI Visibility", "Tìm nguồn và kiểm chứng",
    "Soạn thảo và làm mới bài", "Biên tập và vòng đời bài viết", "JSON-LD và xuất bản",
  ]);
  await domain.selectOption({ label: "Biên tập và vòng đời bài viết" });
  await expect(page.getByRole("button", { name: /^UC-/ })).toHaveCount(2);
  await page.getByRole("button", { name: /^UC-05/ }).click();
  const editorial = page.getByRole("region", { name: "Chi tiết UC-05" });
  await expect(editorial).toContainText("Đo model trên 10 bài");
  await expect(editorial).not.toContainText("N6.4");
  await editorial.getByText("Đặt đèn bàn để dễ đọc tài liệu", { exact: false }).click();
  await expect(editorial.getByText("Phần sau sẽ đi vào cách làm.", { exact: true })).toBeVisible();
  await expect(editorial.getByText(/content\.0\.paragraphs\.0 · Cần model đọc hiểu/)).toBeVisible();
  const runModel = editorial.getByRole("button", { name: "Chạy đánh giá với Bé Cám" });
  await expect(editorial.getByText("Chưa có lượt đánh giá bằng model.")).toBeVisible();
  expect(started).toBe(false);
  await runModel.click();
  await expect(editorial.getByText("Bé Cám đã chấm 0/10 bài…")).toBeVisible();
  await expect(runModel).toBeDisabled();
  await editorial.getByText(/Kết quả chấm đèn bàn/).click();
  await expect(editorial.getByText(/geo-direct-answer.*Lệch kỳ vọng/)).toBeVisible();
  await page.getByRole("button", { name: /^UC-09/ }).click();
  const calendar = page.getByRole("region", { name: "Chi tiết UC-09" });
  await expect(calendar).toContainText("Dừng rồi tiếp tục một lịch nhiều bài");
  await expect(calendar).toContainText("Chưa có kết quả đánh giá.");
  showCalendarReport = true;
  await page.getByRole("button", { name: "Tải lại", exact: true }).click();
  await expect(page.getByRole("row", { name: /UC-09/ })).toContainText("1/2 đạt");
  await calendar.getByText(/Tiếp tục từ checkpoint/).click();
  await expect(calendar.getByText(/Báo cáo cũ chỉ có kết quả tổng/)).toBeVisible();
  await expect(calendar.getByText("Lưu A và B rồi xóa A.")).toBeHidden();
  await calendar.getByText(/bỏ qua quy tắc đã xóa/).click();
  await expect(calendar.getByText("Lưu A và B rồi xóa A.")).toBeVisible();
  await expect(calendar.getByRole("row", { name: /Ghi nhớ nhận được/ }).getByRole("cell")).toHaveText([
    "Ghi nhớ nhận được", "B", "A và B", "Trượt",
  ]);
  await expect(calendar).toContainText("0 lượt gọi model");
  const runCalendarModel = calendar.getByRole("button", { name: "Chạy đánh giá với model" });
  await expect(calendar.getByRole("alert")).toHaveText("Không tìm thấy đường dẫn.");
  await expect(runCalendarModel).toBeDisabled();
  calendarStatusAvailable = true;
  await calendar.getByRole("button", { name: "Tải lại trạng thái" }).click();
  await expect(calendar.getByRole("alert")).toHaveCount(0);
  await expect(runCalendarModel).toBeEnabled();
  expect(calendarStarted).toBe(false);
  await runCalendarModel.click();
  await expect(calendar.getByText("Đã kiểm 1/2 bản thảo…")).toBeVisible();
  await expect(runCalendarModel).toBeDisabled();
  await calendar.getByText("Phiên sau khi xóa ghi nhớ A").click();
  await expect(calendar.getByText("Rửa dụng cụ trước khi pha.")).toBeVisible();
  await expect(calendar.getByText(/Kết đoạn theo ghi nhớ B.*Trượt/)).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Điều hướng giới thiệu" })).toBeVisible();
  await login(page, "user");
  await page.goto("/#admin/evaluations");
  await expect(page.getByRole("alert")).toContainText("Trang dành cho quản trị viên");
  expect((await page.request.get("/api/admin/evaluations")).status()).toBe(403);
  expect((await page.request.get("/api/admin/agents")).status()).toBe(403);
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
