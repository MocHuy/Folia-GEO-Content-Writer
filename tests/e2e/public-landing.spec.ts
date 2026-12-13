import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
const sourceAssets: Array<{ path: string; sha256: string }> = JSON.parse(
  readFileSync("tests/fixtures/kage-assets.json", "utf8"),
);

test("authored scene layers and renderer retain their upstream hashes", () => {
  for (const asset of sourceAssets) {
    const hash = createHash("sha256").update(readFileSync(asset.path)).digest("hex");
    expect(hash, asset.path).toBe(asset.sha256);
  }
});

test("public page stays usable without WebGL and opens Folia registration", async ({ page }) => {
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({ status: 401, json: { error: "Vui lòng đăng nhập." } }),
  );
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...args: unknown[]) {
      if (type.startsWith("webgl") || type === "experimental-webgl") return null;
      return Reflect.apply(getContext, this, [type, ...args]);
    } as typeof getContext;
  });
  await page.goto("/#home");
  const scene = page.frameLocator(".folia-experience iframe");
  await expect(scene.locator("body")).toHaveClass(/no-webgl/);
  await expect(scene.getByRole("heading", { level: 1 })).toContainText("Viết có căn cứ.");
  await scene.getByRole("link", { name: /Tạo tòa soạn của bạn/ }).click();
  await expect(page).toHaveURL(/#register$/);
  await expect(page.getByRole("heading", { name: "Tạo tài khoản", exact: true })).toBeVisible();
  await expect(page.locator(".folia-experience iframe")).toHaveCount(0);
});

for (const width of [390, 1440]) {
  for (const reducedMotion of ['reduce', 'no-preference'] as const) {
    test(`landing footer has no trailing scroll area at ${width}px with ${reducedMotion}`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.emulateMedia({ reducedMotion });
      await page.addInitScript(() => {
        const getContext = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...args: unknown[]) {
          if (type.startsWith('webgl') || type === 'experimental-webgl') return null;
          return Reflect.apply(getContext, this, [type, ...args]);
        } as typeof getContext;
      });
      await page.goto('/landing-pages/folia.html');
      await expect(page.locator('body')).toHaveClass(/no-webgl/);
      await page.evaluate(() => document.fonts.ready);
      await page.locator('.foot').scrollIntoViewIfNeeded();
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      const trailingSpace = () => page.evaluate(() => {
        const footerEnd = document.querySelector('.foot')!.getBoundingClientRect().bottom + scrollY;
        return document.documentElement.scrollHeight - footerEnd;
      });
      await expect.poll(trailingSpace).toBeLessThanOrEqual(1);
      await expect(page.locator('#fg-sky [data-fg="foot"].fg-active')).toBeAttached();
      await expect.poll(trailingSpace).toBeLessThanOrEqual(1);

      // A roster preview must remain visible without extending the document.
      await page.locator('.vesper-trigger').focus();
      await expect(page.locator('.vesper-card')).toBeVisible();
      await expect.poll(trailingSpace).toBeLessThanOrEqual(1);
      await page.locator('.vesper-trigger').blur();
      await page.mouse.wheel(0, 1200);
      await expect.poll(trailingSpace).toBeLessThanOrEqual(1);

      // Re-measure after the viewport changes, including retiring scene layers.
      await page.setViewportSize({ width, height: 700 });
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      await expect.poll(trailingSpace).toBeLessThanOrEqual(1);
    });
  }
}

test("mobile header exposes login and a translucent, dismissible menu", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 400, height: 658 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/api/auth/me", route => route.fulfill({ status: 401, json: { error: "Vui lòng đăng nhập." } }));
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...args: unknown[]) {
      if (type.startsWith("webgl") || type === "experimental-webgl") return null;
      return Reflect.apply(getContext, this, [type, ...args]);
    } as typeof getContext;
  });
  await page.goto("/#home");
  const scene = page.frameLocator(".folia-experience iframe");
  await expect(scene.locator("body")).toHaveClass(/no-webgl/);
  const nav = scene.locator("#nav");
  const login = nav.getByRole("link", { name: "Đăng nhập", exact: true });
  const menu = nav.getByRole("navigation", { name: "Điều hướng chính" });
  for (const width of [320, 400]) {
    await page.setViewportSize({ width, height: 658 });
    await expect(login).toBeVisible();
    const box = (await login.boundingBox())!;
    expect(box.x + box.width).toBeLessThan(width);
    expect(box.height).toBeGreaterThanOrEqual(44);
  }
  await page.screenshot({ path: testInfo.outputPath("mobile-header.png") });
  await nav.getByRole("button", { name: "Mở menu", exact: true }).click();
  await expect(menu).toBeVisible();
  await expect(menu.getByRole("link", { name: "Nghiên cứu", exact: true })).toBeFocused();
  expect(await menu.evaluate(el => {
    const bg = getComputedStyle(el).backgroundColor;
    return bg.includes("/ 0.76") || bg.includes(", 0.76)");
  })).toBeTruthy();
  await page.screenshot({ path: testInfo.outputPath("mobile-menu.png") });
  await page.keyboard.press("Escape");
  await expect(menu).not.toBeVisible();
  await expect(nav.getByRole("button", { name: "Mở menu", exact: true })).toBeFocused();
  await nav.getByRole("button", { name: "Mở menu", exact: true }).click();
  await page.mouse.click(16, 300);
  await expect(menu).not.toBeVisible();
  await login.click();
  await expect(page).toHaveURL(/#login$/);
  await expect(page.getByRole("heading", { name: "Đăng nhập", exact: true })).toBeVisible();
});
