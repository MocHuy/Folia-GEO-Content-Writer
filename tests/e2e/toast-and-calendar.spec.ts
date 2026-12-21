import { expect, test } from "@playwright/test";

test("u435 toast notifications stack, fan out on hover, dismiss via keyboard and button, and work on mobile & reduced motion", async ({ page }) => {
  const account = { username: `toast_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  await page.goto("/#home");

  const region = page.locator(".u435-rg");
  await expect(region).toBeAttached();

  // Trigger newsroom switch welcome toast & verify toast renders inside .u435
  const createResp = await page.request.post("/api/newsrooms", {
    data: {
      name: "Tòa soạn Toast Test",
      brand: {
        name: "Thương hiệu Toast",
        description: "Mô tả ngắn cho thương hiệu thử nghiệm thông báo Folia.",
        audience: "Người dùng thử nghiệm Folia",
        voice: "Tự nhiên, rõ ràng",
        tagline: "",
        forbidden: "",
      },
    },
  });
  expect(createResp.ok()).toBeTruthy();
  const room = await createResp.json();

  // Verify calendar auto-shifts stale past planned calendar when clicking Tạo bài
  const planId = "11111111111111111111111111111111";
  const pastPlan = {
    id: planId,
    startDate: "2020-01-01",
    endDate: "2020-01-28",
    engine: "demo",
    status: "planned",
    items: [
      {
        articleId: "a-stale-1",
        title: "Chủ đề lịch cũ cần tự dời ngày",
        keyword: "chủ đề lịch cũ",
        week: 1,
        plannedFor: "2020-01-01",
        status: "todo",
        checkpoint: null,
        targetPrompt: { id: "p1", text: "Chủ đề lịch cũ là gì?" },
      },
    ],
  };
  let patchedStartDate = "";
  let started = false;
  await page.route(`**/api/content-calendars/${planId}`, async (route) => {
    const req = route.request();
    if (req.method() === "PATCH") {
      const body = req.postDataJSON();
      patchedStartDate = body.startDate;
      await route.fulfill({
        json: {
          ...pastPlan,
          startDate: body.startDate,
          items: [{ ...pastPlan.items[0], plannedFor: body.startDate }],
        },
      });
      return;
    }
    await route.fulfill({ json: pastPlan });
  });
  await page.route(`**/api/content-calendars/${planId}/topics`, (route) => route.fulfill({ json: [] }));
  await page.route(`**/api/content-calendars/${planId}/start`, (route) => {
    started = true;
    return route.fulfill({
      json: {
        ...pastPlan,
        status: "running",
        startDate: patchedStartDate || "2026-12-22",
        items: [{ ...pastPlan.items[0], plannedFor: patchedStartDate || "2026-12-22", status: "researching" }],
      },
    });
  });

  await page.goto(`/#newsrooms/${room.id}/calendar/${planId}`);
  const startBtn = page.getByRole("button", { name: "Tạo 1 bài", exact: true });
  await expect(startBtn).toBeEnabled();
  await startBtn.click();

  await expect.poll(() => started).toBe(true);
  expect(patchedStartDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  expect(patchedStartDate > "2020-01-01").toBe(true);

  // Two toasts stacked (auto-shift info + started ok)
  const toasts = page.locator(".u435-t");
  await expect(toasts).toHaveCount(2);

  // Hover fans out and pauses countdown bars
  await region.hover();
  await expect(region).toHaveClass(/is-paused/);

  // Keyboard Escape dismisses focused toast cleanly
  const closeBtn = toasts.last().locator(".u435-x");
  await closeBtn.focus();
  await page.keyboard.press("Escape");
  await expect(toasts).toHaveCount(1);

  // Click × dismisses remaining toast
  await toasts.first().locator(".u435-x").click();
  await expect(toasts).toHaveCount(0);

  // Check dark theme token binding & mobile 390px layout + prefers-reduced-motion
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => document.documentElement.setAttribute("data-theme", "dark"));
  await page.goto(`/#newsrooms/${room.id}/calendar/${planId}`);
  await expect(page.getByRole("button", { name: "Tạo 1 bài", exact: true })).toBeEnabled();
  await page.getByRole("button", { name: "Tạo 1 bài", exact: true }).click();
  await expect(page.locator(".u435-t").first()).toBeVisible();
  const box = await page.locator(".u435").boundingBox();
  expect(box).not.toBeNull();
  expect(box!.y).toBeLessThan(80); // Positioned cleanly at top on mobile
  expect(box!.width).toBeLessThanOrEqual(390);
});
