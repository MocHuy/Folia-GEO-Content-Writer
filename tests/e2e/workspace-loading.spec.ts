import { test, expect, type Page } from "@playwright/test";
import { build } from "vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

let bundle: string;
test.beforeAll(async () => {
  const out = ".local/test-artifacts/workspace-loading/bundle";
  await build({ configFile: false, envDir: false, logLevel: "silent", plugins: [react()],
    define: { "process.env.NODE_ENV": JSON.stringify("production") },
    build: { outDir: resolve(out), emptyOutDir: false,
      lib: { entry: resolve("tests/e2e/fixtures/workspace-loading.tsx"), name: "WorkspaceFixture", formats: ["iife"] },
      rollupOptions: { output: { entryFileNames: "fixture.js" } } } });
  bundle = readFileSync(`${out}/fixture.js`, "utf8");
});

async function openFixture(page: Page) {
  await page.clock.install();
  await page.route("http://folio.test/", route => route.fulfill({
    contentType: "text/html", body: '<div id="root"></div>',
  }));
  await page.goto("http://folio.test/");
  await page.addScriptTag({ content: bundle });
}

test("a workspace slower than the polling interval still loads without overlapping polls and stays idle when nothing runs", async ({ page }) => {
  let requests = 0;
  let release!: () => void;
  const responseReady = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/workspace", async route => {
    requests += 1;
    await responseReady;
    await route.fulfill({ json: { brand: { name: "Slow newsroom" }, articles: [] } });
  });
  await openFixture(page);
  await expect.poll(() => requests).toBe(1);
  await page.clock.runFor(5400);
  expect(requests).toBe(1);
  await expect(page.getByLabel("Workspace")).toHaveText("Loading workspace");
  release();
  await expect(page.getByLabel("Workspace")).toHaveText("Slow newsroom");
  await expect(page.getByLabel("Connection")).toHaveText("Connected");
  // Idle newsroom (no active running articles) must NOT continuously poll in the background.
  await page.clock.runFor(5400);
  expect(requests).toBe(1);
});

test("an active running workspace polls without overlapping slow requests", async ({ page }) => {
  let requests = 0;
  await page.route("**/api/workspace", async route => {
    requests += 1;
    await route.fulfill({
      json: {
        brand: { name: "Active newsroom" },
        articles: [{ id: "a1", status: "writing" }],
      },
    });
  });
  await openFixture(page);
  await expect.poll(() => requests).toBe(1);
  await expect(page.getByLabel("Workspace")).toHaveText("Active newsroom");
  await page.clock.runFor(3600);
  await expect.poll(() => requests).toBe(2);
});

test("switching newsroom while a slow request is pending keeps the new workspace", async ({ page }) => {
  let release!: () => void;
  const firstReady = new Promise<void>(resolve => { release = resolve; });
  let firstStarted = false;
  await page.route("**/api/workspace", async route => {
    const first = route.request().headers()["x-folio-newsroom"] === "first-room";
    if (first) { firstStarted = true; await firstReady; }
    await route.fulfill({ json: { brand: { name: first ? "Old newsroom" : "New newsroom" } } });
  });
  await openFixture(page);
  await expect.poll(() => firstStarted).toBe(true);
  await page.getByRole("button", { name: "Switch newsroom" }).click();
  await expect(page.getByLabel("Workspace")).toHaveText("New newsroom");
  release();
  await page.clock.runFor(3600);
  await expect(page.getByLabel("Workspace")).toHaveText("New newsroom");
});
