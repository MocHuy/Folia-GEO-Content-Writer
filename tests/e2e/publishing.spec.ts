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
  let editorialModelStarts = 0;
  await page.route("**/api/admin/evaluations/editorial-model", (route) => {
    if (route.request().method() === "POST") editorialModelStarts += 1;
    return route.fulfill({ json: { unavailable: null, progress: null, report: null } });
  });
  let showCalendarReport = false;
  let calendarStarted = false;
  let calendarPolls = 0;
  let calendarLiveRequests = 0;
  let calendarStatusAvailable = false;
  await page.route("**/api/admin/evaluations/calendar-model", (route) => {
    calendarLiveRequests += 1;
    if (route.request().method() === "POST") {
      calendarStarted = true;
      return route.fulfill({ status: 202, json: { started: true } });
    }
    if (!calendarStarted) {
      if (!calendarStatusAvailable)
        return route.fulfill({ status: 404, json: { error: "Không tìm thấy đường dẫn." } });
      return route.fulfill({ json: { unavailable: null, progress: null, report: null } });
    }
    if (calendarPolls++ === 0) return route.fulfill({ json: { progress: { completed: 1, total: 3 }, report: null } });
    return route.fulfill({ json: { progress: null, report: {
      finishedAt: "2026-11-18T10:00:00Z", model: "model giả lập", total: 3, providerCalls: 3, error: null,
      cases: [
        { id: "retained", title: "Phiên sau khi lưu ghi nhớ", notes: ["Giữ câu mở và câu kết."],
          paragraph: "Hẹn nhau bên ấm trà. Dùng nước sạch. Hãy thử với dụng cụ sẵn có. [2]", passed: true,
          checks: [
            { label: "Đoạn mở bắt đầu theo ghi nhớ A", expected: "Hẹn nhau bên ấm trà.", actual: "Hẹn nhau bên ấm trà.", passed: true },
            { label: "Đoạn mở kết thúc theo ghi nhớ B", expected: "Hãy thử với dụng cụ sẵn có.", actual: "Hãy thử với dụng cụ sẵn có.", passed: true },
          ] },
        { id: "deleted", title: "Phiên sau khi xóa ghi nhớ A", notes: ["Giữ câu kết."],
          paragraph: "Rửa dụng cụ trước khi pha.", passed: false,
          checks: [{ label: "Kết đoạn theo ghi nhớ B", expected: "Hãy thử với dụng cụ sẵn có.",
            actual: "Chọn cốc sạch.", passed: false }] },
      ],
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
        { id: "calendar-process-restart", title: "Tắt tiến trình khi đang viết bài 3/8", passed: true,
          scenario: "Tắt backend mẫu giữa bước viết.",
          checks: [{ label: "ID không đổi", expected: "Bài 3", actual: "Bài 3", passed: true }],
          comparison: [{ label: "Đoạn mở", before: "Trong worker", after: "Bản thảo cuối" }] },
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
  await expect(agents.getByRole("rowheader")).toHaveText(["Bé Tiêu", "Bé Bắp", "Bé Mè", "Bé Gạo", "Bé Đậu", "Bé Cám"]);
  await expect(agents.getByRole("status")).toContainText("model giả lập");
  await expect(agents.getByRole("row", { name: /Bé Cám/ }).getByRole("cell")).toHaveText(["Rà soát biên tập", "2", "0", "UC-05"]);
  await expect(agents.getByRole("row", { name: /Bé Đậu/ }).getByRole("cell")).toHaveText(["Kiểm chứng", "0", "1", "UC-04"]);
  const agentColumn = agents.getByRole("columnheader", { name: "Agent", exact: true });
  const taskColumn = agents.getByRole("columnheader", { name: "Nhiệm vụ", exact: true });
  const evaluationLink = agents.getByRole("link", { name: "Xem đánh giá UC-05 của Bé Cám" });
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    expect((await taskColumn.boundingBox())!.width, `${width}px: cột Nhiệm vụ rộng hơn Agent`)
      .toBeGreaterThan((await agentColumn.boundingBox())!.width);
    expect(await agents.locator(".table-scroll").evaluate((el) => el.scrollWidth - el.clientWidth), `${width}px: bảng không tràn`)
      .toBeLessThanOrEqual(0);
    const link = (await evaluationLink.boundingBox())!;
    const frame = (await agents.locator(".table-scroll").boundingBox())!;
    expect(link.x + link.width).toBeLessThanOrEqual(frame.x + frame.width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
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
  await expect(page.getByRole("row", { name: /UC-05/ }).getByRole("cell", { name: /1\/1 khớp luật offline/ })).toBeVisible();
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
  await expect(editorial).toContainText("So model với nhãn chấm tay");
  await expect(editorial).not.toContainText("N6.4");
  await editorial.getByText("Đặt đèn bàn để dễ đọc tài liệu", { exact: false }).click();
  await expect(editorial.getByText("Phần sau sẽ đi vào cách làm.", { exact: true })).toBeVisible();
  await expect(editorial.getByText(/content\.0\.paragraphs\.0, cần model đọc hiểu/)).toBeVisible();
  await expect(editorial.getByRole("link", { name: "Mở trang chấm bài" })).toHaveAttribute("href", "#admin/evaluations/UC-05/bai/uc05-05");
  await expect(editorial.getByRole("button", { name: /chấm.*Bé Cám/i })).toHaveCount(0);
  expect(editorialModelStarts).toBe(0);
  await page.getByRole("button", { name: /^UC-09/ }).click();
  const calendar = page.getByRole("region", { name: "Chi tiết UC-09" });
  await expect(calendar).toContainText("Dừng rồi tiếp tục một lịch nhiều bài");
  await expect(calendar).toContainText("Chưa có kết quả đánh giá.");
  showCalendarReport = true;
  await page.getByRole("button", { name: "Tải lại", exact: true }).click();
  await expect(page.getByRole("row", { name: /UC-09/ })).toContainText("2/3 đạt");
  await calendar.getByText("Tắt tiến trình khi đang viết bài 3/8").click();
  const comparison = calendar.getByRole("table", { name: "Đối chiếu khi khởi động lại" });
  await expect(comparison.getByRole("columnheader")).toHaveText(["Nội dung", "Trước khi tắt", "Sau khi mở lại"]);
  await expect(comparison.getByRole("row", { name: /Đoạn mở/ })).toHaveText(/Trong worker.*Bản thảo cuối/);
  await calendar.getByText("Tắt tiến trình khi đang viết bài 3/8").click();
  await calendar.getByText(/Tiếp tục từ checkpoint/).click();
  await expect(calendar.getByText(/Báo cáo cũ chỉ có kết quả tổng/)).toBeVisible();
  await expect(calendar.getByText("Lưu A và B rồi xóa A.")).toBeHidden();
  await calendar.getByText(/bỏ qua quy tắc đã xóa/).click();
  await expect(calendar.getByText("Lưu A và B rồi xóa A.")).toBeVisible();
  await expect(calendar.getByRole("row", { name: /Ghi nhớ nhận được/ }).getByRole("cell")).toHaveText([
    "Ghi nhớ nhận được", "B", "A và B", "Trượt",
  ]);
  await expect(calendar).toContainText("0 lượt gọi model");
  expect(calendarLiveRequests).toBe(0);
  await expect(calendar.getByRole("button", { name: "Chạy đánh giá với model" })).toHaveCount(0);
  await calendar.getByRole("link", { name: "Mở trang đối chiếu ghi nhớ" }).click();
  await expect(page).toHaveURL(/#admin\/evaluations\/UC-09\/ghi-nho$/);
  const memory = page.getByRole("region", { name: "Đối chiếu ghi nhớ UC-09" });
  const sidebar = memory.getByRole("complementary", { name: "Kết quả kiểm ghi nhớ" });
  const runCalendarModel = sidebar.getByRole("button", { name: "Chạy đánh giá với model" });
  await expect(sidebar.getByRole("alert")).toHaveText("Không tìm thấy đường dẫn.");
  await expect(runCalendarModel).toBeDisabled();
  calendarStatusAvailable = true;
  await sidebar.getByRole("button", { name: "Tải lại trạng thái" }).click();
  await expect(sidebar.getByRole("alert")).toHaveCount(0);
  await expect(runCalendarModel).toBeEnabled();
  expect(calendarStarted).toBe(false);
  await runCalendarModel.click();
  await expect(sidebar.getByText("Đã kiểm 1/3 bản thảo…")).toBeVisible();
  await expect(runCalendarModel).toBeDisabled();
  const excerpt = memory.getByRole("article");
  await expect(sidebar.getByRole("combobox", { name: "Phiên kiểm tra" })).toHaveValue("retained");
  const ending = excerpt.getByRole("button", { name: "Hãy thử với dụng cụ sẵn có." });
  await expect(ending).toHaveAttribute("data-source", "passed");
  await ending.click();
  await expect(sidebar.locator("#uc09-memory-check")).toContainText("Đoạn mở kết thúc theo ghi nhớ B");
  await expect(excerpt).toContainText("[2]");
  expect((await sidebar.boundingBox())!.x).toBeGreaterThan((await excerpt.boundingBox())!.x);
  await sidebar.getByRole("button", { name: "Phiên tiếp theo" }).click();
  await expect(excerpt).toContainText("Rửa dụng cụ trước khi pha.");
  await sidebar.getByRole("button", { name: /Kết đoạn theo ghi nhớ B.*Trượt/ }).click();
  await expect(sidebar.locator("#uc09-memory-check")).toContainText("Chọn cốc sạch.");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await expect(
    page.frameLocator(".folia-experience iframe").getByRole("heading", { level: 1 }),
  ).toContainText("Viết có căn cứ.");
  await login(page, "user");
  await page.goto("/#admin/evaluations");
  await expect(page.getByRole("alert")).toContainText("Trang dành cho quản trị viên");
  expect((await page.request.get("/api/admin/evaluations")).status()).toBe(403);
  expect((await page.request.get("/api/admin/agents")).status()).toBe(403);
});

test("article activity shows the saved calendar recovery event", async ({ page }) => {
  const message = "Máy chủ đã khởi động lại. Tiếp tục viết bản thảo cho bài 3/8 từ mốc đã lưu.";
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    const workspace = await response.json();
    const article = workspace.articles?.find((item: { id: string }) => item.id === "a1");
    if (article) article.trace.push({
      id: "calendar-recovery-test", node: "calendar-recovery", kind: "recovery",
      at: "2026-11-23T05:00:00Z", activityId: article.activityId, message,
    });
    await route.fulfill({ response, json: workspace });
  });
  await login(page, "user");
  await page.goto("/#articles/a1");
  await page.getByRole("tab", { name: "Trao đổi" }).click();
  const event = page.getByRole("list", { name: "Trao đổi trong tòa soạn" }).getByRole("listitem")
    .filter({ hasText: message });
  await expect(event.getByText("Hệ thống", { exact: true })).toBeVisible();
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
    .getByLabel("Chủ đề bài viết", { exact: true })
    .fill("QA chưa lưu nội dung");
  page.once("dialog", (d) => d.dismiss());
  await page.getByRole("button", { name: "Về bài viết", exact: true }).click();
  await expect(
    page.getByLabel("Chủ đề bài viết", { exact: true }),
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

test("WordPress shows the next step for a blocked article on desktop and mobile", async ({ page }, testInfo) => {
  const destinationUrl = `https://example.wordpress.com/${"long-destination-".repeat(12)}`;
  const longIssue = "EditorReview thiếu các trường group/method/location/message/suggestion cho v2.";
  await page.route("**/api/articles/e2e-blocked/submission", async (route) => {
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({ response });
    const submission = await response.json();
    submission.contentGateReasons.push(longIssue);
    await route.fulfill({ response, json: submission });
  });
  await page.route("**/api/wordpress", (route) => route.fulfill({ json: {
    configured: true, connected: false, publishSiteUrl: destinationUrl,
  } }));
  await page.route("**/api/wordpress/publication-config", (route) => route.fulfill({ json: {
    ready: false, site: null,
  } }));
  await login(page, "user");
  await page.goto("/#articles/e2e-blocked");
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  const panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  const destination = panel.getByRole("region", { name: "Website đích" });
  const conditions = panel.getByRole("region", { name: "Điều kiện xuất bản" });
  const request = panel.getByRole("region", { name: "Yêu cầu WordPress" });
  await expect(destination.getByText("Chưa cấp quyền", { exact: true })).toBeVisible();
  await expect(destination.getByRole("link", { name: destinationUrl })).toHaveAttribute("href", destinationUrl);
  await expect(conditions.getByText("Cần xử lý", { exact: true })).toBeVisible();
  await expect(request.getByRole("button", { name: "Xem lại trước khi đăng" })).toHaveCount(0);
  await expect(destination.getByText(/Chủ tòa soạn cần cấp quyền WordPress/)).toBeVisible();
  await panel.getByText(/Lịch sử yêu cầu WordPress/).click();
  await expect(panel.getByRole("region", { name: "Lịch sử yêu cầu" })).toContainText("Chưa có yêu cầu WordPress cho bài này.");
  await expect(conditions.getByText("Thiếu nhãn AI.", { exact: true })).toBeHidden();
  const contentSummary = conditions.getByText(/mục cần xử lý trước khi duyệt/);
  await contentSummary.press("Enter");
  const contentList = conditions.getByRole("list").filter({ hasText: longIssue });
  await expect(contentList.getByRole("listitem").filter({ hasText: "Thiếu nhãn AI." })).toBeVisible();
  const longItem = contentList.getByRole("listitem").filter({ hasText: longIssue });
  await expect(longItem).toBeVisible();
  await contentSummary.press("Enter");
  await expect(longItem).toBeHidden();
  await contentSummary.click();
  const preview = panel.getByRole("region", { name: "Xem trước bài viết" });
  await expect(preview.getByRole("heading", { level: 1 })).toBeVisible();
  await preview.getByText("Thông tin kỹ thuật", { exact: true }).click();
  await expect(preview.getByRole("listitem").filter({ hasText: "Chưa sinh JSON-LD." })).toBeVisible();
  const left = (await preview.boundingBox())!;
  expect((await conditions.boundingBox())!.x).toBeGreaterThan(left.x + left.width);
  await panel.screenshot({ path: testInfo.outputPath("wordpress-issues-desktop.png"), animations: "disabled" });

  await page.setViewportSize({ width: 390, height: 844 });
  const top = (await preview.boundingBox())!;
  expect((await conditions.boundingBox())!.y).toBeGreaterThan(top.y + top.height);
  expect(await longItem.evaluate((item) => item.scrollWidth <= item.clientWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await panel.screenshot({ path: testInfo.outputPath("wordpress-issues-mobile.png"), animations: "disabled" });
  await conditions.getByRole("button", { name: "Mở kiểm tra bài" }).click();
  await expect(page.getByRole("tabpanel", { name: "Nội dung", exact: true })).toBeVisible();
  const review = page.getByRole("tablist", { name: "Công cụ bản thảo" })
    .getByRole("tab", { name: "Đối chiếu và nhận xét", exact: true });
  await expect(review).toHaveAttribute("aria-selected", "true");
  await expect(review).toBeFocused();
});

test("content approval -> markup -> target confirmation -> uncertain -> reconciliation", async ({
  page,
  browser,
}) => {
  await login(page, "user");
  await page.goto("/#articles/a1");
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  const panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await expect(
    panel.getByRole("button", { name: "Kiểm tra thông tin bài viết" }),
  ).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Gửi duyệt nội dung" })).toBeEnabled();
  await page.screenshot({ path: ".local/e2e/publication-start.png" });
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
  await rp.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  const review = rp.getByRole("region", { name: "Duyệt và xuất bản" });
  await review
    .getByLabel("Nhận xét quyết định")
    .fill("Đã xem bản hiện tại và báo cáo fixture");
  await review
    .getByRole("button", { name: "Duyệt nội dung", exact: true })
    .click();
  const approval = rp.getByRole("dialog", { name: "Xác nhận duyệt nội dung" });
  await expect(approval).toContainText("Chỉ lưu quyết định duyệt.");
  await approval.getByRole("button", { name: "Xác nhận duyệt", exact: true }).click();
  await expect(
    review.getByText("Nội dung đã được duyệt cho bản hiện tại."),
  ).toBeVisible();
  await expect(
    panel.getByRole("button", { name: "Kiểm tra thông tin bài viết" }),
  ).toBeEnabled();
  await panel.getByRole("button", { name: "Kiểm tra thông tin bài viết" }).click();
  await panel.getByText("Thông tin kỹ thuật", { exact: true }).click();
  await expect(
    panel.getByText("JSON-LD hợp lệ cho bản hiện tại.", { exact: true }),
  ).toBeVisible();
  await expect(panel.getByLabel("Mã JSON-LD", { exact: true })).toContainText('"@graph"');
  await panel.getByRole("button", { name: "Xem lại trước khi đăng" }).click();
  await panel.getByText(/Lịch sử yêu cầu WordPress/).click();
  const history = panel.getByRole("region", { name: "Lịch sử yêu cầu" });
  await expect(history.getByRole("heading", { name: "Xuất bản", exact: true })).toBeVisible();
  await expect(history.getByText("Chờ xác nhận đích", { exact: true })).toBeVisible();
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
  const reviewerHistory = review.getByRole("region", { name: "Lịch sử yêu cầu" });
  await reviewerHistory.getByText(/Lịch sử yêu cầu WordPress/).click();
  await expect(reviewerHistory.getByText("Chưa rõ kết quả, cần đối soát", { exact: true })).toBeVisible();
  await expect(
    review.getByRole("button", { name: "Gửi thao tác đã xác nhận" }),
  ).toHaveCount(0);
  await review
    .getByRole("button", { name: "Đối soát kết quả (chỉ đọc)" })
    .click();
  await expect(reviewerHistory.getByText("Hoàn tất", { exact: true })).toBeVisible();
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
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  let panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
  await expect(
    panel.getByText("Bản hiện tại đã gửi người duyệt."),
  ).toBeVisible();
  await page.request.post("/api/auth/logout");
  await login(page, "user2");
  await page.goto("/#articles/e2e-reject");
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  panel = page.getByRole("region", { name: "Duyệt và xuất bản" });
  await panel
    .getByLabel("Nhận xét quyết định")
    .fill("Cần sửa trước khi gửi lại");
  await panel.getByRole("button", { name: "Trả về sửa" }).click();
  await panel.getByText("Lịch sử quyết định", { exact: true }).click();
  await expect(panel.getByText("user2 (Trả về sửa): Cần sửa trước khi gửi lại")).toBeVisible();
  await page.request.post("/api/auth/logout");
  await login(page, "user");
  await page.goto("/#articles/e2e-reject");
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  await panel.getByRole("button", { name: "Rút bản gửi duyệt" }).click();
  await expect(
    panel.getByRole("button", { name: "Gửi duyệt nội dung" }),
  ).toBeEnabled();
  await page.goto("/#articles/e2e-blocked");
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
  await panel.getByRole("button", { name: "Gửi duyệt nội dung" }).click();
  await page.request.post("/api/auth/logout");
  await login(page, "user2");
  await page.goto("/#articles/e2e-blocked");
  await page.getByRole("button", { name: "Đăng WordPress", exact: true }).click();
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
