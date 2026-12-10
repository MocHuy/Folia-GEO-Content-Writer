import { expect, test, type Page } from "@playwright/test";

const questions = [
  "Điện thoại XPERIA bền bỉ và chống va đập thế nào?",
  "Điện thoại giúp quản lý lịch hẹn và CRM như thế nào?",
  "Tai nghe văn phòng hỗ trợ ANC và ENC như thế nào?",
];
const prompts = Array.from({ length: 30 }, (_, index) => ({
  id: `p${index + 1}`,
  text: questions[index] ?? `Câu hỏi kiểm thử thứ ${index + 1} về Sony?`,
  topic: "Sản phẩm Sony",
  intent: "informational",
}));

test.beforeEach(async ({ page }) => {
  await page.request.post("/api/auth/login", { data: { username: "user", password: "123" } });
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace = await response.json();
    await route.fulfill({ response, json: { ...workspace,
      ai: { ...workspace.ai, configured: true },
      research: { ...workspace.research, configured: true },
    } });
  });
  await page.route("**/api/b04/inputs", (route) => route.fulfill({ json: [
    { origin: "provider", prompt_set: { topics: ["Sản phẩm Sony"], prompts } },
  ] }));
  await page.route("**/api/articles", (route) => route.request().method() === "POST"
    ? route.fulfill({ status: 400, json: { error: "Đã nhận payload kiểm thử ngoại tuyến." } })
    : route.continue());
  await page.goto("/#articles/new");
  await expect(page.getByLabel("Chủ đề bài viết", { exact: true })).toBeEnabled();
});

async function submit(page: Page) {
  const pending = page.waitForRequest((request) => new URL(request.url()).pathname === "/api/articles" && request.method() === "POST");
  await page.getByRole("button", { name: "Tạo bản thảo", exact: true }).click();
  return (await pending).postDataJSON();
}

test("picking one question sends only that question", async ({ page }) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  await expect(page.getByRole("button", { name: "1 câu mục tiêu" })).toBeVisible();
  expect((await submit(page)).targetPrompts).toEqual([{ id: "p1", text: questions[0] }]);
});

test("secondary questions require explicit selection and can be removed", async ({ page }) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  await page.getByRole("button", { name: "1 câu mục tiêu" }).click();
  const dialog = page.getByRole("dialog", { name: "Nhóm câu hỏi mục tiêu" });
  const secondary = dialog.getByRole("checkbox", { name: questions[1] });
  await expect(secondary).not.toBeChecked();
  await secondary.check();
  expect((await submit(page)).targetPrompts).toEqual([
    { id: "p1", text: questions[0] }, { id: "p2", text: questions[1] },
  ]);
  await expect(page.getByRole("alert")).toBeVisible();
  await page.getByRole("button", { name: "2 câu mục tiêu" }).click();
  await secondary.uncheck();
  expect((await submit(page)).targetPrompts).toEqual([{ id: "p1", text: questions[0] }]);
});

test("typing a new topic clears previous automatic context", async ({ page }) => {
  await page.getByRole("button", { name: questions[0], exact: true }).click();
  const text = "Vật liệu vỏ Xperia 10 VI có đặc điểm gì?";
  await page.getByLabel("Chủ đề bài viết", { exact: true }).fill(text);
  expect((await submit(page)).targetPrompts).toEqual([{ id: "topic", text }]);
});
