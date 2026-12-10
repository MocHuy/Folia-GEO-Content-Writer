import { expect, test, type Page } from "@playwright/test";

async function openCast(page: Page, completed = false) {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/tests/e2e/fixtures/mascot-cast.html${completed ? "#completed" : ""}`);
  const workflow = page.getByRole("region", { name: "Tiến độ tạo bài" });
  await expect(workflow.locator(".agent-mascot")).toHaveCount(6);
  return workflow;
}

test("cast distinguishes waiting, working and completed turns", async ({ page }) => {
  const workflow = await openCast(page);
  await expect(workflow.locator('[data-agent="research"] .agent-step-state')).toHaveText("Xong lượt");
  await expect(workflow.locator('[data-agent="check"] .agent-mascot')).toHaveAttribute("data-status", "working");
  await expect(workflow.locator('[data-agent="check"] .agent-step-state')).toHaveText("Đang làm");
  await expect(workflow.locator('[data-agent="editor"] .agent-mascot')).toHaveAttribute("data-status", "waiting");
  await expect(workflow.locator('[data-agent="editor"] .agent-step-state')).toHaveText("Chờ");
  await page.getByRole("button", { name: "Hoàn tất lượt kiểm thử" }).click();
  await expect(workflow.locator('[data-state="done"]')).toHaveCount(6);
  await expect(workflow.locator('[data-status="working"]')).toHaveCount(0);
});

test("completed article never shows stale activity as working", async ({ page }) => {
  const workflow = await openCast(page, true);
  await expect(workflow.locator('[data-state="done"]')).toHaveCount(6);
  await expect(workflow.locator('[data-status="working"]')).toHaveCount(0);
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
  await expect(mascot).toHaveAttribute("data-status", "done");
  await mascot.focus();
  await page.keyboard.press("Enter");
  await expect(mascot).toHaveAttribute("data-motion", "tap");
  await expect(workflow.locator('[data-agent="check"] .agent-step-state')).toHaveText("Đang làm");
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
