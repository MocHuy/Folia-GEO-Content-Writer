import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
import { joinHalves } from "../../src/features/admin/uc01-report-model";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { build } from "vite";
import react from "@vitejs/plugin-react";

let bundle: string;
let fontCss: string;
test.beforeAll(async () => {
  await build({
    configFile: false,
    envDir: false,
    logLevel: "silent",
    plugins: [react()],
    define: { "process.env.NODE_ENV": JSON.stringify("production") },
    build: {
      outDir: resolve(".local/test-artifacts/brand-panels/bundle"),
      emptyOutDir: false,
      lib: {
        entry: resolve("tests/e2e/fixtures/brand-panels.tsx"),
        name: "BriefPanelTest",
        formats: ["iife"],
      },
      rollupOptions: { output: { entryFileNames: "panel.js" } },
    },
  });
  bundle = readFileSync(".local/test-artifacts/brand-panels/bundle/panel.js", "utf8");
  fontCss = [400,500,600,700].map(weight => readFileSync(`node_modules/@fontsource/be-vietnam-pro/${weight}.css`, 'utf8')
    .replace(/url\(['"]?\.\/files\/([^)'" ]+)['"]?\)/g, (_, file) => `url(data:font/woff2;base64,${readFileSync(`node_modules/@fontsource/be-vietnam-pro/files/${file}`).toString('base64')})`)).join('\n');
});

for (const missing of [false, true]) {
  test(`UC05 overview separates saved online scoring from offline rules (empty: ${missing})`, async ({ page }) => {
    await page.setViewportSize({ width: 1366, height: 850 });
    await page.setContent('<div id="root"></div>');
    await page.evaluate(evaluationLegacy => Object.assign(window, { evaluation: "UC-05", evaluationLegacy }), missing);
    await page.addScriptTag({ content: bundle });
    await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") + fontCss });
    const row = page.getByRole("row", { name: /UC-05/ });
    const detail = page.getByRole("region", { name: "Chi tiết UC-05" });
    await expect(row).toContainText("1/1 khớp luật offline");
    await expect(detail.getByRole("heading", { name: "Kết quả chấm online" })).toBeVisible();
    await expect(detail.getByRole("link", { name: "Mở trang chấm bài" })).toBeVisible();
    if (missing) {
      await expect(row).toContainText("Chưa có điểm online");
      await expect(detail).toContainText("Chưa có điểm online");
    } else {
      await expect(row).toContainText("61/66 (92,4%) đồng thuận online");
      for (const metric of ["61/66 (92,4%)", "7/8 (87,5%)", "11/13 (84,6%)"])
        await expect(detail.getByText(metric, { exact: true })).toBeVisible();
      await expect(detail).toContainText("Nhãn đối chiếu đang chờ nhóm duyệt");
      await page.setViewportSize({ width: 390, height: 844 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
      await expect(detail.getByText("61/66 (92,4%)", { exact: true })).toBeVisible();
    }
    expect(await page.evaluate(() => (window as any).workflowCalls.filter((r: any) => r.body))).toHaveLength(0);
  });
}

for (const uc of ["UC-01", "UC-07"] as const) {
  test(`${uc} reader filters, navigates and never starts model calls`, async ({ page }) => {
    await page.setViewportSize({ width: 1366, height: 850 });
    await page.setContent('<html><body><div id="root"></div></body></html>');
    await page.evaluate(value => Object.assign(window, { evaluation: value, brandReader: true }), uc);
    await page.addScriptTag({ content: bundle });
    await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") });
    await page.addStyleTag({content:fontCss});
    await page.evaluate(() => document.fonts.ready);
    const choice = page.locator('.brand-case-browser-list button[aria-current="true"]');
    await expect(choice).toContainText(uc === "UC-01" ? "i01" : "v01");
    await expect(page.getByText('Chấm riêng câu này',{exact:true})).toHaveCount(0);
    await expect(page.getByRole('button',{name:'Chấm ca này',exact:true})).toHaveCount(0);
    if (uc === "UC-07") await expect(page.locator("mark[data-entity=brand]").first()).toBeVisible();
    await page.getByRole("button", { name: "Ca tiếp theo" }).click();
    await expect(page.locator(".brand-grader-result-tag")).toContainText("Lệch nhãn");
    await page.getByRole("combobox", { name: "Lọc kết quả" }).selectOption("mismatch");
    await expect(page.locator(".brand-case-browser-list button")).toHaveCount(1);
    await page.getByRole("searchbox").fill("không có câu này");
    await expect(page.getByText(/Không có ca phù hợp/)).toBeVisible();
    await page.getByRole("searchbox").clear();
    await page.getByRole("combobox", { name: "Lọc kết quả" }).selectOption("pending");
    await expect(choice).toContainText(uc === "UC-01" ? "i03" : "v03");
    await page.getByRole('combobox', {name:'Lọc kết quả'}).selectOption('all');
    await page.locator('.brand-case-browser-list button').first().click();
    await page.locator(".brand-case-browser-list").evaluate(el => { el.scrollTop = 0; });
    await page.mouse.move(0,0);
    await page.screenshot({path:`.local/test-artifacts/brand-panels/grading-reader-${uc}.png`,fullPage:true});
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBeTruthy();
    expect(await page.evaluate(() => (window as any).workflowCalls.filter((r: any) => r.body).length)).toBe(0);
  });
  test(`${uc} overview keeps two columns and sends no model requests`, async ({ page }) => {
    await page.setContent('<div id="root"></div>');
    await page.evaluate(value => Object.assign(window,{evaluation:value,evaluationLegacy:true}),uc);
    await page.addScriptTag({content:bundle});
    await page.addStyleTag({content:readFileSync('.local/test-artifacts/brand-panels/bundle/folio-geo-studio.css','utf8')+fontCss});
    await page.evaluate(() => document.fonts.ready);
    await expect(page.locator('.admin-eval-layout > .table-scroll')).toBeVisible();
    await expect(page.getByRole('link',{name:'Mở trang nghiệm thu'})).toBeVisible();
    await expect(page.getByRole('checkbox')).toHaveCount(0);
    await expect(page.getByRole('button',{name:/Chấm toàn bộ|Bắt đầu lượt/})).toHaveCount(0);
    await expect(page.getByText('Offline test stub',{exact:false})).toHaveCount(0);
    if(uc==='UC-01') await expect(page.locator('.acc-summary')).toContainText('3/5 eval case đạt');
    else await expect(page.locator('.acc-summary')).toContainText('5/6 đạt');
    // The list shows the latest acceptance run only.
    await expect(page.getByRole('row',{name:/UC-01/}).getByRole('cell').last()).toHaveText('3/5 đạt');
    await expect(page.getByRole('row',{name:/UC-07/}).getByRole('cell').last()).toHaveText('5/6 đạt');
    await page.setViewportSize({width:1366,height:950});
    await page.mouse.move(0,0);
    await page.screenshot({path:`.local/test-artifacts/brand-panels/batch-overview-${uc}.png`,fullPage:true});
    await page.setViewportSize({width:390,height:844});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
    expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
  });
}

async function mount(
  page: Page,
  fresh = false,
  workflow = false,
  restored = false,
) {
  // Inline the offline bundle: no localhost navigation or external provider requests.
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.evaluate((value) => {
    (window as any).briefNew = value;
  }, fresh);
  await page.evaluate(
    (value) => {
      Object.assign(window, value);
    },
    { workflow, restored },
  );
  await page.addScriptTag({ content: bundle });
  await page.addStyleTag({
    content: readFileSync(
      ".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css",
      "utf8",
    ),
  });
}

test("UC07 batch grading is explicit, can repeat and handles an old analyzer", async ({ page }) => {
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-07',evaluationLegacy:true,brandReader:true}));
  await page.addScriptTag({content:bundle});
  const start=page.getByRole('button',{name:'Bắt đầu chấm',exact:true});
  await expect(start).toBeEnabled();
  await expect(page.getByText(/Báo cáo cả bộ dùng bộ phân tích cũ/)).toBeVisible();
  await start.click();
  await page.getByRole('dialog').getByRole('button',{name:'Hủy'}).click();
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
  for(let i=0;i<2;i++) {
    await start.click();
    await page.getByRole('dialog').getByRole('button',{name:'Chấm',exact:true}).click();
    await expect(start).toBeEnabled();
  }
  await expect(page.getByText(/Báo cáo cả bộ dùng bộ phân tích cũ/)).toHaveCount(0);
  const calls=await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body));
  expect(calls).toHaveLength(2);
  expect(calls.every((r:any)=>r.path==='/api/admin/evaluations/brand-model/visibility' && r.body.new_run===true)).toBeTruthy();
});

test("brief editor opens as a compact, dismissible popover without moving the profile", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await mount(page);
  await page.addStyleTag({ content: fontCss });
  const trigger = page.getByRole("button", { name: /Xem hoặc sửa brief/ });
  const edit = page.getByRole("button", { name: "Chỉnh sửa", exact: true });
  const apply = page.getByRole("button", { name: "Dùng hồ sơ này" });
  const heading = page.getByRole("heading", { name: "Hồ sơ thương hiệu hiện tại" });
  const popup = page.getByRole("dialog", { name: "Chỉnh brief thương hiệu" });
  const brief = popup.getByRole("textbox", { name: "Brief thương hiệu", exact: true });

  await expect(trigger).toHaveAttribute("aria-expanded", "false");
  await expect(popup).toHaveCount(0);
  expect((await trigger.boundingBox())!.y).toBe((await edit.boundingBox())!.y);
  expect((await trigger.boundingBox())!.x).toBeLessThan((await edit.boundingBox())!.x);
  const before = await heading.boundingBox();
  await trigger.click();
  await expect(brief).toBeFocused();
  expect(await heading.boundingBox()).toEqual(before);
  await brief.fill("Brief nháp về sổ tay tái chế.");
  await expect(apply).toBeDisabled();
  await page.screenshot({ path: testInfo.outputPath("brief-popover-desktop.png") });
  await page.keyboard.press("Escape");
  await expect(popup).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await trigger.click();
  await expect(brief).toHaveValue("Brief nháp về sổ tay tái chế.");
  await heading.click();
  await expect(popup).toHaveCount(0);

  await page.setViewportSize({ width: 390, height: 844 });
  await trigger.click();
  const mobile = (await popup.boundingBox())!;
  expect(mobile.x).toBeGreaterThanOrEqual(0);
  expect(mobile.x + mobile.width).toBeLessThanOrEqual(390);
  await page.screenshot({ path: testInfo.outputPath("brief-popover-mobile.png") });
  await popup.getByRole("button", { name: "Đóng phần nhập brief" }).click();
  await expect(popup).toHaveCount(0);
  expect(await page.evaluate(() => (window as any).briefCalls.length)).toBe(0);
});

test("saved profile remains visible during edit, pending request, failure and retry", async ({
  page,
}) => {
  await mount(page);
  const heading = page.getByRole("heading", {
    name: "Hồ sơ thương hiệu hiện tại",
  });
  await expect(heading).toBeVisible();
  await page.getByRole("button", { name: /Xem hoặc sửa brief/ }).click();
  const brief = page.getByRole("textbox", {
    name: "Brief thương hiệu",
    exact: true,
  });
  const text =
    "Tên thương hiệu: Mộc Trà\nNội dung cần tránh: Cam kết chưa có căn cứ.";
  await brief.fill(text);
  await expect(heading).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Dùng hồ sơ này" }),
  ).toBeDisabled();
  await page.evaluate(() => {
    (window as any).briefMode = "pending";
  });
  await page
    .getByRole("button", { name: "Phân tích brief", exact: true })
    .click();
  await expect(
    page.getByText("Đang phân tích brief…", { exact: true }),
  ).toBeVisible();
  await expect(heading).toBeVisible();
  await page.evaluate(() => {
    (window as any).finishBrief();
  });
  await expect(page.getByRole("alert")).toContainText("Trích xuất thất bại");
  await expect(heading).toBeVisible();
  await expect(brief).toHaveValue(text);
  await expect(page.locator(".brief-state").getByText("Đã lưu", { exact: true })).toBeVisible();
  await page.evaluate(() => {
    (window as any).briefMode = "success";
  });
  await page
    .getByRole("button", { name: "Phân tích brief", exact: true })
    .click();
  await expect(page.locator(".brief-state").getByText("Đã lưu", { exact: true })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Dùng hồ sơ này" }),
  ).toBeEnabled();
  const calls = await page.evaluate(() => (window as any).briefCalls);
  expect(calls).toHaveLength(2);
  expect(calls[0].previous.version).toBe(1);
  expect(calls[1].previous.version).toBe(1);
});

test("first analysis failure is visible without a saved profile", async ({
  page,
}) => {
  await mount(page, true);
  await page
    .getByRole("textbox", { name: "Brief thương hiệu", exact: true })
    .fill("Tên thương hiệu: Mây Vải");
  await page
    .getByRole("button", { name: "Phân tích brief", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText("Trích xuất thất bại");
  await expect(
    page.getByRole("heading", { name: "Hồ sơ thương hiệu hiện tại" }),
  ).toHaveCount(0);
});

test("question composer offers five AI topics but allows only three selections", async ({ page }) => {
  await mount(page, false, true);
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  await page.getByRole("button", { name: "Gợi ý chủ đề AI", exact: true }).click();
  const suggestions = page.getByRole("group", { name: "Gợi ý chủ đề từ AI" }).getByRole("button");
  await expect(suggestions).toHaveCount(5);
  for (let i = 0; i < 3; i++) await suggestions.nth(i).click();
  await expect(suggestions.nth(3)).toBeDisabled();
  await expect(suggestions.nth(4)).toBeDisabled();
  await suggestions.first().click();
  await expect(suggestions.nth(4)).toBeEnabled();
  expect(await page.evaluate(() => (window as any).workflowCalls.find((row: any) =>
    row.path === "/api/newsrooms/suggest-topics")?.body.suggestionCount)).toBe(5);
});

test("recreate flow selects old questions from the chosen topic and submits only checked ids", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.setContent('<div id="root"></div>');
  await page.evaluate(() => Object.assign(window, { workflow: true, restored: true, reuseQuestions: true, jobRunning: false }));
  await page.addScriptTag({ content: bundle });
  await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") + fontCss });
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  await page.getByRole("button", { name: "Tạo lại bộ câu hỏi", exact: true }).click();
  const menu = page.locator("summary").filter({ hasText: "Chọn từ câu hỏi cũ" });
  await menu.click();
  await page.locator(".prompt-reuse-group button").first().click();
  await page.locator(".prompt-topic-card summary").click();
  const checkbox = page.locator(".prompt-reuse-option input").first();
  await expect(checkbox).not.toBeChecked();
  await checkbox.check();
  await expect(page.getByText("Giữ nguyên 1 câu cũ, sinh thêm 29 câu mới.")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("reuse-questions-desktop.png") });
  await page.keyboard.press("Escape");
  await expect(checkbox).not.toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator(".prompt-topic-card summary").click();
  const popover = (await page.locator(".prompt-topic-card .prompt-reuse-content").boundingBox())!;
  expect(popover.x).toBeGreaterThanOrEqual(0);
  expect(popover.x + popover.width).toBeLessThanOrEqual(390);
  await page.keyboard.press("Escape");
  await expect(checkbox).not.toBeVisible();
  await page.getByRole("button", { name: "Tạo bộ câu hỏi", exact: true }).click();
  await expect.poll(() => page.evaluate(() => (window as any).workflowCalls.find((row: any) =>
    row.path.endsWith("/prompt-jobs") && row.body)?.body?.reuse)).toEqual({
      sourceKey: "reuse-fixture-output",
      promptIds: [JSON.parse(readFileSync("data/runtime/b04-trial-prompts.json", "utf8")).prompts[0].id],
    });
});

test("one action generates, saves and starts dedup exactly once", async ({
  page,
}) => {
  await mount(page, false, true);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  await page.getByRole("button", { name: "Dùng hồ sơ này" }).click();
  await page.getByLabel("Chủ đề được chọn").fill("Chọn túi đi học");
  await page
    .getByRole("button", { name: "Tạo bộ câu hỏi", exact: true })
    .click();
  await expect(
    page.getByText("Cần bạn rà soát các cặp câu", { exact: true }),
  ).toBeVisible();
  const calls = await page.evaluate(() => (window as any).workflowCalls);
  // One request starts the server job; the page itself neither saves the set nor starts dedup.
  const sent = calls.filter((c: any) => c.body && !c.path.endsWith("/preview"));
  expect(sent.map((c: any) => c.path.split("/").pop())).toEqual(["prompt-jobs"]);
  expect(sent[0].body).toEqual({ topics: ["Chọn túi đi học"], activate: false });
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/questions-review-1440.png", fullPage: true });
  // While the pairs wait for review the progress line says so; a disabled run card would only repeat it.
  await expect(
    page.getByRole("region", { name: "Cấu hình phiên bản và thực thi" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("list", { name: "Tiến trình tạo bộ câu hỏi" }).getByRole("listitem").nth(2),
  ).toHaveAttribute("data-state", "attention");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    )
    .toBe(true);
});

test("a run started before a reload is shown and its result opens", async ({ page }) => {
  await page.setContent('<html><body></body></html>');
  await page.evaluate(() => Object.assign(window, { jobRunning: true }));
  await mount(page, false, true);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  await expect(page.getByText(/Đang sinh câu hỏi cho \d chủ đề/)).toBeVisible();
  // The topic form stays locked, so a second paid run cannot start.
  await expect(page.getByRole("button", { name: "Tạo bộ câu hỏi", exact: true })).toHaveCount(0);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/questions-job-running-1440.png", fullPage: true });
  await page.evaluate(() => Object.assign(window, { jobRunning: false }));
  await expect(page.getByText("Cần bạn rà soát các cặp câu", { exact: true })).toBeVisible();
  const calls = await page.evaluate(() => (window as any).workflowCalls);
  expect(calls.filter((c: any) => c.body)).toHaveLength(0);
});

test("a failed run says why and offers one retry", async ({ page }) => {
  await page.setContent('<html><body></body></html>');
  await page.evaluate(() => Object.assign(window, { jobFailure: true }));
  await mount(page, false, true);
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  await page.getByRole("button", { name: "Dùng hồ sơ này" }).click();
  await page.getByLabel("Chủ đề được chọn").fill("Chọn túi đi học");
  await page.getByRole("button", { name: "Tạo bộ câu hỏi", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Chưa tạo được bộ câu hỏi đạt chuẩn.");
  await page.evaluate(() => Object.assign(window, { jobFailure: false }));
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.getByText("Cần bạn rà soát các cặp câu", { exact: true })).toBeVisible();
});

test("opening a saved workflow never starts provider calls automatically", async ({
  page,
}) => {
  await mount(page, false, true, true);
  await expect(
    page.getByRole("button", { name: "Dùng hồ sơ này" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  await expect(
    page.getByText("Cần bạn rà soát các cặp câu", { exact: true }),
  ).toBeVisible();
  const calls = await page.evaluate(() => (window as any).workflowCalls);
  expect(calls.filter((c: any) => c.body)).toHaveLength(0);
});


test('UC01 acceptance run needs confirmation and sends the token cap', async ({page}) => {
  await page.setViewportSize({width:1366,height:900});
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-01',evaluationLegacy:true,uc01Report:'',uc01Nav:[]}));
  await page.addScriptTag({content:bundle});
  await page.addStyleTag({content:readFileSync('.local/test-artifacts/brand-panels/bundle/folio-geo-studio.css','utf8')+fontCss});
  const start=page.getByRole('button',{name:'Chạy lượt nghiệm thu'});
  await start.click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('Khoảng 200.000 token');
  await expect(dialog).toContainText('500.000');
  await dialog.getByRole('button',{name:'Hủy'}).click();
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
  await start.click();
  await page.getByRole('dialog').getByRole('button',{name:'Chạy',exact:true}).click();
  const calls=await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body));
  expect(calls).toHaveLength(1);
  expect(calls[0]).toMatchObject({path:'/api/admin/evaluations/brand-model/intent',body:{confirm_provider:true,include_scenarios:true,token_budget:500000}});
});

test('UC01 grading page links to the acceptance page instead of starting a run', async ({page}) => {
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-01',evaluationLegacy:true,brandReader:true}));
  await page.addScriptTag({content:bundle});
  await expect(page.getByRole('link',{name:'Chạy lượt mới ở trang nghiệm thu'})).toHaveAttribute('href','#admin/evaluations/UC-01/nghiem-thu');
  await expect(page.getByRole('button',{name:'Bắt đầu chấm',exact:true})).toHaveCount(0);
});


test('batch progress disables duplicate starts and stops polling after completion', async ({page}) => {
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-07',evaluationLegacy:true,brandReader:true}));
  await page.addScriptTag({content:bundle});
  await page.evaluate(()=> {
    const original=window.fetch; let active=false; let polls=0;
    window.fetch=async (url,options)=> {
      const response=await original(url,options); const value=await response.json();
      if(options?.method==='POST') active=true;
      if(active && !options?.method && ++polls<=1) value.progress={suite:'visibility',completed:10,total:50};
      return new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}});
    };
  });
  await page.getByRole('button',{name:'Bắt đầu chấm',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Chấm',exact:true}).click();
  await expect(page.getByRole('progressbar')).toHaveAttribute('value','10');
  await expect(page.getByRole('button',{name:'Đang chấm…',exact:true})).toBeDisabled();
  await expect(page.getByRole('progressbar')).toHaveCount(0);
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(1);
});

test('continuing a partial suite preserves completed predictions', async ({page}) => {
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-07',evaluationLegacy:true,brandReader:true}));
  await page.addScriptTag({content:bundle});
  await page.getByRole('heading',{name:'UC-07: 50 câu trả lời'}).waitFor();
  await page.evaluate(()=> {
    const original=window.fetch;
    window.fetch=async (url,options)=> {
      const response=await original(url,options); const value=await response.json();
      if(!options?.method) {value.report.uc07.submitted=10;value.report.uc07.status='incomplete';}
      return new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}});
    };
  });
  await page.getByRole('button',{name:'Tải lại',exact:true}).click();
  const resume=page.getByRole('button',{name:'Tiếp tục',exact:true});
  await expect(resume).toBeEnabled();
  await resume.click();
  await page.getByRole('dialog').getByRole('button',{name:'Chấm',exact:true}).click();
  const calls=await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body));
  expect(calls).toHaveLength(1);
  expect(calls[0].body).toEqual({confirm_provider:true,new_run:false});
});


test('UC01 acceptance page maps runs to the course criteria without model calls', async ({page}) => {
  await page.setViewportSize({width:1366,height:1000});
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-01',evaluationLegacy:true,uc01Report:'',uc01Nav:[]}));
  await page.addScriptTag({content:bundle});
  await page.addStyleTag({content:readFileSync('.local/test-artifacts/brand-panels/bundle/folio-geo-studio.css','utf8')+fontCss});
  await page.evaluate(() => document.fonts.ready);
  // One sheet: the verdict names what is still open, each part sits behind its own tab.
  await expect(page.locator('.acc-score')).toHaveText(['3/5eval case đạt','4/6tiêu chí đạt']);
  await expect(page.locator('.acc-verdict')).toContainText('Eval case chưa đạt: 1, 5');
  // The eval cases of the brief come first and keep its numbering.
  await expect(page.getByRole('list',{name:'Eval case của đề bài'}).getByRole('listitem')).toHaveCount(5);
  await page.mouse.move(0,0);
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc01-acceptance.png',fullPage:true});
  await page.getByRole('tab',{name:'Tiêu chí chấp nhận'}).click();
  const criteria=page.getByRole('list',{name:'Tiêu chí của đề bài'});
  await expect(criteria.getByRole('listitem')).toHaveCount(6);
  await expect(criteria.getByRole('listitem').filter({hasText:'3. Không trùng nghĩa'})).toContainText('1/2 lượtChưa đạt');
  await expect(criteria.getByRole('listitem').filter({hasText:'1. Đầu ra hợp lệ theo schema'})).toContainText('2/2 lượtĐạt');
  await page.mouse.move(0,0);
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc01-acceptance-criteria.png',fullPage:true});
  await page.getByRole('tab',{name:'Các lượt'}).click();
  const runs=page.getByRole('tabpanel');
  await expect(runs).toContainText('8/10 eval case đạt');
  await expect(runs.getByRole('row',{name:/Lượt \d, 07\/12\/2026 16:00/})).toContainText('210.000');
  // The picker numbers the runs by time and says how each one ended.
  await expect(page.locator('.acc-picker option')).toHaveText([/^Lượt 2, .+, đạt \d\/5$/,/^Lượt 1, .+, đạt \d\/5$/]);
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc01-acceptance-runs.png',fullPage:true});
  // Every scenario starts closed; opening one shows its checks and why it failed.
  await page.getByRole('tab',{name:'Eval case'}).click();
  const cases=page.getByRole('list',{name:'Eval case của đề bài'});
  await expect(cases.getByRole('button',{expanded:true})).toHaveCount(0);
  await cases.getByRole('button',{name:'Brief đầy đủ'}).click();
  await expect(cases).toContainText('Chưa đủ 30 câu');
  await expect(cases).not.toContainText('too_few_prompts');
  await expect(cases).toContainText('0,931');
  await cases.getByText('Câu tự bỏ vì trùng câu trả lời').click();
  await expect(cases).toContainText('Bỏ p-31, giữ p-20, cosine 0,84. Bộ rà cặp: Cùng so giá hai cỡ sổ.');
  await expect(cases).toContainText('p-31: Sổ A5 hay A6 rẻ hơn khi ghi hạn nộp?');
  await cases.getByText(/^Bộ câu hỏi ứng viên/).click();
  await cases.getByRole('button',{name:/Giao dịch 6/}).click();
  await expect(cases.locator('.acc-prompts tbody tr')).toHaveCount(6);
  await page.mouse.move(0,0);
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc01-acceptance-case.png',fullPage:true});
  // A dot in the runs table opens that scenario of that run.
  await page.getByRole('tab',{name:'Các lượt'}).click();
  await page.getByRole('row',{name:/07\/12\/2026 15:00/}).getByRole('button',{name:'Brief thiếu danh mục sản phẩm: Đạt'}).click();
  await expect(page.getByRole('tab',{name:'Eval case'})).toHaveAttribute('aria-selected','true');
  await expect(cases.getByRole('button',{name:'Brief thiếu danh mục sản phẩm',expanded:true})).toBeVisible();
  await cases.getByText('Brief và hồ sơ trích xuất').click();
  await expect(cases).toContainText('sản phẩm, tên khác');
  await expect(cases).toContainText('Thương hiệu bán những sản phẩm nào?');
  expect(await page.evaluate(()=>(window as any).uc01Nav.at(-1))).toBe('admin/evaluations/UC-01/nghiem-thu/trial-scenario-uc01-20261207/missing-products');
  await page.getByRole('tab',{name:'40 câu ý định'}).click();
  await expect(page.getByRole('tabpanel')).toContainText('chưa kiểm chéo');
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc01-acceptance-labels.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
});


test('UC07 summary says when the measurements cannot be read', async ({page}) => {
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-07',evaluationLegacy:true,failMeasurements:true}));
  await page.addScriptTag({content:bundle});
  const summary=page.locator('.acc-summary');
  await expect(summary).toContainText('Chưa đọc được');
  await expect(summary).not.toContainText('Đang tải');
});

test('UC07 acceptance page never shows unloaded results as missing', async ({page}) => {
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-07',evaluationLegacy:true,uc07Report:'',uc01Nav:[],slowMeasurements:true}));
  await page.addScriptTag({content:bundle});
  const verdict=page.locator('.acc-verdict');
  await expect(verdict).toContainText('Đang tải kết quả đã lưu');
  // The eval cases do not wait for the measurements, which are recounted and slower.
  await expect(page.getByRole('list',{name:'Eval case của đề bài'}).getByRole('listitem')).toHaveCount(6);
  await expect(verdict).toContainText('Đang tải kết quả đã lưu');
  await expect(verdict).not.toContainText('Tiêu chí chưa có dữ liệu');
  await expect(page.locator('.acc-score').nth(1)).toContainText('…/5');
  await expect(verdict).not.toContainText('Đang tải kết quả đã lưu');
  await expect(page.locator('.acc-score').nth(1)).not.toContainText('…');
});

test('UC07 acceptance page reads scenarios and before/after measurements without model calls', async ({page}) => {
  await page.setViewportSize({width:1366,height:1000});
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-07',evaluationLegacy:true,uc07Report:'',uc01Nav:[]}));
  await page.addScriptTag({content:bundle});
  await page.addStyleTag({content:readFileSync('.local/test-artifacts/brand-panels/bundle/folio-geo-studio.css','utf8')+fontCss});
  await page.evaluate(() => document.fonts.ready);
  const criteria=page.getByRole('list',{name:'Tiêu chí của đề bài'});
  const line=(text:string)=>criteria.getByRole('listitem').filter({hasText:text});
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc07-acceptance.png',fullPage:true});
  await expect(page.getByRole('list',{name:'Eval case của đề bài'}).getByRole('listitem')).toHaveCount(6);
  await page.getByRole('tab',{name:'Tiêu chí chấp nhận'}).click();
  await expect(criteria.getByRole('listitem')).toHaveCount(5);
  await expect(line('2. Báo cáo Trước và Sau')).toContainText('Chờ');
  await expect(line('5. Lỗi API 429')).toContainText('1/1 lượtĐạt');
  await expect(line('đủ 5 chỉ số')).toContainText('1 lần đo');
  await expect(page.getByText('chạy trước khi đổi lời dặn AI',{exact:false})).toBeVisible();
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc07-acceptance-criteria.png',fullPage:true});
  await page.getByRole('tab',{name:'Eval case'}).click();
  const cases=page.getByRole('list',{name:'Eval case của đề bài'});
  await cases.getByRole('button',{name:'Nhắc bằng alias hoặc viết không dấu'}).click();
  await expect(cases.locator('mark[data-entity=brand]')).toHaveText('Cửa Hàng Mẫu');
  await expect(cases.getByRole('list',{name:'Kiểm tra'})).toContainText('Nhận lỗi gõ: chưa đạt');
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc07-acceptance-case.png',fullPage:true});
  // Opening another scenario closes the first one.
  await cases.getByRole('button',{name:'API trả lỗi 429'}).click();
  await expect(cases.getByRole('button',{expanded:true})).toHaveCount(1);
  await expect(cases).toContainText('1 giây, 2 giây');
  await expect(cases).toContainText('429 quá giới hạn, hết thời gian chờ');
  await page.getByRole('tab',{name:'Trước và Sau'}).click();
  const metrics=page.getByRole('list',{name:'Chỉ số Trước và Sau'});
  await expect(metrics.getByRole('listitem').filter({hasText:'Lượt nhắc thương hiệu'})).toContainText('Độ lệch chuẩn 0 và 0,5');
  await expect(metrics.getByRole('listitem').filter({hasText:'Tỷ trọng lượt nhắc'})).toContainText('80%');
  await expect(metrics.getByRole('listitem').filter({hasText:'Trích dẫn website'})).toContainText('Chưa so được');
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc07-acceptance-measure.png',fullPage:true});
  await page.getByRole('tab',{name:'50 câu có nhãn'}).click();
  await expect(page.getByRole('tabpanel')).toContainText('chưa kiểm chéo độc lập');
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
  // Running needs a confirmation and sends the token cap.
  await page.getByRole('button',{name:'Chạy lượt nghiệm thu'}).click();
  await expect(page.getByRole('dialog')).toContainText('400.000');
  await page.getByRole('dialog').getByRole('button',{name:'Chạy',exact:true}).click();
  const calls=await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body));
  expect(calls).toHaveLength(1);
  expect(calls[0]).toMatchObject({path:'/api/admin/evaluations/brand-model/uc07',body:{confirm_provider:true,token_budget:400000}});
});


for (const hopBack of [false,true]) {
 test(`switching newsroom ${hopBack?'and back ':''}stops a delayed automatic save`,async({page})=>{
  await page.setContent('<div id="root"></div>');
  await page.addScriptTag({content:bundle});
  const result=await page.evaluate(async hop=>{
   const scope=(window as any).newsroomScopeFixture;
   scope.setActiveNewsroom('newsroom-a');
   let release!:(value:Response)=>void;
   const calls:{path:string;room:string|null}[]=[];
   window.fetch=async(url,options)=>{
    calls.push({path:String(url),room:new Headers(options?.headers).get('X-Folio-Newsroom')});
    return new Promise<Response>(resolve=>{release=resolve;});
   };
   const operation=scope.request('/brand-profiles/source/prompts').then(()=>scope.request('/b04/inputs',{method:'POST',body:'{}'}));
   scope.setActiveNewsroom('newsroom-b');
   if(hop) scope.setActiveNewsroom('newsroom-a');
   release(new Response(JSON.stringify({report:{passed:true}}),{headers:{'Content-Type':'application/json'}}));
   let error='';try{await operation;}catch(problem){error=(problem as Error).message;}
   return {calls,error};
  },hopBack);
  expect(result.calls).toEqual([{path:'/api/brand-profiles/source/prompts',room:'newsroom-a'}]);
  expect(result.error).toContain('chuyển tòa soạn');
 });
}

test('a pending response can continue within the same newsroom',async({page})=>{
 await page.setContent('<div id="root"></div>');await page.addScriptTag({content:bundle});
 const result=await page.evaluate(async()=>{
  const scope=(window as any).newsroomScopeFixture;scope.setActiveNewsroom('newsroom-a');
  const calls:string[]=[];
  window.fetch=async(url)=>{calls.push(String(url));return new Response('{}',{headers:{'Content-Type':'application/json'}});};
  await scope.request('/brand-profiles/source/prompts');
  scope.setActiveNewsroom('newsroom-a');
  await scope.request('/b04/inputs',{method:'POST',body:'{}'});
  return calls;
 });
 expect(result).toEqual(['/api/brand-profiles/source/prompts','/api/b04/inputs']);
});

async function mountVisibility(page: Page, mode: "setup" | "results" | "running" | "errors") {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.evaluate(value => {
    Object.assign(window, { visibility: value });
    // The inline harness is not a secure context; the app runs on localhost where randomUUID exists.
    if (!crypto.randomUUID) Object.assign(crypto, { randomUUID: () => "00000000-0000-4000-8000-000000000000" });
  }, mode);
  await page.addScriptTag({ content: bundle });
  await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") });
  await page.addStyleTag({ content: fontCss });
  await page.evaluate(() => document.fonts.ready);
}

test("UC07 first run is a checklist that names what is missing", async ({ page }) => {
  await mountVisibility(page, "setup");
  const setup = page.getByRole("region", { name: "Cấu hình phép đo" });
  await expect(setup.getByText("Kho tri thức đang trống.", { exact: false })).toBeVisible();
  await expect(setup.getByRole("status")).toHaveText("Cần ít nhất một tài liệu trong Kho tri thức.");
  await expect(setup.getByRole("button", { name: "Bắt đầu đo" })).toBeDisabled();
  await expect(setup.getByRole("checkbox")).toHaveCount(0);
  await expect(setup.getByText("Bài viết của bạn có giúp AI nhắc đến thương hiệu nhiều hơn không?")).toBeVisible();
  await expect(setup.getByText("Tùy chọn nâng cao")).toHaveCount(0);
  await expect(page.getByText("Offline test stub")).toHaveCount(0);
  await setup.getByRole("button", { name: "Mở Kho tri thức" }).click();
  await setup.getByRole("button", { name: "Mở Bài viết" }).click();
  expect(await page.evaluate(() => (window as any).visibilityNav)).toEqual(["sources", "articles"]);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-setup-1440.png", fullPage: true });
});

test("UC07 results lead with a plain summary and a new run reuses the checklist", async ({ page }) => {
  await mountVisibility(page, "results");
  await expect(page.getByText("Sau khi thêm bài viết, lượt nhắc thương hiệu", { exact: false })).toBeVisible();
  await expect(page.getByText("Dữ liệu mô phỏng dùng để thử luồng", { exact: false })).toBeVisible();
  // The article count comes from the server (snapshot match), not from matching titles in the browser.
  const verdict = page.getByRole("region", { name: "Kết luận" });
  await expect(verdict.locator(".vr-use-count")).toHaveText("4/6");
  await expect(verdict.getByText("AI đọc thấy bài ở 5/6 câu trả lời.")).toBeVisible();
  // More negative mentions but a smaller share of them: both are on screen, and so are the unrated ones of either store.
  await expect(page.getByText("Lượt nhắc tiêu cực: 2 ở kho Trước (20%), 5 ở kho Sau (5%).")).toBeVisible();
  await expect(page.getByText("Chưa được đánh giá sắc thái: 3 lượt nhắc ở kho Trước, 1 lượt nhắc ở kho Sau.")).toBeVisible();
  // Runs are told apart by time and size; the article they share is only a heading.
  await page.getByRole("button", { name: "Lần đo 2 lần đã lưu" }).click();
  const runs = page.getByRole("list", { name: "Các lần đo đã lưu" });
  const saved = runs.getByRole("button", { name: "Mới nhất" });
  await expect(saved).toHaveCount(1);
  await expect(saved).toContainText("2 câu hỏi");
  // Pointing at a run shows that run beside its row, without opening it.
  const detail = page.locator(".visibility-run-detail");
  await expect(detail).toHaveCount(0);
  await saved.hover();
  await expect(detail).toContainText("Cách pha, Chọn hạt");
  const older = runs.locator(".visibility-run-row").nth(1);
  await older.hover();
  await expect(detail).toContainText("Chọn hạt rang");
  await expect(detail).toContainText("Xong 8/12 lượt, dừng vì chạm giới hạn");
  await expect(detail).toContainText("Mini-web, 86 trang");
  const [card, row] = [await detail.boundingBox(), await older.boundingBox()];
  expect(card!.x).toBeGreaterThan(row!.x + row!.width);
  expect(Math.abs(card!.y - row!.y)).toBeLessThan(4);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-runs-1440.png" });
  // Hiding takes a run out of the list only; it can be listed again from the same menu.
  await runs.getByRole("button", { name: /^Ẩn lần đo 01\/12\/2026/ }).click();
  await expect(runs.locator(".visibility-run-row")).toHaveCount(1);
  await page.getByRole("button", { name: "Hiện các lần đã ẩn (1)" }).click();
  await runs.getByRole("button", { name: /^Hiện lại lần đo 01\/12\/2026/ }).click();
  await expect(page.getByRole("button", { name: "Hiện các lần đã ẩn" })).toHaveCount(0);
  await expect(runs.locator(".visibility-run-row")).toHaveCount(2);
  await page.keyboard.press("Escape");
  const table = page.getByRole("region", { name: "So sánh trước và sau" });
  await expect(table.locator('.visibility-delta[data-direction="up"]')).toHaveCount(4);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-results-1440.png", fullPage: true });
  await page.getByRole("tab", { name: "Loại câu hỏi" }).press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Báo cáo" })).toBeFocused();
  await page.getByRole("tab", { name: "Câu trả lời" }).click();
  await expect(page.getByRole("tabpanel")).toHaveCount(1);
  await expect(page.getByRole("region", { name: "Sau", exact: true }).getByText("Có nhắc thương hiệu")).toBeVisible();
  await expect(page.getByText("Offline test stub")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Cấu hình phép đo" })).toHaveCount(0);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-answers-1440.png", fullPage: true });

  await expect(page.getByText("Bộ câu hỏi: Cách pha, Chọn hạt")).toBeVisible();

  await page.getByRole("button", { name: "Lần đo mới" }).click();
  const setup = page.getByRole("region", { name: "Cấu hình phép đo" });
  const sets = setup.getByLabel("Bộ câu hỏi dùng để đo");
  await expect(sets.locator("option")).toHaveText(["Cách pha, Chọn hạt: 2 câu", "Quà tặng: 3 câu"]);
  await expect(sets).toHaveValue("run-1");
  await sets.selectOption("run-0");
  await expect(setup.getByText("18 lượt hỏi AI", { exact: false })).toBeVisible();
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-sets-1440.png", fullPage: true });
  await sets.selectOption("run-1");
  await setup.getByText("Chạy thử", { exact: true }).click();
  await expect(setup.getByText("12 lượt hỏi AI", { exact: false })).toBeVisible();
  await setup.getByRole("button", { name: "Bắt đầu đo" }).click();
  await expect(setup).toHaveCount(0);
  const calls = await page.evaluate(() => (window as any).workflowCalls as { path: string; body: any }[]);
  const run = calls.find(call => call.path === "/api/visibility/jobs" && call.body);
  // The frozen mini-web is the default and is sent as one fixed corpus.
  expect(run?.body).toMatchObject({ run_id: "run-1", confirm_provider: true, revision_id: "rev-1", prompt_ids: ["p1", "p2"], corpus: "mini_web", max_calls: 30, max_tokens: 168000, analysis: "agent" });
  expect(run?.body.source_snapshot_ids).toBeUndefined();

  // The newsroom's own sources stay available and are sent one by one.
  await page.getByRole("button", { name: "Lần đo mới" }).click();
  await expect(setup.getByRole("radio", { name: /Mini-web nghiệm thu/ })).toBeChecked();
  await expect(setup.getByText("86 trang đóng băng, 73 trang web thật")).toBeVisible();
  await expect(setup.getByText("Chọn nguồn", { exact: true })).toHaveCount(0);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-mini-web-1440.png", fullPage: true });
  await setup.getByRole("radio", { name: /Nguồn của tòa soạn/ }).check();
  await expect(setup.getByText("Dùng 1/1 nguồn cho cả hai kho")).toBeVisible();
  await setup.getByRole("button", { name: "Bắt đầu đo" }).click();
  await expect(setup).toHaveCount(0);
  const sent = await page.evaluate(() => ((window as any).workflowCalls as { path: string; body: any }[])
    .filter(call => call.path === "/api/visibility/jobs" && call.body).at(-1)?.body);
  expect(sent).toMatchObject({ source_snapshot_ids: ["snap-1"], run_id: "run-1" });
  expect(sent.corpus).toBeUndefined();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("UC07 report is written on request and compared with an earlier run", async ({ page }) => {
  await mountVisibility(page, "results");
  const groups = page.getByRole("region", { name: "Theo nhóm câu hỏi" });
  // The group that moved most leads, with one of its own questions as the example.
  await expect(groups.getByRole("listitem").first()).toContainText("Có tên riêng nêu trong bài");
  await expect(groups.getByRole("listitem").first()).toContainText("Ví dụ: Cách pha cà phê phin ngon tại nhà?");
  await expect(groups.getByRole("listitem").first().locator(".vr-metric-values")).toHaveText("Trước: 0/3Sau: 3/3");
  await expect(groups.getByRole("listitem").first().locator(".vr-delta")).toHaveText("+3");
  // The group's questions open on hover with their own counts, and lead to the answers.
  await groups.getByRole("button", { name: "Câu hỏi chung" }).hover();
  const card = groups.getByRole("list", { name: "Câu hỏi nhóm Câu hỏi chung" });
  await expect(card.getByRole("button")).toHaveText(["Nên chọn hạt cà phê nào cho người mới?Trước: 0/3Sau: 3/3"]);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-group-1440.png" });
  await card.getByRole("button").click();
  await expect(page.getByRole("region", { name: "Đối chiếu câu trả lời" }).getByLabel("Câu hỏi")).toHaveValue("p2");
  await page.getByRole("tab", { name: "Báo cáo" }).click();
  const report = page.getByRole("region", { name: "Báo cáo" });
  // The report judges the article only, so creating one asks for nothing but a confirmation.
  await expect(report.getByRole("combobox")).toHaveCount(0);
  await report.getByRole("button", { name: "Tạo báo cáo" }).click();
  await expect(report.getByRole("status")).toContainText("Agent đang viết báo cáo.");
  await expect(report.getByRole("button", { name: "Đang viết…" })).toBeDisabled();
  await expect(report.getByText("lượt nhắc thương hiệu tăng từ 0,33 lên 1,67", { exact: false })).toBeVisible({ timeout: 12000 });
  await expect(report.getByRole("alert")).toHaveCount(0);
  // What the agent adds is open; the comparison table, limits and formulas stay folded until asked for.
  await expect(report.getByText("Thêm mục chọn hạt cho người mới")).toBeVisible();
  await expect(report.getByRole("region", { name: "Thêm hoặc viết rõ nội dung" })).toContainText("2/3 câu trả lời có nhắc");
  await expect(report.getByRole("region", { name: "Nêu tên thương hiệu" })).toHaveCount(0);
  await report.getByText("Vì sao có gợi ý này").click();
  await expect(report.getByText("AI đọc thấy bài nhưng không dùng.", { exact: false })).toBeVisible();
  await expect(report.getByText("Hạt rang mới giữ hương tốt hơn.", { exact: false })).toBeVisible();
  await expect(report.getByText("Kho Sau vẫn không nhắc.")).toBeVisible();
  await expect(report.getByRole("table")).toHaveCount(0);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-report-folded-1440.png", fullPage: true });
  await report.getByText("So với lần đo trước", { exact: true }).click();
  await expect(report.getByRole("table", { name: "Kho Sau của hai lần đo" })).toBeVisible();
  await report.getByText("Giới hạn và việc tiếp theo").click();
  await expect(report.getByText("Đây là kết quả mô phỏng.")).toBeVisible();
  await report.getByText("Phạm vi và cách tính").click();
  await expect(report.getByText("số lần tên thương hiệu xuất hiện", { exact: false })).toBeVisible();
  const file = page.waitForEvent("download");
  await report.getByText("Bộ kiểm đã bỏ 1 câu mà agent chưa sửa đúng sau 1 lần sửa").click();
  await expect(report.getByText("Lượt nhắc tăng 5 lần.")).toBeVisible();
  await report.getByText("Agent đã làm gì").click();
  const journal = report.getByRole("list", { name: "Các bước agent đã chọn" });
  await expect(journal.locator(":scope > li")).toHaveCount(2);
  await expect(journal.locator(":scope > li").first()).toContainText("Lý do Agent nêu: Cần tổng quan để biết còn dữ liệu nào.");
  await expect(journal.locator(".vr-log-steps > div", { hasText: "wp_publish" })).toContainText("Bị từ chối, không có quyền");
  await expect(journal.locator(".vr-log-steps > div", { hasText: "Tìm trong bài viết" })).toContainText("Bài chưa có ý này (thử 2 lần)");
  await expect(report.locator(".vr-log-facts")).toHaveText("Bước đã làm3Lời gọi model4Token23.300Thời gian14 giâyChi phí0,0046 USD");
  await expect(journal.locator(".vr-log-pack")).toContainText("Từ 9.944 còn 2.578 token (ước tính), giảm 74%. Kiểm tra sau nén: đạt.");
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-report-journal-1440.png", fullPage: true });
  await report.getByRole("button", { name: "Tải PDF" }).click();
  expect((await file).suggestedFilename()).toMatch(/^bao-cao-do-hien-dien-12122026-\d{4}\.pdf$/);
  // An example opens the answer it talks about, question and turn included.
  await report.getByRole("button", { name: "Xem câu trả lời" }).last().click();
  const inspect = page.getByRole("region", { name: "Đối chiếu câu trả lời" });
  await expect(inspect.getByLabel("Câu hỏi")).toHaveValue("p2");
  await expect(inspect.getByRole("button", { name: "Lượt 2" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("tab", { name: "Báo cáo" }).click();
  // Writing again asks first, so a stray click never spends tokens.
  const before = await page.evaluate(() => (window as any).workflowCalls.filter((call: any) => call.path.endsWith("/reports") && call.body).length);
  await expect(report.getByText("Viết lúc 12/12/2026", { exact: false })).toBeVisible();
  await report.getByRole("button", { name: "Viết lại báo cáo" }).click();
  await expect(report.getByRole("button", { name: "Viết lại", exact: true })).toBeVisible();
  expect(await page.evaluate(() => (window as any).workflowCalls.filter((call: any) => call.path.endsWith("/reports") && call.body).length)).toBe(before);
  await report.getByRole("button", { name: "Viết lại báo cáo" }).click();
  const sent = await page.evaluate(() => ((window as any).workflowCalls as { path: string; body: any }[]).find(call => call.path.endsWith("/reports") && call.body)?.body);
  expect(sent).toMatchObject({ confirm_provider: true });
  expect(sent).not.toHaveProperty("compare_with");
  await page.getByRole("tab", { name: "Câu trả lời" }).click();
  await inspect.getByLabel("Câu hỏi").selectOption("p1");
  await inspect.getByRole("button", { name: "Lượt 1" }).click();
  await expect(page.getByText("Agent phân tích và bộ đếm chưa khớp, cần xem lại")).toBeVisible();
  await page.getByRole("tab", { name: "Chi tiết kỹ thuật" }).click();
  await expect(page.getByText("Chưa nhập đơn giá model")).toBeVisible();
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-report-1440.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("tab", { name: "Báo cáo" }).click();
  // Report tables fit the card instead of hiding the After column behind a scroll.
  expect(await page.locator(".vr-report-table").evaluateAll(boxes => Math.max(...boxes.map(box => box.scrollWidth - box.clientWidth)))).toBeLessThanOrEqual(0);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-report-390.png", fullPage: true });
});

test("UC07 asks only the failed tasks again", async ({ page }) => {
  await mountVisibility(page, "errors");
  await expect(page.getByText("1 lượt chưa có câu trả lời, 2 câu trả lời chưa phân tích được.", { exact: false })).toBeVisible();
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-retry-1440.png", fullPage: true });
  // The report written from eleven turns says nothing until the run goes on, then names itself as the old one.
  await page.getByRole("tab", { name: "Báo cáo" }).click();
  const report = page.getByRole("region", { name: "Báo cáo", exact: true });
  await expect(report.getByText("Viết lúc 12/12/2026", { exact: false })).toBeVisible();
  await expect(report.getByText("viết trước khi lần đo chạy tiếp", { exact: false })).toHaveCount(0);
  await page.getByRole("button", { name: "Chạy lại lượt lỗi" }).click();
  await expect(page.getByRole("button", { name: "Chạy lại lượt lỗi" })).toHaveCount(0);
  expect(await page.evaluate(() => (window as any).workflowCalls.filter((call: any) => call.path.endsWith("/resume")).length)).toBe(1);
  await expect(report.getByText("lúc mới xong 11/12 lượt", { exact: false })).toBeVisible();
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-report-outdated-1440.png", fullPage: true });
});

test("UC07 shows provisional figures from finished pairs while a run is still going", async ({ page }) => {
  await mountVisibility(page, "running");
  const table = page.getByRole("region", { name: "So sánh trước và sau" });
  await expect(page.getByText("Tạm tính trên 2/6 cặp", { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Kết luận" })).toContainText("giảm từ 2 xuống 1.");
  const row = (name: string) => table.getByRole("listitem").filter({ hasText: name });
  await expect(row("Lượt nhắc thương hiệu").locator(".vr-delta")).toHaveText("-1");
  // Whole counts behind the averages use the same two pairs: 2 + 2 before, 1 + 1 after.
  await expect(row("Lượt nhắc thương hiệu").locator("small")).toContainText("Tổng 4");
  await expect(row("Lượt nhắc thương hiệu").locator("small")).toContainText("2 lần");
  await expect(row("Tỷ trọng lượt nhắc").locator(".vr-delta")).toHaveText("+25 điểm %");
  await expect(row("Sắc thái")).toContainText("Chưa có");
  await expect(row("Sắc thái").locator(".vr-delta")).toHaveText("Chưa so được");
  await expect(row("Độ nổi bật").locator(".vr-delta")).toHaveText("Không đổi");
  await page.getByRole("tab", { name: "Chi tiết kỹ thuật" }).click();
  await expect(page.getByText("Nguồn AI được đọc (2)")).toBeVisible();
  await expect(page.getByText("Model trả lời")).toHaveCount(0);
  await expect(page.getByText("Offline test stub")).toHaveCount(0);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-running-1440.png", fullPage: true });
});

test("B03 failure shows the rejected question and the review reason", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.evaluate(() => Object.assign(window, { promptFailure: true }));
  await page.addScriptTag({ content: bundle });
  const panel = page.getByRole("region", { name: "Sinh và kiểm tra bộ câu hỏi" });
  await panel.getByRole("textbox").first().fill("Chọn hạt cà phê để pha cold brew");
  await panel.getByRole("button", { name: "Sinh bộ câu hỏi" }).click();
  const issues = panel.locator(".prompt-issues > ul > li");
  await expect(issues.nth(0)).toContainText("Câu thứ 2");
  await expect(issues.nth(0)).toContainText("Đặt mua hạt cà phê pha cold brew ở đâu?");
  await expect(issues.nth(0)).toContainText("Câu hỏi nơi bán nhưng chưa nêu cửa hàng nào.");
  // An empty reason says so instead of leaving the row unexplained.
  await expect(issues.nth(1)).toContainText("Làm sao hủy đơn hạt cà phê đã đặt?");
  await expect(issues.nth(1)).toContainText("Model không ghi lý do.");
});

for (const open of [false, true]) test(`statistics count only the close pairs ${open ? "a person still has to settle" : "left open, none once the set passed"}`, async ({ page }) => {
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.evaluate(promptPairsOpen => Object.assign(window, { promptPassed: true, promptPairsOpen }), open);
  await page.addScriptTag({ content: bundle });
  await page.getByRole("button", { name: /^Thống kê/ }).click();
  const coverage = page.locator(".prompt-summary-facts");
  await expect(coverage).toContainText("chủ đề có câu hỏi");
  if (open) await expect(coverage).toContainText("1 cặp câu gần giống còn chờ bạn xác nhận");
  else await expect(coverage).not.toContainText("chờ bạn xác nhận");
});

test("saved set after B04 shows how many questions each intent has", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.setContent('<html><body><div id="root"></div></body></html>');
  await page.evaluate(() => Object.assign(window, { promptPassed: true }));
  await page.addScriptTag({ content: bundle });
  await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") });
  await page.addStyleTag({ content: fontCss });
  await page.evaluate(() => document.fonts.ready);
  const stats = page.getByRole("region", { name: "Thống kê bộ câu hỏi" });
  const toggle = page.getByRole("button", { name: /^Thống kê/ });
  await expect(stats).toHaveCount(0);
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/questions-stats-closed-1440.png" });
  await toggle.click();
  const intents = stats.locator(".prompt-summary-section > .prompt-summary-rows button");
  await expect(intents).toHaveCount(4);
  await expect(intents.locator(".prompt-summary-name")).toHaveText(["Tìm hiểu", "Điều hướng", "Cân nhắc mua", "Giao dịch"]);
  const numbers = (await intents.locator(".prompt-summary-count").allTextContents()).map(Number);
  expect(numbers.reduce((a, b) => a + b, 0)).toBe(30);
  await expect(stats.locator(".prompt-summary-mention .prompt-summary-count")).toHaveText(/^\d+$/);
  await page.waitForTimeout(250);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/questions-final-counts-1440.png" });
  // Beside the table when there is room, so a filter chosen here shows its rows at once.
  const table = page.getByRole("region", { name: "Bảng câu hỏi" });
  const beside = async () => (await stats.boundingBox())!.x >= (await table.boundingBox())!.x + (await table.boundingBox())!.width - 1;
  expect(await beside()).toBe(true);
  await intents.nth(1).click();
  await expect(table.locator("tbody tr")).toHaveCount(numbers[1]);
  await intents.nth(1).click();
  await page.setViewportSize({ width: 1100, height: 800 });
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/questions-stats-1100.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/questions-stats-390.png" });
  expect(await beside()).toBe(false);
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await stats.getByRole("button", { name: "Đóng thống kê" }).focus();
  await page.keyboard.press("Escape");
  await expect(stats).toHaveCount(0);
  await expect(toggle).toBeFocused();
});


test('a UC01 round run in two halves is shown as one round', async () => {
  const half=(suffix:string,ids:string[],more={})=>({id:`trial-x-r1${suffix}`,source:'trial' as const,name:`x-r1${suffix}`,started_at:`2026-12-12T0${suffix==='a'?1:2}:00:00+00:00`,updated_at:'2026-12-12T03:00:00+00:00',
    readable:true,current_checks:true,passed:ids.length,total:ids.length,tokens:10,calls:2,latency_ms_total:100,cases:ids.map(case_id=>({case_id,passed:true,checks:{},failed_checks:[]})),...more}) as any;
  const [round,...rest]=joinHalves([half('b',['full','narrow-industry']),half('a',['missing-products','unverified-claim','injection'])]);
  expect(rest).toHaveLength(0);
  expect(round).toMatchObject({name:'x-r1',passed:5,total:5,tokens:20,latency_ms_mean:50,started_at:'2026-12-12T01:00:00+00:00'});
  expect(round.cases!.find(row=>row.case_id==='injection')!.run_id).toBe('trial-x-r1a');
  // Overlapping cases mean two different rounds, so nothing is joined.
  expect(joinHalves([half('a',['full']),half('b',['full'])])).toHaveLength(2);
});

test("saved question controls and full questions fit the mobile page", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 393, height: 852 });
  await page.setContent('<div id="root"></div>');
  await page.evaluate(() => Object.assign(window, { workflow: true, restored: true, reuseQuestions: true, olderQuestionSet: true, jobRunning: false }));
  await page.addScriptTag({ content: bundle });
  await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") + fontCss });
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  const sheet = page.locator(".brand-questions-sheet");
  const currentSet = sheet.locator(".brand-sets-current");
  const table = sheet.getByRole("region", { name: "Bảng câu hỏi", exact: true });
  const actions = sheet.locator(".brand-sets-actions button");
  await expect(currentSet.locator("strong")).toHaveText("Pha trà tại nhà");
  await expect(sheet.getByRole("combobox", { name: "Bộ câu hỏi", exact: true })).toHaveCount(0);
  await expect(sheet.getByText("Bộ câu hỏi cũ", { exact: true })).toHaveCount(0);
  await expect(sheet.getByRole("button", { name: "Đo độ hiện diện", exact: true })).toHaveCount(0);
  await expect(sheet.getByRole("button", { name: /^Xóa bộ / })).toHaveCount(0);
  await expect(sheet.getByRole("button", { name: /^Đổi tên bộ / })).toBeVisible();
  await expect(page.getByRole("button", { name: "Đo độ hiện diện", exact: true })).toBeVisible();
  await sheet.getByRole("button", { name: "Tạo lại bộ câu hỏi", exact: true }).click();
  await page.getByRole("button", { name: "Hủy tạo bộ mới", exact: true }).click();
  await expect(currentSet.locator("strong")).toHaveText("Pha trà tại nhà");
  await expect(table.locator(".prompt-row-question").first()).toBeVisible();
  await expect(sheet.getByRole("list", { name: "Tiến trình tạo bộ câu hỏi" })).toHaveCount(0);
  await expect(sheet.getByText(/hồ sơ v1/i)).toHaveCount(0);
  for (const width of [320, 393, 501]) {
    await page.setViewportSize({ width, height: 852 });
    const boundary = (await sheet.boundingBox())!;
    for (const control of [currentSet, ...await actions.all()]) {
      const bounds = (await control.boundingBox())!;
      expect(bounds.x).toBeGreaterThanOrEqual(boundary.x);
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(boundary.x + boundary.width + 1);
    }
    const row = table.locator("tbody tr").first();
    const number = (await row.locator(".prompt-row-id").boundingBox())!;
    const question = (await row.locator(".prompt-row-question").boundingBox())!;
    await expect(row.getByText("Từ khóa", { exact: true })).toBeVisible();
    await expect(row.getByText("Chủ đề", { exact: true })).toBeVisible();
    const person = (await row.locator(".prompt-row-persona-cell").boundingBox())!;
    const intentBadge = (await row.locator(".prompt-row-intent-cell").boundingBox())!;
    expect(Math.abs(person.x - question.x)).toBeLessThan(2);
    expect(Math.abs(person.y - intentBadge.y)).toBeLessThan(2);
    expect(Math.abs(number.y - question.y)).toBeLessThan(2);
    expect(number.x + number.width).toBeLessThan(question.x);
    expect(await table.evaluate(el => el.scrollWidth)).toBeLessThanOrEqual(await table.evaluate(el => el.clientWidth + 1));
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize({ width: 393, height: 852 });
  const stats = sheet.getByRole("button", { name: /^Thống kê/ });
  await stats.click();
  await expect(sheet.getByRole("region", { name: "Thống kê bộ câu hỏi" })).toBeVisible();
  await sheet.getByRole("button", { name: "Đóng thống kê" }).click();
  const intent = sheet.getByRole("combobox", { name: "Ý định", exact: true });
  const allRows = await table.locator("tbody tr").count();
  await intent.selectOption({ index: 1 });
  await expect.poll(() => table.locator("tbody tr").count()).toBeLessThan(allRows);
  await intent.selectOption({ index: 0 });
  await page.evaluate(() => scrollTo(0, 0));
  await page.screenshot({ path: testInfo.outputPath("saved-question-set-mobile.png") });
});

test("an older question set opens from the set name and the newest one comes back", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.setContent('<div id="root"></div>');
  await page.evaluate(() => Object.assign(window, { workflow: true, restored: true, reuseQuestions: true, olderQuestionSet: true, jobRunning: false }));
  await page.addScriptTag({ content: bundle });
  await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") + fontCss });
  await page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  const sheet = page.locator(".brand-questions-sheet");
  const current = sheet.locator(".brand-sets-current");
  const trigger = current.locator(".brand-sets-trigger");
  const menu = page.getByRole("list", { name: "Các bộ câu hỏi đã lưu" });
  const newest = (await trigger.locator("strong").textContent())!;
  await expect(menu).toHaveCount(0);
  await trigger.click();
  const rows = menu.getByRole("button");
  const names = await menu.locator("b").allTextContents();
  expect(names.length).toBeGreaterThan(1);
  await expect(rows.first()).toHaveAttribute("aria-current", "true");
  await expect(menu.getByText("Mới nhất")).toHaveCount(1);
  await page.waitForTimeout(250);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/question-sets-menu-1440.png" });
  await page.keyboard.press("Escape");
  await expect(menu).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await trigger.click();
  await rows.last().click();
  await expect(menu).toHaveCount(0);
  await expect(trigger.locator("strong")).toHaveText(names.at(-1)!);
  await expect(current.locator(":scope > span").getByText("Bộ câu hỏi cũ", { exact: true })).toBeVisible();
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/question-sets-older-1440.png" });
  await trigger.click();
  await rows.first().click();
  await expect(trigger.locator("strong")).toHaveText(newest);
  await expect(current.locator(":scope > span").getByText("Bộ câu hỏi cũ", { exact: true })).toHaveCount(0);
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await trigger.click();
    const box = (await menu.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.waitForTimeout(250);
    if (width === 390) await page.screenshot({ path: ".local/test-artifacts/brand-panels/question-sets-menu-390.png" });
    await page.mouse.click(width - 4, 840);
    await expect(menu).toHaveCount(0);
  }
});

test("a set waiting for review opens itself, not the newest saved set", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.setContent('<div id="root"></div>');
  await page.evaluate(() => Object.assign(window, { workflow: true, jobRunning: true, newerQuestionSet: true }));
  await page.addScriptTag({ content: bundle });
  await page.addStyleTag({ content: readFileSync(".local/test-artifacts/brand-panels/bundle/folio-geo-studio.css", "utf8") + fontCss });
  const questions = page.getByRole("button", { name: "Câu hỏi khách hàng", exact: true });
  const name = page.locator(".brand-sets-trigger strong");
  await questions.click();
  await expect(page.getByText(/Đang sinh câu hỏi cho \d chủ đề/)).toBeVisible();
  // The run ends with pairs to review while another set, saved after it, is the newest one.
  await page.evaluate(() => Object.assign(window, { jobRunning: false }));
  await expect(page.getByText("Cần bạn rà soát các cặp câu", { exact: true })).toBeVisible();
  const waiting = (await name.textContent())!;
  expect(waiting).not.toBe("Bộ mới hơn");
  // A set opened by choice stays open after a visit to the measurement page.
  await page.locator(".brand-sets-trigger").click();
  await page.getByRole("list", { name: "Các bộ câu hỏi đã lưu" }).getByRole("button").first().click();
  await expect(name).toHaveText("Bộ mới hơn");
  await page.getByRole("button", { name: "Đo độ hiện diện", exact: true }).click();
  await questions.click();
  await expect(name).toHaveText("Bộ mới hơn");
  // Data read again for another reason keeps the set on screen.
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("folio:prompts-updated", { detail: {} })));
  await page.waitForTimeout(300);
  await expect(name).toHaveText("Bộ mới hơn");
  // Coming back from another page, the set still marked "Cần rà soát" opens.
  await page.getByRole("button", { name: "Rời trang rồi quay lại" }).click();
  await questions.click();
  await expect(name).toHaveText(waiting);
  // Its set was deleted meanwhile: the newest one opens instead of an empty page.
  await page.evaluate(() => Object.assign(window, { jobSetDeleted: true }));
  await page.getByRole("button", { name: "Rời trang rồi quay lại" }).click();
  await questions.click();
  await expect(page.locator(".brand-sets-current")).toContainText("Bộ mới hơn");
});
