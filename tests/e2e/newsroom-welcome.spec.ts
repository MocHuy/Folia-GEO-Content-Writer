import { expect, test, type Page } from "@playwright/test";
import { build } from "vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

let bundle: string, css: string;
test.beforeAll(async () => {
  const out = ".local/test-artifacts/newsroom-welcome/bundle";
  await build({ configFile: false, envDir: false, logLevel: "silent", plugins: [react()],
    define: { "process.env.NODE_ENV": JSON.stringify("production") },
    build: { outDir: resolve(out), emptyOutDir: false,
      lib: { entry: resolve("tests/e2e/fixtures/newsroom-welcome.tsx"), name: "WelcomeFixture", formats: ["iife"] },
      rollupOptions: { output: { entryFileNames: "fixture.js" } } } });
  bundle = readFileSync(`${out}/fixture.js`, "utf8");
  css = readFileSync(`${out}/folio-geo-studio.css`, "utf8");
});

async function openWelcome(page: Page, phase = "generating", promptCount?: number) {
  await page.clock.install({ time: new Date("2026-12-13T03:35:00Z") });
  await page.clock.pauseAt(new Date("2026-12-13T03:35:01Z"));
  await page.route("http://folio.test/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (/^\/agents\/(tieu|me|gao|dau|cam)\.webp$/.test(path) || path === "/favicon.svg") {
      return route.fulfill({ path: `public${path}` });
    }
    if (!path.startsWith("/api/")) return route.fulfill({ contentType: "text/html", body: '<div id="root"></div>' });
    return route.fulfill({ json: { job: {
      id: "welcome-job", phase, promptCount, profile: { id: "profile", version: 1 }, topics: ["Pha trà"],
      updatedAt: "2026-12-13T03:35:01Z",
    } } });
  });
  await page.goto("http://folio.test/");
  await page.addStyleTag({ content: css });
  await page.addScriptTag({ content: bundle });
  await expect(page.getByRole("heading", { name: "Chào Mộc Huy!" })).toBeVisible();
  await expect(page.getByRole("region")).toContainText("Hiên Trà đã sẵn sàng.");
}

for (const reducedMotion of ["reduce", "no-preference"] as const) {
  test(`welcome lasts five seconds despite rerenders and pending questions, ${reducedMotion}`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion });
    await page.setViewportSize({ width: reducedMotion === "reduce" ? 390 : 1440, height: 700 });
    await openWelcome(page);
    await expect(page.getByRole("status")).toContainText("Đang xây dựng 30 câu hỏi khách hàng");
    await expect(page.getByRole("list", { name: "Bắt đầu với tòa soạn" }).getByRole("listitem")).toHaveCount(3);
    await expect(page.getByRole("heading", { name: "Chào Mộc Huy!" })).toBeFocused();
    await expect(page.getByRole("button", { name: "Vào tòa soạn" })).toHaveCount(0);
    const mascots = page.locator(".onboarding-welcome-mascots img");
    await expect(mascots).toHaveCount(5);
    await expect.poll(() => mascots.evaluateAll(images => images.every(img => (img as HTMLImageElement).naturalWidth > 0))).toBe(true);
    await expect(mascots.first()).toHaveCSS("animation-name", reducedMotion === "reduce" ? "none" : "onboarding-welcome-hop");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.clock.runFor(4900);
    await expect(page.getByRole("heading", { name: "Chào Mộc Huy!" })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Đã vào tòa soạn/ })).toHaveCount(0);
    await page.clock.runFor(100);
    await expect(page.getByRole("heading", { name: "Đã vào tòa soạn 1 lần" })).toBeVisible();
  });
}

for (const phase of ["done", "error", "needs_review"]) {
  test(`welcome reports the real job outcome: ${phase}`, async ({ page }) => {
    await openWelcome(page, phase, 24);
    const status = page.getByRole("status");
    await expect(status).toContainText(phase === "done" ? "Đã lưu 24 câu hỏi khách hàng"
      : phase === "error" ? "Bộ câu hỏi cần được thử lại" : "Bộ câu hỏi đang chờ rà soát");
  });
}
