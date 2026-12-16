import { expect, test, type Page } from "@playwright/test";

async function openCast(page: Page, completed = false) {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/tests/e2e/fixtures/mascot-cast.html${completed ? "#completed" : ""}`);
  const workflow = page.getByRole("region", { name: "Tiến độ tạo bài" });
  await expect(workflow.locator(".agent-mascot")).toHaveCount(6);
  return workflow;
}

test("six fixed agents indicate activity without status text or completion badges", async ({ page }) => {
  const workflow = await openCast(page);
  await expect(workflow.locator('[data-agent="research"]')).toHaveAttribute("data-state", "idle");
  await expect(workflow.locator('[data-agent="check"] .agent-mascot')).toHaveAttribute("data-status", "working");
  await expect(workflow.locator(".agent-step-state, .agent-step-done-badge")).toHaveCount(0);
  await page.getByRole("button", { name: "Làm song song" }).click();
  await expect(workflow.locator('[data-state="active"]')).toHaveCount(2);
  const before = (await workflow.boundingBox())!;
  await page.getByRole("button", { name: "Thêm lượt sửa" }).click();
  await page.getByRole("button", { name: "Thêm lượt sửa" }).click();
  await expect(workflow.locator(".agent-mascot")).toHaveCount(6);
  await expect(workflow.locator('[data-agent="writer"] .agent-step-turns')).toContainText("Lượt sửa12");
  expect((await workflow.boundingBox())!.height).toBe(before.height);
  await page.getByRole("button", { name: "Hoàn tất lượt kiểm thử" }).click();
  await expect(workflow.locator('[data-state="active"]')).toHaveCount(0);
});

test("completed article never shows stale activity as working", async ({ page }) => {
  const workflow = await openCast(page, true);
  await expect(workflow.locator('[data-state="idle"]')).toHaveCount(6);
  await expect(workflow.locator('[data-status="working"]')).toHaveCount(0);
});

test("speech bubble appears only on hover/focus and closes with Escape", async ({ page }) => {
  const workflow = await openCast(page);
  await expect(page.getByRole("tooltip")).toHaveCount(0);
  await workflow.locator('[data-agent="check"]').hover();
  await expect(page.getByRole("tooltip")).toContainText("Đang kiểm chứng bản thảo.");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toHaveCount(0);
});

test("pointer, click, petting and keyboard reactions return to the workflow state", async ({ page }) => {
  const workflow = await openCast(page);
  const mascot = workflow.locator('[data-agent="research"] .agent-mascot');
  const box = (await mascot.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2 + 40, box.y + box.height / 2);
  await expect(mascot).toHaveAttribute("data-expression", "surprised");
  await mascot.click();
  await expect(mascot).toHaveAttribute("data-motion", "tap");
  await expect(mascot).not.toHaveAttribute("data-motion", "tap");
  // Real back-and-forth pointer strokes, rather than dispatching synthetic state.
  for (const offset of [-9, 9, -9, 9, -9, 9]) {
    await page.mouse.move(box.x + box.width / 2 + offset, box.y + box.height / 2, { steps: 5 });
  }
  await expect(mascot).toHaveAttribute("data-motion", "pet");
  await page.mouse.move(1100, 60);
  await expect(mascot).not.toHaveAttribute("data-motion", "pet");
  await expect(mascot).toHaveAttribute("data-status", "waiting");
  await mascot.focus();
  await page.keyboard.press("Enter");
  await expect(mascot).toHaveAttribute("data-motion", "tap");
  await expect(workflow.locator('[data-agent="check"]')).toHaveAttribute("data-state", "active");
  await page.screenshot({ path: ".local/mascots-workflow.png" });
});

test("reduced motion keeps expressions and transforms still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const workflow = await openCast(page);
  const mascot = workflow.locator('[data-agent="research"] .agent-mascot');
  await mascot.hover();
  await mascot.click();
  await expect(mascot).not.toHaveAttribute("data-expression");
  await expect(mascot).not.toHaveAttribute("data-motion");
  expect(await mascot.locator(".agent-mascot-head").evaluate((element) => getComputedStyle(element).transform)).toBe("none");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await mascot.click();
  await expect(mascot).toHaveAttribute("data-motion", "tap");
});

test("table of contents scrolls without moving the fixed cast", async ({ page }) => {
  const workflow = await openCast(page);
  const list = page.locator(".article-rail-toc-list");
  const before = (await workflow.boundingBox())!;
  await list.hover();
  await page.mouse.wheel(0, 800);
  await expect.poll(() => list.evaluate((element) => element.scrollTop)).toBeGreaterThan(0);
  expect((await workflow.boundingBox())!.y).toBe(before.y);
});

test("writing sidebar unfolds on hover and stays open only when pinned", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.route("**/api/**", (route) => route.fulfill({ json: route.request().url().endsWith("/revisions") ? { currentRevisionId: "", items: [] } : [] }));
  await page.goto("/tests/e2e/fixtures/mascot-cast.html?sidebar");
  const sidebar = page.getByRole("complementary", { name: "Thanh điều hướng chính", exact: true });
  await expect(sidebar).toHaveAttribute("data-compact", "true");
  await expect.poll(() => sidebar.evaluate((element) => Math.round(element.getBoundingClientRect().width))).toBe(64);
  await sidebar.hover();
  await expect.poll(() => sidebar.evaluate((element) => Math.round(element.getBoundingClientRect().width))).toBe(244);
  await sidebar.getByRole("button", { name: "Ghim thanh điều hướng", exact: true }).click();
  await page.mouse.move(900, 30);
  await expect(sidebar).toHaveAttribute("data-compact", "false");
  await page.reload();
  await expect(sidebar).toHaveAttribute("data-compact", "false");
  await sidebar.getByRole("button", { name: "Bỏ ghim thanh điều hướng" }).click();
  await page.mouse.move(900, 30);
  await expect.poll(() => sidebar.evaluate((element) => Math.round(element.getBoundingClientRect().width))).toBe(64);
});

test("Home allows unpinning and the room switcher fits beside its pin", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.route("**/api/**", (route) => route.fulfill({ json: route.request().url().endsWith("/revisions") ? { currentRevisionId: "", items: [] } : [] }));
  await page.goto("/tests/e2e/fixtures/mascot-cast.html?sidebar&home");
  const sidebar = page.getByRole("complementary", { name: "Thanh điều hướng chính", exact: true });
  await expect(sidebar).toHaveAttribute("data-compact", "false");
  expect(await sidebar.evaluate((element) => {
    const top = element.querySelector(".ws-sidebar-top").getBoundingClientRect();
    const room = element.querySelector(".ws-switcher-trigger").getBoundingClientRect();
    const pin = element.querySelector(".ws-sidebar-pin").getBoundingClientRect();
    const edge = element.getBoundingClientRect();
    return top.height <= 61 && room.left >= edge.left + 11 && pin.right <= edge.right - 11 &&
      room.right + 5 <= pin.left && Math.abs((room.top + room.height / 2) - (pin.top + pin.height / 2)) <= 1;
  })).toBe(true);
  await sidebar.getByRole("button", { name: "Bỏ ghim thanh điều hướng" }).click();
  await page.mouse.move(900, 30);
  await expect(sidebar).toHaveAttribute("data-compact", "true");
  await page.reload();
  await expect(sidebar).toHaveAttribute("data-compact", "true");
  await sidebar.hover();
  await sidebar.getByRole("button", { name: "Ghim thanh điều hướng", exact: true }).click();
  await expect(sidebar).toHaveAttribute("data-compact", "false");
});

test("inactive drafts still use the automatic compact sidebar", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.route("**/api/**", (route) => route.fulfill({ json: route.request().url().endsWith("/revisions") ? { currentRevisionId: "", items: [] } : [] }));
  await page.goto("/tests/e2e/fixtures/mascot-cast.html?sidebar#completed");
  const sidebar = page.getByRole("complementary", { name: "Thanh điều hướng chính", exact: true });
  await expect(sidebar).toHaveAttribute("data-compact", "true");
  await expect.poll(() => sidebar.evaluate((element) => Math.round(element.getBoundingClientRect().width))).toBe(64);
});


for (const savedMode of ["pinned", "collapsed"]) {
  test(`shared legacy ${savedMode} preference is ignored and explicit pin survives navigation`, async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.addInitScript(mode => {
    localStorage.setItem("folia.sidebar.mode", mode);
    localStorage.setItem("folia.sidebar.pinned", "true");
  }, savedMode);
  await page.route("**/api/**", route => route.fulfill({ json: route.request().url().endsWith("/revisions") ? { currentRevisionId: "", items: [] } : [] }));
  await page.goto("/tests/e2e/fixtures/mascot-cast.html?sidebar&home");
  const sidebar = page.getByRole("complementary", { name: "Thanh điều hướng chính", exact: true });
  await expect(sidebar).toHaveAttribute("data-compact", "false");
  await sidebar.getByRole("button", { name: "Bài viết", exact: true }).click();
  await expect(sidebar).toHaveAttribute("data-compact", "true");
  await sidebar.hover();
  await sidebar.getByRole("button", { name: "Ghim thanh điều hướng", exact: true }).click();
  await expect(sidebar).toHaveAttribute("data-compact", "false");
  await sidebar.getByRole("button", { name: "Trang chủ", exact: true }).click();
  await expect(sidebar).toHaveAttribute("data-compact", "false");
  await expect(sidebar.getByRole("button", { name: "Bỏ ghim thanh điều hướng" })).toBeEnabled();
  await sidebar.getByRole("button", { name: "Bài viết", exact: true }).click();
  await expect(sidebar).toHaveAttribute("data-compact", "false");
});
}
