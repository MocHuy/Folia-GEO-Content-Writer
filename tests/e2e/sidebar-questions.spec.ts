import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import type { BrandProfile } from "../../src/features/brand-brief/types";

const profile: BrandProfile = JSON.parse(readFileSync("data/runtime/b04-trial-brand.json", "utf8"));
const promptSet = JSON.parse(readFileSync("data/runtime/b04-trial-prompts.json", "utf8"));

for (const [width, outcome, status] of [
  [1280, "passed", `Đã lưu ${promptSet.prompts.length} câu hỏi`],
  [390, "needs_review", "Cần rà soát"],
  [390, "error", "Sinh câu hỏi bị gián đoạn"],
] as const) {
  test(`questions navigation shows ${outcome} on ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 820 });
    const account = { username: `sidebar_${Date.now().toString(36)}`, password: "password123" };
    expect((await page.request.post("/api/auth/register", { data: account })).status()).toBe(201);
    expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
    const room = await page.request.post("/api/newsrooms", { data: {
      name: "Tòa soạn thử",
      brand: { name: "Mộc Trà", description: "Kiến thức về trà", audience: "Người thích pha trà", voice: "Gần gũi" },
    } });
    expect(room.status()).toBe(201);
    const { id } = await room.json();

    const releasePrompts = Promise.withResolvers<void>();
    await page.route("**/api/brand-profiles/*/versions/*/preview", route => route.fulfill({ json: { canActivate: false } }));
    await page.route("**/api/brand-profiles/*/versions/*/prompts", async route => {
      await releasePrompts.promise;
      if (outcome === "error") {
        await route.fulfill({ status: 503, json: { error: "Lỗi mẫu" } });
        return;
      }
      await route.fulfill({ json: { report: { passed: true }, prompt_set: promptSet } });
    });
    await page.route("**/api/b04/inputs", route => route.request().method() === "POST"
      ? route.fulfill({ status: 201, json: { key: "sidebar-test" } })
      : route.fallback());
    await page.route("**/api/b04/runs", route => route.request().method() === "POST"
      ? route.fulfill({ json: { status: outcome } })
      : route.fallback());

    await page.goto(`/#newsrooms/${id}`);
    if (width === 390) await page.getByRole("button", { name: "Mở thanh điều hướng" }).click();
    const nav = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
    const questions = nav.getByRole("button", { name: "Câu hỏi khách hàng", exact: true });
    await expect(questions).toHaveText("Câu hỏi khách hàng");
    const moduleUrl = "/src/features/prompt-generation/backgroundPromptJob.ts";
    await page.evaluate(async ({ moduleUrl, roomId, profile, topics }) => {
      const { startBackgroundPromptJob } = await import(moduleUrl);
      startBackgroundPromptJob({ roomId, profile, topics });
    }, { moduleUrl, roomId: id, profile, topics: promptSet.topics });

    await expect(questions).toHaveCount(1);
    await expect(nav.getByRole("button", { name: /Tiến độ sinh câu hỏi/ })).toHaveCount(0);
    await expect(questions.getByText("Đang sinh câu hỏi", { exact: true })).toBeVisible();
    await expect(questions.getByText("45%", { exact: true })).toBeVisible();
    await expect(questions).toHaveAccessibleDescription(/Đang sinh câu hỏi cho .*45%/);
    const bar = questions.locator(".ws-nav-job-bar");
    await expect(bar).toBeVisible();
    if (outcome !== "error") {
      await nav.screenshot({ path: testInfo.outputPath(`progress-${width}.png`), animations: "disabled" });
    }

    if (width === 1280) {
      await page.getByRole("button", { name: "Bỏ ghim thanh điều hướng" }).click();
      await page.mouse.move(320, 100);
      await expect(bar).toBeHidden();
      await expect(questions.locator(".ws-nav-job-indicator")).toBeVisible();
      await nav.getByRole("button", { name: "Thương hiệu", exact: true }).focus();
      await page.keyboard.press("Tab");
      await expect(questions).toBeFocused();
      await expect(bar).toBeVisible();
    }

    releasePrompts.resolve();
    await expect(questions.getByText(status, { exact: true })).toBeVisible();
    await expect(bar).toHaveCount(0);
    if (width === 1280) await page.keyboard.press("Enter");
    else {
      await questions.click();
      await expect(page.getByRole("complementary", { name: "Thanh điều hướng di động" })).toHaveCount(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    }
    await expect(page).toHaveURL(/\/prompt-dedup$/);
  });
}