import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

const brand = JSON.parse(readFileSync("data/runtime/b04-trial-brand.json", "utf8"));
const promptSet = JSON.parse(readFileSync("data/runtime/b04-trial-prompts.json", "utf8"));

test("the newsroom Brand page passes the exact saved profile and prompt set between steps", async ({ page }) => {
  const account = { username: `brand_${Date.now().toString(36)}`, password: "password123" };
  expect((await page.request.post("/api/auth/register", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const workspace = await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn thử", brand: { name: "Mộc Trà", description: "Thương hiệu trà thảo mộc của nhóm", audience: "Người pha trà", voice: "Gần gũi", forbidden: "Tuyên bố chưa kiểm chứng" } },
  });
  expect(workspace.ok(), await workspace.text()).toBeTruthy();
  const room = await workspace.json();
  const initialProfile = {
    ...brand,
    attributes: { ...brand.attributes, personas: [] },
    missing_info: [...new Set([...brand.missing_info, "personas", "tagline"])],
  };
  const updatedProfile = { ...brand, version: brand.version + 1 };
  const updatedPromptSet = {
    ...promptSet, brand_profile: { id: updatedProfile.id, version: updatedProfile.version },
  };
  const reference = updatedPromptSet.brand_profile;
  let rejectFirstUpdate = true;
  await page.route("**/api/brand-profiles/analyze", route => {
    const payload = route.request().postDataJSON();
    if (payload.profileId) {
      expect(payload).toEqual({
        profileId: brand.id, expectedVersion: brand.version,
        brief: "Mộc Trà hướng dẫn người mới pha trà tại nhà.\nChân dung khách hàng: Lan cần học cách pha trà.",
      });
      if (rejectFirstUpdate) {
        rejectFirstUpdate = false;
        return route.fulfill({ status: 502, json: { error: "Chưa lưu được thông tin bổ sung." } });
      }
    }
    const profile = payload.profileId ? updatedProfile : initialProfile;
    return route.fulfill({
      json: {
        profile, saved: { id: profile.id, version: profile.version },
        origin: "provider", attempts: 2, repairs: 0, suggestions: [],
      },
    });
  });
  const versionUrl = `**/api/brand-profiles/${reference.id}/versions/${reference.version}`;
  await page.route(`${versionUrl}/prompts`, route => route.fulfill({
    json: { prompt_set: updatedPromptSet, report: { passed: true, issues: [] }, origin: "provider", attempts: 1, repairs: 0 },
  }));

  await page.goto(`/#newsrooms/${room.id}`);
  await page.getByRole("link", { name: "Thương hiệu", exact: true }).click();
  await expect(page).toHaveURL(/\/brand-workflow$/);
  await page.getByRole("textbox", { name: "Brief thương hiệu" }).fill("Mộc Trà hướng dẫn người mới pha trà tại nhà.");
  await page.getByRole("button", { name: "Phân tích brief" }).click();
  const useProfile = page.getByRole("button", { name: "Dùng hồ sơ này" });
  await expect(useProfile).toBeDisabled();
  await page.getByText(/Thông tin có thể bổ sung sau/).click();
  await expect(page.getByRole("textbox", { name: "Khẩu hiệu" })).toHaveValue("");
  const persona = page.getByRole("textbox", { name: "Chân dung khách hàng" });
  await persona.fill("Lan cần học cách pha trà.");
  const save = page.getByRole("button", { name: "Phân tích và lưu bản mới" });
  await save.click();
  await expect(page.getByRole("alert")).toContainText("Chưa lưu được thông tin bổ sung.");
  await expect(persona).toHaveValue("Lan cần học cách pha trà.");
  await expect(useProfile).toBeDisabled();
  await save.click();
  await expect(useProfile).toBeEnabled();
  await page.getByRole("button", { name: "Tạo câu hỏi", exact: true }).click();
  await expect(page.getByLabel("Phiên bản hồ sơ thương hiệu")).toHaveCount(0);
  await expect(page.getByText(`Mộc Trà · v${reference.version}`, { exact: true })).toBeVisible();
  await page.getByLabel("Chủ đề được chọn").fill("Pha trà tại nhà");
  await page.getByRole("button", { name: "Sinh tập prompt" }).click();
  const saved = page.waitForResponse(r => r.url().endsWith("/api/b04/inputs") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Chuyển sang lọc trùng" }).click();
  const response = await saved;
  expect(response.ok()).toBeTruthy();
  const input = await response.json();
  expect(response.request().postDataJSON()).toMatchObject({ brand: updatedProfile, prompt_set: updatedPromptSet });
  await expect(page.getByLabel("Tập prompt / Phiên bản đã lưu")).toHaveValue(input.key);
  await expect(page.getByRole("button", { name: "Bắt đầu B04" })).toBeDisabled();

  await page.route("**/api/brand-profiles", route => {
    expect(route.request().headers()["x-folio-newsroom"]).toBe(room.id);
    return route.fulfill({ json: { items: [brand, reference] } });
  });
  await page.route(versionUrl, route => {
    expect(route.request().headers()["x-folio-newsroom"]).toBe(room.id);
    return route.fulfill({ json: { profile: updatedProfile } });
  });
  await page.reload();
  await expect(page.getByText(`Hồ sơ đã lưu · Mộc Trà · v${reference.version}`)).toBeVisible();
  await page.getByRole("button", { name: "Tạo câu hỏi", exact: true }).click();
  await expect(page.getByText(`Mộc Trà · v${reference.version}`, { exact: true })).toBeVisible();
});

test("B02 automatically previews the homepage and only saves checked information", async ({ page }) => {
  const account = { username: `website_${Date.now().toString(36)}`, password: "password123" };
  expect((await page.request.post("/api/auth/register", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const workspace = await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn website", brand: { name: "Mộc Trà", description: "Thương hiệu trà thảo mộc của nhóm", audience: "Người pha trà", voice: "Gần gũi", forbidden: "Tuyên bố chưa kiểm chứng" } },
  });
  expect(workspace.ok()).toBeTruthy();
  const { id } = await workspace.json();
  const profile = { ...brand, attributes: { ...brand.attributes, website_domains: ["example.org"] } };
  const text = "Trà hoa cúc đóng gói 50 g";
  const url = "https://example.org/";
  const replacement = { ...profile, version: profile.version + 1, attributes: { ...profile.attributes, products: [text] } };
  await page.route("**/api/brand-profiles/analyze", route => route.fulfill({
    json: { profile, saved: { id: profile.id, version: profile.version }, origin: "provider", attempts: 2, repairs: 0, suggestions: [] },
  }));
  await page.route(`**/api/brand-profiles/${profile.id}/versions/${profile.version}/website`, route => {
    const body = route.request().postDataJSON();
    if (!body.selected_sources) {
      expect(body).toEqual({ url, discover: true });
      return route.fulfill({ json: { url, suggestions: [{ field: "products", text, current: [] }] } });
    }
    expect(body).toEqual({ selected_sources: { [url]: [{ field: "products", text }] } });
    return route.fulfill({ json: { profile: replacement, saved: { id: profile.id, version: replacement.version } } });
  });
  await page.goto(`/#newsrooms/${id}/brand-workflow`);
  await page.getByRole("textbox", { name: "Brief thương hiệu" }).fill("Mộc Trà hướng dẫn pha trà tại nhà.");
  await page.getByRole("button", { name: "Phân tích brief" }).click();
  await expect(page.getByRole("link", { name: url })).toBeVisible();
  const save = page.getByRole("button", { name: "Lưu thông tin đã chọn" });
  await expect(save).toBeDisabled();
  await page.getByRole("checkbox", { name: new RegExp(text) }).check();
  await save.click();
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Tạo câu hỏi", exact: true }).click();
  await expect(page.getByText(`Mộc Trà · v${replacement.version}`, { exact: true })).toBeVisible();
});
