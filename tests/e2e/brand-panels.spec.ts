import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";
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
    if(uc==='UC-01') await expect(page.locator('.uc01-summary')).toContainText('3/5 tình huống đạt');
    else await expect(page.locator('.uc01-summary')).toContainText('5/6 đạt');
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

test("saved profile remains visible during edit, pending request, failure and retry", async ({
  page,
}) => {
  await mount(page);
  const heading = page.getByRole("heading", {
    name: "Hồ sơ thương hiệu hiện tại",
  });
  await expect(heading).toBeVisible();
  await page.getByText("Xem hoặc sửa brief", { exact: true }).click();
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
  await expect(page.getByText("Đã lưu · Hồ sơ v1", { exact: true })).toBeVisible();
  await page.evaluate(() => {
    (window as any).briefMode = "success";
  });
  await page
    .getByRole("button", { name: "Phân tích brief", exact: true })
    .click();
  await expect(page.getByText("Đã lưu · Hồ sơ v2", { exact: true })).toBeVisible();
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

test("one action generates, saves and starts dedup exactly once", async ({
  page,
}) => {
  await mount(page, false, true);
  await page.setViewportSize({ width: 1440, height: 1000 });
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
  ).toBeVisible();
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
  await expect(dialog).toContainText('300.000');
  await dialog.getByRole('button',{name:'Hủy'}).click();
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
  await start.click();
  await page.getByRole('dialog').getByRole('button',{name:'Chạy',exact:true}).click();
  const calls=await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body));
  expect(calls).toHaveLength(1);
  expect(calls[0]).toMatchObject({path:'/api/admin/evaluations/brand-model/intent',body:{confirm_provider:true,include_scenarios:true,token_budget:300000}});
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
  await page.getByRole('heading',{name:'UC-07 · 50 câu trả lời'}).waitFor();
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
  const criteria=page.getByRole('region',{name:'Tiêu chí của đề bài'});
  await expect(criteria.getByRole('row',{name:/Không trùng ý/})).toContainText('Chưa đạt');
  await expect(criteria.getByRole('row',{name:/Không trùng ý/})).toContainText('1/2 lượt');
  await expect(criteria.getByRole('row',{name:/Đầu ra đúng schema/})).toContainText('2/2 lượt');
  const runs=page.getByRole('region',{name:'Các lượt chạy'});
  await expect(runs).toContainText('8/10 tình huống đạt (80%)');
  await expect(runs.getByRole('row',{name:/Lượt 2 · 07\/12\/2026/})).toContainText('210.000');
  await expect(runs.getByRole('row',{name:/Lượt 2/}).getByRole('cell').last()).toHaveText('Chưa có');
  // Default case is the first failing one of the newest run.
  const detail=page.getByRole('region',{name:'Chi tiết tình huống'});
  await expect(detail.getByRole('tab',{name:'Brief đầy đủ'})).toHaveAttribute('aria-selected','true');
  await expect(detail).toContainText('Chưa đủ 30 câu');
  await expect(detail).not.toContainText('too_few_prompts');
  await expect(detail).toContainText('0,931');
  const dropped=detail.locator('.uc01-reasons[data-tone="notice"]');
  await expect(detail.getByRole('heading',{name:'Câu tự bỏ do cùng câu trả lời'})).toBeVisible();
  await expect(dropped).toContainText('Bỏ p-31, giữ p-20, cosine 0,84. Bộ rà cặp: Cùng so giá hai cỡ sổ.');
  await expect(dropped).toContainText('p-31: Sổ A5 hay A6 rẻ hơn khi ghi hạn nộp?');
  await detail.getByRole('button',{name:/Giao dịch 6/}).click();
  await expect(detail.locator('.uc01-prompt-table tbody tr')).toHaveCount(6);
  await runs.getByRole('row',{name:/Lượt 1 · 07\/12\/2026/}).getByRole('button',{name:'Thiếu sản phẩm: Đạt'}).click();
  await expect(detail.getByRole('tab',{name:'Thiếu sản phẩm'})).toHaveAttribute('aria-selected','true');
  await expect(detail).toContainText('sản phẩm, tên khác');
  await expect(detail).toContainText('Thương hiệu bán những sản phẩm nào?');
  expect(await page.evaluate(()=>(window as any).uc01Nav.at(-1))).toBe('admin/evaluations/UC-01/nghiem-thu/trial-scenario-uc01-20261207/missing-products');
  await expect(page.getByRole('region',{name:'40 câu ý định'})).toContainText('Chưa kiểm chéo độc lập');
  await page.mouse.move(0,0);
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc01-acceptance.png',fullPage:true});
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
});


test('UC07 acceptance page reads scenarios and before/after measurements without model calls', async ({page}) => {
  await page.setViewportSize({width:1366,height:1000});
  await page.setContent('<div id="root"></div>');
  await page.evaluate(()=>Object.assign(window,{evaluation:'UC-07',evaluationLegacy:true,uc07Report:'',uc01Nav:[]}));
  await page.addScriptTag({content:bundle});
  await page.addStyleTag({content:readFileSync('.local/test-artifacts/brand-panels/bundle/folio-geo-studio.css','utf8')+fontCss});
  await page.evaluate(() => document.fonts.ready);
  const criteria=page.getByRole('region',{name:'Tiêu chí của đề bài'});
  await expect(criteria.getByRole('row',{name:/Answer engine trên mini-web/})).toContainText('Chờ gói mini-web');
  await expect(criteria.getByRole('row',{name:/Lỗi 429 và timeout/})).toContainText('Đạt');
  await expect(criteria.getByRole('row',{name:/Nhận diện lượt nhắc/})).toContainText('Tình huống: 0/1 lượt');
  await expect(criteria.getByRole('row',{name:/Đủ 5 chỉ số/})).toContainText('1 lần đo đủ 3 lần chạy');
  // Default case is the failing one.
  const detail=page.getByRole('region',{name:'Chi tiết tình huống'});
  await expect(detail.getByRole('tab',{name:'Bí danh, không dấu, lỗi gõ'})).toHaveAttribute('aria-selected','true');
  await expect(detail.locator('mark[data-entity=brand]')).toHaveText('Cửa Hàng Mẫu');
  await detail.getByRole('tab',{name:'Lỗi 429 và timeout'}).click();
  await expect(detail).toContainText('1 giây, 2 giây');
  await expect(detail).toContainText('429 quá giới hạn, hết thời gian chờ');
  const measure=page.getByRole('region',{name:'Lần đo Trước và Sau'});
  await expect(measure.getByRole('row',{name:/Lượt nhắc/})).toContainText('1,5 ± 0,5');
  await expect(measure.getByRole('row',{name:/Tỷ trọng lượt nhắc/})).toContainText('80% ± 10%');
  await expect(measure.getByRole('row',{name:/Trích dẫn website/}).getByRole('cell').nth(2)).toHaveText('Chưa có');
  await expect(page.getByRole('region',{name:'50 câu trả lời gán nhãn'})).toContainText('Chưa kiểm chéo độc lập');
  await page.mouse.move(0,0);
  await page.screenshot({path:'.local/test-artifacts/brand-panels/uc07-acceptance.png',fullPage:true});
  expect(await page.evaluate(()=>(window as any).workflowCalls.filter((r:any)=>r.body).length)).toBe(0);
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

async function mountVisibility(page: Page, mode: "setup" | "results") {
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
  const table = page.getByRole("region", { name: "So sánh trước và sau" });
  await expect(table.locator('.visibility-delta[data-direction="up"]')).toHaveCount(4);
  await expect(page.getByRole("region", { name: "Sau", exact: true }).getByText("Có nhắc thương hiệu")).toBeVisible();
  await expect(page.getByText("Offline test stub")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Cấu hình phép đo" })).toHaveCount(0);
  await page.screenshot({ path: ".local/test-artifacts/brand-panels/visibility-results-1440.png", fullPage: true });

  await expect(page.getByText("Bộ câu hỏi: Cách pha, Chọn hạt")).toBeVisible();

  await page.getByRole("button", { name: "Lần đo mới" }).click();
  const setup = page.getByRole("region", { name: "Cấu hình phép đo" });
  const sets = setup.getByLabel("Bộ câu hỏi dùng để đo");
  await expect(sets.locator("option")).toHaveText(["Cách pha, Chọn hạt · 2 câu", "Quà tặng · 3 câu"]);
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
  expect(run?.body).toMatchObject({ run_id: "run-1", confirm_provider: true, revision_id: "rev-1", prompt_ids: ["p1", "p2"], source_snapshot_ids: ["snap-1"], max_calls: 16, max_tokens: 168000 });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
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
