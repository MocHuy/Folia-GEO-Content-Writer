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
