import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

for (const width of [1440, 390]) {
  test(`Home calendar suggests, moves and adds real dates at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({width, height: width === 390 ? 760 : 900});
    await page.clock.setFixedTime(new Date("2026-12-13T13:30:00Z"));
    const credentials = {username: `calendar_${width}_${Date.now().toString(36)}`, password: "Folia sample password 2026!"};
    expect((await page.request.post("/api/__qa/account", {data: credentials})).status()).toBe(201);
    expect((await page.request.post("/api/auth/login", {data: credentials})).ok()).toBeTruthy();
    const room = await page.request.post("/api/newsrooms", {data: {
      name: "Hiên Trà lịch nội dung",
      brand: {name: "Hiên Trà", description: "Trà thảo mộc pha tại nhà.", audience: "Người mới pha trà", voice: "Thân thiện"},
    }});
    expect(room.status()).toBe(201);
    const headers = {"X-Folio-Newsroom": (await room.json()).id};
    await page.route("**/api/newsrooms/activity", route => route.fulfill({json: [
      {newsroomId: headers["X-Folio-Newsroom"], newsroomName: "Hiên Trà", articleId: "local-event",
        title: "Bài của tòa soạn này", at: "2026-12-13T12:00:00Z", message: "Chờ duyệt", sample: true},
      {newsroomId: "other-newsroom", newsroomName: "Tòa soạn khác", articleId: "other-event",
        title: "Bài ở tòa soạn khác", at: "2026-12-13T11:00:00Z", message: "Chờ duyệt", sample: true},
    ]}));
    expect((await page.request.post("/api/b04/inputs", {headers,
      data: JSON.parse(readFileSync("evals/editorial/uc-09/prompt-set.json", "utf8")),
    })).ok()).toBeTruthy();

    const openCalendar = async () => {
      if (page.url().endsWith("#home")) await page.reload();
      else await page.goto("/#home");
      const panel = page.locator(".workspace-home-drawer.is-open .workspace-home-calendar");
      const activity = page.getByRole("button", {name: "Hoạt động", exact: true});
      await expect(activity).toBeVisible();
      if (await activity.getAttribute("aria-expanded") !== "true") await activity.click();
      await expect(activity).toHaveAttribute("aria-expanded", "true");
      const drawer = page.locator(".workspace-home-drawer.is-open");
      const recent = drawer.getByRole("region", {name: "Hoạt động gần đây"});
      await expect(recent).toBeVisible();
      await expect(recent.getByRole("button", {name: "Tất cả", exact: true})).toHaveAttribute("aria-pressed", "true");
      await expect(recent.getByRole("button", {name: "Tòa soạn này", exact: true})).toHaveCount(0);
      const all = recent.getByRole("list", {name: "Tất cả hoạt động", exact: true});
      await expect(all.getByRole("listitem")).toHaveCount(2);
      const current = recent.getByRole("region", {name: "Hoạt động của tòa soạn này", exact: true});
      await expect(current.getByRole("listitem")).toHaveCount(1);
      await expect(current).toContainText("Bài của tòa soạn này");
      await expect(current).not.toContainText("Bài ở tòa soạn khác");
      const firstCard = recent.locator(".home-activity-card").first();
      await expect(firstCard).toHaveCSS("border-top-width", "1px");
      await expect(current).toHaveCSS("border-top-width", "1px");
      const [top, bottom] = await Promise.all([firstCard.boundingBox(), current.boundingBox()]);
      expect(bottom!.y - (top!.y + top!.height)).toBeGreaterThanOrEqual(8);
      await expect.poll(() => current.evaluate(el => Math.abs(innerHeight - el.getBoundingClientRect().bottom))).toBeLessThan(4);
      expect(await firstCard.evaluate(el => getComputedStyle(el).backgroundColor))
        .toBe(await current.evaluate(el => getComputedStyle(el).backgroundColor));
      await recent.screenshot({path: testInfo.outputPath(`activity-split-${width}.png`)});
      await expect(panel).toHaveCount(0);
      await drawer.getByRole("button", {name: "Lịch nội dung", exact: true}).click();
      await expect(panel).toBeVisible();
      await expect(panel.getByRole("button", {name: "Lịch nội dung", exact: true})).toHaveAttribute("aria-pressed", "true");
      await expect(drawer.getByRole("region", {name: "Hoạt động gần đây"})).toHaveCount(0);
      if (width > 960) {
        const sizes = await page.evaluate(() => Object.fromEntries(["html", "body", ".app-shell", ".main-shell", ".main-content", ".workspace-home", ".workspace-home-stage", ".workspace-home-writing", ".workspace-home-updates"].map(selector => {
          const el = document.querySelector(selector)!;
          const cs = getComputedStyle(el), rect = el.getBoundingClientRect();
          return [selector, [rect.height, rect.top, el.scrollHeight, cs.boxSizing, cs.height, cs.overflowY]];
        })));
        expect(sizes.html[2], JSON.stringify(sizes)).toBeLessThanOrEqual(width > 960 ? 901 : 761);
      }
      return panel;
    };
    const panel = await openCalendar();
    const picker = panel.getByRole("group", {name: "Chọn ngày bắt đầu lên lịch"});
    const day15 = picker.locator('[data-start-day="2026-12-15"]');
    const day14 = picker.locator('[data-start-day="2026-12-14"]');
    await expect(panel.getByText("Nhấn vào một ngày để chọn ngày bắt đầu lên lịch.")).toBeVisible();
    await expect(panel.getByLabel("Cách tạo bài")).toHaveCount(0);
    await expect(picker.locator('[data-start-day="2026-12-12"]')).toBeDisabled();
    await expect(picker.locator('[data-start-day="2026-12-13"]')).toBeEnabled();
    await expect(panel.getByRole("button", {name: "Tháng trước", exact: true})).toBeDisabled();
    await day15.click();
    await expect(day15).toHaveAttribute("aria-pressed", "true");
    await day14.click();
    const createdPlan = page.waitForResponse(response =>
      response.url().endsWith("/api/content-calendars") && response.request().method() === "POST");
    await panel.getByRole("button", {name: "Gợi ý 8 ngày"}).click();
    expect((await createdPlan).request().postDataJSON()).toMatchObject({startDate: "2026-12-14", engine: "demo"});
    const picked = panel.locator(".calendar-day[data-picked]");
    await expect(picked).toHaveCount(8);
    const days = panel.locator("button[data-day]");
    await expect(days).toHaveCount(42);
    await expect(days.first()).toHaveAttribute("data-day", "2026-11-30");
    await expect(days.first()).toBeDisabled();
    expect((await days.first().boundingBox())!.height).toBeGreaterThanOrEqual(41);
    await expect(panel.locator(".calendar-board").getByRole("button", {name: /^(Days|Months|Years|Today)$/})).toHaveCount(0);

    await expect(panel.getByRole("combobox", { name: "Lịch đã lưu" })).toHaveCount(0);
    await expect(panel.getByRole("button", {name: "Lịch mới", exact: true})).toBeVisible();
    await expect.poll(() => panel.getByRole("button", {name: "Xem 8 chủ đề"}).evaluate(button =>
      Math.abs(innerHeight - button.getBoundingClientRect().bottom))).toBeLessThan(23);

    const day = (date: string) => panel.locator(`button[data-day="${date}"]`);
    await expect(day("2026-12-14")).toHaveAttribute("data-picked", "true");
    await expect(day("2026-12-16")).toHaveAttribute("data-picked", "true");
    await expect(day("2027-01-06")).toHaveAttribute("data-picked", "true");
    await expect(panel.getByText("Đã lưu, 8 bài", {exact: true})).toHaveCount(0);
    await panel.getByRole("button", {name: "Đổi ngày bắt đầu"}).click();
    await panel.locator('[data-start-day="2026-12-15"]').click();
    await panel.getByRole("button", {name: "Áp dụng", exact: true}).click();
    await expect(day("2026-12-15")).toHaveAttribute("data-picked", "true");
    await expect(day("2026-12-17")).toHaveAttribute("data-picked", "true");
    await expect(day("2027-01-07")).toHaveAttribute("data-picked", "true");
    await panel.getByRole("button", {name: "Đổi ngày bắt đầu"}).click();
    await panel.locator('[data-start-day="2026-12-14"]').click();
    await panel.getByRole("button", {name: "Áp dụng", exact: true}).click();
    await expect(day("2026-12-14")).toHaveAttribute("data-picked", "true");

    await expect(panel.locator(".calendar-week-band")).toHaveCount(4);
    await panel.locator(".calendar-week-band[data-week='1'] li").first().getByRole("button").click();
    await expect(day("2026-12-22")).toBeDisabled();
    await expect(day("2026-12-16")).toBeDisabled();
    await day("2026-12-18").click();
    await expect(panel.locator(".calendar-week-band[data-week='1'] time").first()).toHaveAttribute("datetime", "2026-12-16");
    await expect(panel.locator(".calendar-week-band[data-week='1'] time").last()).toHaveAttribute("datetime", "2026-12-18");
    await expect(day("2026-12-14")).not.toHaveAttribute("data-picked", "true");
    await panel.getByRole("button", {name: "Thêm ngày"}).click();
    await day("2026-12-22").click();
    await expect(day("2026-12-22")).toHaveAttribute("data-picked", "true");
    await expect(panel.locator(".calendar-week-band[data-week='2'] li")).toHaveCount(3);
    await expect(panel.getByRole("button", {name: "Xem 9 chủ đề"})).toBeEnabled();
    const slots = panel.getByRole("region", {name: "Danh sách ngày theo tuần"});
    await expect(slots).toHaveCSS("overflow-y", "auto");
    await expect(panel.locator(".content-calendar-plan-scroll")).toHaveCSS("overflow-y", "hidden");
    if (width === 390) {
      const plan = (await (await page.request.get("/api/content-calendars", {headers})).json())[0];
      const dates = ["2026-12-15", "2026-12-17", "2026-12-19", "2026-12-20", "2026-12-24", "2026-12-25",
        "2026-12-26", "2026-12-27", "2026-12-29", "2026-12-31", "2027-01-02", "2027-01-08", "2027-01-09"];
      for (const plannedFor of dates) {
        const result = await page.request.patch(`/api/content-calendars/${plan.id}`, {headers, data: {plannedFor}});
        expect(result.ok()).toBe(true);
      }
      const reloaded = await openCalendar();
      const list = reloaded.getByRole("region", {name: "Danh sách ngày theo tuần"});
      const board = reloaded.locator(".calendar-board");
      const footer = reloaded.getByRole("button", {name: "Xem 22 chủ đề"});
      await expect(footer).toBeEnabled();
      await expect.poll(() => list.evaluate(el => el.scrollHeight > el.clientHeight)).toBe(true);
      const [boardY, footerY] = await Promise.all([board.evaluate(el => el.getBoundingClientRect().y), footer.evaluate(el => el.getBoundingClientRect().y)]);
      await list.evaluate(el => {el.scrollTop = el.scrollHeight;});
      expect(await list.evaluate(el => el.scrollTop)).toBeGreaterThan(0);
      expect(await board.evaluate(el => el.getBoundingClientRect().y)).toBe(boardY);
      expect(await footer.evaluate(el => el.getBoundingClientRect().y)).toBe(footerY);
      expect(await list.locator("li button").first().evaluate(el => el.getBoundingClientRect().width)).toBeLessThanOrEqual(76);
      await page.screenshot({path: testInfo.outputPath("calendar-fixed-mobile.png")});
    }
    const count = width === 390 ? 22 : 9;
    expect((await (await page.request.get("/api/workspace", {headers})).json()).articles).toEqual([]);
    await panel.locator(".calendar-board").scrollIntoViewIfNeeded();
    await page.screenshot({path: testInfo.outputPath(`calendar-${width}.png`)});
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
    if (width > 960) {
      expect(await page.evaluate(() => document.documentElement.scrollHeight <= innerHeight + 1)).toBe(true);
      expect(await panel.evaluate(el => el.getBoundingClientRect().bottom <= innerHeight)).toBe(true);
    }

    const reloaded = await openCalendar();
    await expect(reloaded.getByRole("button", {name: `Xem ${count} chủ đề`})).toBeEnabled();
    await expect(reloaded.locator("button[data-day='2026-12-18']")).toHaveAttribute("data-picked", "true");
    await reloaded.getByRole("button", {name: `Xem ${count} chủ đề`}).click();
    await expect(page).toHaveURL(/#home$/);
    await expect(reloaded.getByRole("heading", {name: "Chủ đề theo lịch"})).toBeVisible();
    const progress = reloaded.getByRole("complementary", {name: "Tiến độ tạo bài"});
    await expect(progress).toContainText("Chưa bắt đầu tạo bài");
    expect((await (await page.request.get("/api/workspace", {headers})).json()).articles).toEqual([]);
    const scheduled = page.locator("[data-planned-for='2026-12-16']");
    const before = await scheduled.innerText();
    await scheduled.getByRole("button", {name: /^Đổi chủ đề/}).click();
    const selector = scheduled.getByLabel("Chọn chủ đề khác");
    await expect(selector.locator("option")).not.toHaveCount(1);
    const firstPrompt = await selector.locator("option").nth(1).getAttribute("value");
    const newTitle = await selector.locator("option").nth(1).innerText();
    await selector.selectOption(firstPrompt!);
    await scheduled.getByRole("button", {name: "Lưu chủ đề"}).click();
    await expect(scheduled).toContainText(newTitle);
    expect(before).not.toContain(newTitle);
    const afterReload = await openCalendar();
    await afterReload.getByRole("button", {name: `Xem ${count} chủ đề`}).click();
    await expect(scheduled).toContainText(newTitle);
    await expect(afterReload.locator(".calendar-topic-weeks")).toHaveCSS("overflow-y", "auto");
    await expect(afterReload.getByRole("button", {name: `Tạo ${count} bài`, exact: true})).toBeInViewport();
    await page.screenshot({path: testInfo.outputPath(`calendar-topics-sidebar-${width}.png`)});
    const backToCalendar = afterReload.getByRole("button", {name: "Quay lại lịch", exact: true});
    await expect(backToCalendar).toHaveCount(1);
    await expect(afterReload.getByText("Bấm vào chủ đề để đổi.", {exact: true})).toHaveCount(0);
    await backToCalendar.click();
    await expect(afterReload.locator(".calendar-board")).toBeVisible();
    await expect(page).toHaveURL(/#home$/);
    expect((await (await page.request.get("/api/workspace", {headers})).json()).articles).toEqual([]);
    await page.getByRole("button", {name: `Xem ${count} chủ đề`}).click();
    await expect(scheduled).toContainText(newTitle);
    const started = page.waitForResponse(response => response.url().endsWith("/start") && response.request().method() === "POST");
    await page.getByRole("button", {name: `Tạo ${count} bài`, exact: true}).click();
    const startResponse = await started;
    expect(startResponse.status()).toBe(202);
    const runningPlan = await startResponse.json();
    await expect(progress).toContainText("Đang tạo bài");
    await expect(backToCalendar).toBeInViewport();
    await expect(page).toHaveURL(/#home$/);
    await expect(reloaded.getByRole("heading", {name: "Chủ đề theo lịch"})).toBeVisible();
    await expect(page.getByRole("button", {name: /^Đổi chủ đề/})).toHaveCount(0);
    const currentDate = runningPlan.items[2].plannedFor;
    const fixtureProgress = {...runningPlan, items: runningPlan.items.map((item: object, index: number) => ({
      ...item, status: index < 2 ? "failed" : index === 2 ? "researching" : index === 3 ? "drafting" : "todo",
    }))};
    const exactPlanPath = startResponse.url().replace(/\/start$/, "");
    await page.route(exactPlanPath, route => route.fulfill({json: fixtureProgress}));
    await page.route("**/api/content-calendars", route => route.fulfill({json: [fixtureProgress]}));
    await backToCalendar.click();
    const inCalendar = reloaded.getByRole("complementary", {name: "Tiến độ tạo bài"});
    await expect(reloaded.locator(".calendar-board")).toBeVisible();
    await expect(reloaded.locator(".calendar-week-stack")).toHaveCount(0);
    await expect(inCalendar.getByRole("progressbar")).toHaveAttribute("value", "2");
    await expect(inCalendar).toContainText(`Bài 3/${count}`);
    await expect(inCalendar.getByText(`Bài 3/${count}`, {exact: false}).locator("time")).toHaveAttribute("datetime", currentDate);
    await expect(inCalendar).toContainText("Đang tìm nguồn");
    await expect(inCalendar).toContainText("Đang xử lý song song 2 bài");
    await expect(inCalendar).toContainText(`Bài 4/${count}`);
    await expect(inCalendar).toContainText("Đang soạn");
    await page.screenshot({path: testInfo.outputPath(`calendar-live-progress-${width}.png`)});
    await inCalendar.getByRole("button", {name: "Xem chi tiết"}).click();
    await expect(progress).toContainText(`Bài 3/${count}`);
    await expect(page).toHaveURL(/#home$/);
  });
}
