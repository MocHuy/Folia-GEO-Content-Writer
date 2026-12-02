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

  await page.goto(`/#newsrooms/${room.id}`, { waitUntil: "domcontentloaded" });
  await page.getByRole("link", { name: "Thương hiệu", exact: true }).click();
  await expect(page).toHaveURL(/\/brand-workflow$/);
  await page.getByRole("button", { name: "Nhập brief mới", exact: true }).click();
  await page.getByRole("button", { name: "Dán brief có sẵn" }).click();
  await page.getByRole("textbox", { name: "Brief thương hiệu" }).fill("Mộc Trà hướng dẫn người mới pha trà tại nhà.");
  await page.getByRole("button", { name: "Phân tích brief" }).click();
  const useProfile = page.getByRole("button", { name: "Dùng hồ sơ này" });
  await page.route("**/api/brand-profiles/*/versions/*/preview", route =>
    route.fulfill({ json: { canActivate: false } }));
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
  await page.getByRole("button", { name: /^Tạo câu hỏi(?: Đã thực hiện)?$/ }).click();
  await expect(page.getByLabel("Phiên bản hồ sơ thương hiệu")).toHaveCount(0);
  await expect(page.getByText(`Mộc Trà · v${reference.version}`, { exact: true })).toBeVisible();
  const dedupStep = page.getByRole("button", { name: /^Lọc trùng(?: Đã thực hiện)?$/ });
  await expect(dedupStep).toBeDisabled();
  await page.getByLabel("Chủ đề được chọn").fill("Pha trà tại nhà");
  await page.route("**/api/b04/config", route => route.fulfill({ json: { configured: true, chat_configured: true, workflow_revision: "uc01-intents-v2" } }));
  await page.route("**/api/b04/runs", route => route.fulfill({ json: route.request().method() === "POST" ? { status: "needs_review" } : [] }));
  const saved = page.waitForResponse(r => r.url().endsWith("/api/b04/inputs") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Tạo bộ câu hỏi" }).click();
  const response = await saved;
  expect(response.ok()).toBeTruthy();
  const input = await response.json();
  expect(response.request().postDataJSON()).toMatchObject({ brand: updatedProfile, prompt_set: updatedPromptSet });
  await expect(page.getByText("Tập câu hỏi đang lọc", { exact: true })).toBeVisible();
  await expect(dedupStep).toBeEnabled();
  await expect(page.getByRole("button", { name: "Chuyển sang lọc trùng" })).toHaveCount(0);
  await page.getByRole("button", { name: /^Tạo câu hỏi(?: Đã thực hiện)?$/ }).click();

  await page.route("**/api/brand-profiles", route => {
    expect(route.request().headers()["x-folio-newsroom"]).toBe(room.id);
    return route.fulfill({ json: { items: [brand, reference] } });
  });
  await page.route(versionUrl, route => {
    expect(route.request().headers()["x-folio-newsroom"]).toBe(room.id);
    return route.fulfill({ json: { profile: updatedProfile, origin: "provider", profileHash: "test-profile-hash" } });
  });
  await page.route("**/api/b04/config", route => route.fulfill({ json: {
    configured: true, chat_configured: true, embedding_model: "fixture-embedding", chat_model: "fixture-chat",
    max_refills: 3, workflow_revision: "uc01-intents-v2", retained_pair_report_version: 9,
  } }));
  const filtered = { ...updatedPromptSet, version: 2 };
  await page.route("**/api/b04/runs", route => route.fulfill({ json: [{
    id: "b04-passed", input_key: input.key, output_key: "filtered-set", input, status: "passed", origin: "fixture",
    result: {
      status: "passed", prompt_set: filtered, candidate_prompts: filtered.prompts,
      report: { threshold: 0.9, kept_ids: filtered.prompts.map((item: { id: string }) => item.id), issues: [],
        rules: null, embedding_model: null, embedding_origin: "fixture", embedding_calls: 1,
        generator_calls: 0, final_pairs: {
          checked_pairs: 435, max_similarity: 0.8, all_pairs_below_threshold: true,
          semantic_decisions: [{
            left_id: filtered.prompts[0].id, right_id: filtered.prompts[1].id, similarity: 0.8,
            verdict: "different_answers", reason: "Một câu hỏi cách pha, một câu hỏi cách bảo quản.",
          }],
        }, rounds: [], reviews: [{ round: 1, accepted_ids: ["refill-good"], rejected_ids: ["refill-bad"], uncertain_ids: [] }] },
    },
  }] }));
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByLabel("Chủ đề được chọn")).toHaveValue(updatedPromptSet.topics.join("\n"));
  await expect(page.getByRole("cell", { name: updatedPromptSet.prompts[0].text, exact: true })).toBeVisible();
  await expect(dedupStep).toBeEnabled();

  await dedupStep.click();
  await expect(page.getByText("Tập câu hỏi đang lọc", { exact: true })).toBeVisible();
  await expect(page.locator("#b04-set-select")).toHaveCount(0);
  await expect(page.getByText("Đạt kiểm tra lọc trùng · v2", { exact: true })).toBeVisible();
  await expect(page.getByText("Cần câu trả lời riêng · Một câu hỏi cách pha, một câu hỏi cách bảo quản.", { exact: true })).toHaveCount(0);
  await page.getByText("Chi tiết kiểm tra B04", { exact: true }).click();
  await expect(page.getByText("Bổ sung lượt 1 · 1 câu đạt · 1 câu bị loại · 0 câu chưa rõ.", { exact: true })).toBeVisible();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText("Đạt kiểm tra lọc trùng · v2", { exact: true })).toBeVisible();
  await expect(dedupStep).toHaveAttribute("aria-current", "step");

  await expect(page.getByLabel("Vòng bổ sung khi loại trùng")).toHaveCount(0);
  await page.route("**/api/b04/runs", route => route.request().method() === "POST"
    ? route.fulfill({ json: { status: "passed" } }) : route.fallback());
  const runRequest = page.waitForRequest(request => request.url().endsWith("/api/b04/runs") && request.method() === "POST");
  await page.getByRole("checkbox", { name: /Tôi đồng ý gửi câu hỏi/ }).check();
  await page.getByRole("button", { name: "Bắt đầu lọc trùng" }).click();
  expect((await runRequest).postDataJSON()).toMatchObject({ input_key: input.key, max_refills: 3, confirm_provider: true, refill_policy: "automatic", workflow_revision: "uc01-intents-v2" });


  // A 29-row result with no review pairs must still allow a manual addition.
  const retained = filtered.prompts.slice(0, 29);
  const manualDraft = { ...input, key: "manual-draft", review_of: "missing-one" };
  let manualSaved = false;
  const baseReport = { threshold: 0.9, kept_ids: retained.map((row: { id: string }) => row.id),
    issues: [{ code: "too_few_prompts", path: "/prompts" }, { code: "refill_limit_exhausted", path: "/generation" }], rules: null,
    embedding_model: null, embedding_origin: "fixture", embedding_calls: 1, generator_calls: 0,
    final_pairs: null, rounds: [] };
  const missingRun = { id: "missing-one", input_key: input.key, input, status: "not_passed", origin: "fixture",
    result: { status: "not_passed", prompt_set: null, candidate_prompts: retained, report: baseReport } };
  await page.route("**/api/b04/inputs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({ review_of: "missing-one", choices: {},
        addition: { text: "Làm sao đo lượng trà khi chỉ có thìa cà phê?", topic: filtered.topics[0] } });
      return route.fulfill({ json: manualDraft });
    }
    return route.fulfill({ json: [input, manualDraft] });
  });
  await page.route("**/api/b04/runs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({ input_key: manualDraft.key, max_refills: 0, confirm_provider: true });
      manualSaved = true;
    }
    const checked = { ...missingRun, id: "manual-passed", input_key: manualDraft.key, input: manualDraft,
      status: "passed", output_key: "manual-output", result: { status: "passed", prompt_set: filtered,
        candidate_prompts: filtered.prompts, report: { ...baseReport, issues: [], kept_ids: filtered.prompts.map((row: { id: string }) => row.id) } } };
    return route.fulfill({ json: route.request().method() === "POST" ? checked : manualSaved ? [checked, missingRun] : [missingRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  const manualForm = page.getByRole("region", { name: "Nhập thêm câu hỏi" });
  await expect(manualForm).toBeVisible();
  await expect(manualForm.getByRole("heading", { name: "Bổ sung câu hỏi" })).toBeVisible();
  await expect(manualForm.getByText("Thêm 1 câu để hoàn tất bộ câu hỏi.", { exact: true })).toBeVisible();
  await manualForm.screenshot({ path: ".local/b04-unified-manual.png" });
  await manualForm.getByLabel("Câu hỏi mới", { exact: true }).fill("Làm sao đo lượng trà khi chỉ có thìa cà phê?");
  await manualForm.getByLabel("Chủ đề", { exact: true }).selectOption(filtered.topics[0]);
  const manualCheck = manualForm.getByRole("button", { name: "Kiểm tra câu vừa nhập" });
  await expect(manualCheck).toBeDisabled();
  await page.getByRole("checkbox", { name: /Tôi đồng ý gửi câu hỏi/ }).check();
  await manualCheck.click();
  await expect(manualForm).toHaveCount(0);
  await expect(page.getByText("Đạt kiểm tra lọc trùng · v2", { exact: true })).toBeVisible();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText("Tập câu hỏi đang lọc", { exact: true })).toBeVisible();
  await expect(page.locator("#b04-set-select")).toHaveCount(0);

  let resumed = false;
  const failedBatch = { ...missingRun, id: "failed-batch", max_refills: 3,
    input_key: manualDraft.key, input: manualDraft, status: "needs_review",
    result: { ...missingRun.result, candidate_prompts: filtered.prompts,
      report: { ...baseReport, pair_reviews: [{ round: 0, status: "failed", calls: 1,
        judgments: [], missing_pairs: [{}, {}, {}, {}, {}], error: { code: "timeout_read", http_status: null, batch_size: 5 } }] } } };
  await page.route("**/api/b04/runs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({ resume_of: "failed-batch", max_refills: 3 });
      resumed = true;
    }
    const finished = { ...failedBatch, id: "resumed-batch", status: "passed", output_key: "resumed-output",
      result: { ...failedBatch.result, status: "passed", prompt_set: filtered,
        report: { ...baseReport, issues: [] } } };
    return route.fulfill({ json: route.request().method() === "POST" ? finished : resumed ? [finished, missingRun] : [failedBatch, missingRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  const resumeButton = page.getByRole("button", { name: "Tiếp tục xử lý" });
  await expect(resumeButton).toBeDisabled();
  await page.getByRole("checkbox", { name: /Tôi đồng ý gửi câu hỏi/ }).check();
  await resumeButton.click();
  await expect(page.getByText("Đạt kiểm tra lọc trùng · v2", { exact: true })).toBeVisible();

  // Human decisions below 0.9 are saved; high-cosine pairs cannot bypass acceptance.
  const left = filtered.prompts[0], right = filtered.prompts[1];
  let humanSaved = false;
  let showHighPair = true;
  const humanDraft = { ...manualDraft, key: "human-draft", review_of: "human-review" };
  const humanRun = { ...failedBatch, id: "human-review", status: "needs_review", result: {
    ...failedBatch.result, candidate_prompts: filtered.prompts,
    comparison_prompts: filtered.prompts, report: { ...baseReport,
      rounds: [{ round: 0, input_count: 30, removed: [] }],
      final_pairs: { semantic_decisions: [{ left_id: left.id, right_id: right.id, similarity: 0.85,
        verdict: "same_answer", reason: "Cùng chủ đề" }] } } } };
  await page.route("**/api/b04/inputs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({ review_of: "human-review",
        distinct_pairs: [[left.id, right.id]], choices: { [left.id]: left.text, [right.id]: right.text } });
      return route.fulfill({ json: humanDraft });
    }
    return route.fulfill({ json: [input, manualDraft, humanDraft] });
  });
  await page.route("**/api/b04/runs", route => {
    if (route.request().method() === "POST") humanSaved = true;
    const finished = { ...humanRun, id: "human-passed", input_key: humanDraft.key, input: humanDraft,
      status: "passed", output_key: "human-output", result: { ...humanRun.result, status: "passed",
        prompt_set: filtered, candidate_prompts: filtered.prompts, report: { ...baseReport, issues: [], rounds: [] } } };
    const high = { ...humanRun, result: { ...humanRun.result,
      candidate_prompts: filtered.prompts.filter(row => row.id !== right.id), report: { ...humanRun.result.report,
        rounds: [{ round: 0, input_count: 30, removed: [{ kept_id: left.id, dropped_id: right.id, similarity: 0.95 }] }],
        final_pairs: { semantic_decisions: [{ left_id: left.id, right_id: right.id, similarity: 0.95,
          verdict: "same_answer", reason: "Trùng theo ngưỡng cosine" }] } } } };
    return route.fulfill({ json: route.request().method() === "POST" ? finished : humanSaved ? [finished, humanRun, missingRun] : [showHighPair ? high : humanRun, missingRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText("Cosine từ 0,9: bỏ một câu hoặc sửa nội dung rồi kiểm tra lại.", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Giữ cả hai, khác mục tiêu" })).toHaveCount(0);
  showHighPair = false;
  await page.reload({ waitUntil: "domcontentloaded" });
  const saveReview = page.getByRole("button", { name: "Kiểm tra và lưu tập đã rà" });
  await page.getByRole("button", { name: "Giữ cả hai, khác mục tiêu" }).click();
  await expect(page.getByText("Đang giữ 30 câu", { exact: true })).toBeVisible();
  await expect(saveReview).toBeDisabled();
  await page.getByRole("checkbox", { name: /Tôi đồng ý gửi câu hỏi/ }).check();
  await saveReview.click();
  await expect(page.getByText("Đạt kiểm tra lọc trùng · v2", { exact: true })).toBeVisible();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText("Tập câu hỏi đang lọc", { exact: true })).toBeVisible();
  await expect(page.locator("#b04-set-select")).toHaveCount(0);

  const legacyRun = { ...humanRun, id: "legacy-policy", input_key: input.key, input,
    config: { retained_pair_report_version: 7 } };
  const migratedInput = { ...humanDraft, key: "migrated-policy", review_of: legacyRun.id };
  let migrated = false;
  await page.route("**/api/b04/inputs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({ review_of: legacyRun.id, choices: {}, apply_policy: true });
      return route.fulfill({ json: migratedInput });
    }
    return route.fulfill({ json: [input, migratedInput] });
  });
  await page.route("**/api/b04/runs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON().input_key).toBe(migratedInput.key);
      migrated = true;
    }
    const done = { ...legacyRun, id: "migrated-result", input_key: migratedInput.key, input: migratedInput,
      config: { retained_pair_report_version: 9 }, status: "passed", output_key: "migrated-output",
      result: { ...legacyRun.result, status: "passed", prompt_set: filtered, candidate_prompts: filtered.prompts,
        report: { ...baseReport, issues: [], rounds: [] } } };
    return route.fulfill({ json: route.request().method() === "POST" ? done : migrated ? [done, legacyRun] : [legacyRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  const migrateButton = page.getByRole("button", { name: "Bắt đầu lọc trùng" });
  await expect(migrateButton).toBeDisabled();
  await expect(page.getByRole("button", { name: "Giữ cả hai, khác mục tiêu" })).toHaveCount(0);
  await page.getByRole("checkbox", { name: /Tôi đồng ý gửi câu hỏi/ }).check();
  await migrateButton.click();
  await expect(page.getByText("Đạt kiểm tra lọc trùng · v2", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: /^Hồ sơ thương hiệu(?: Đã thực hiện)?$/ }).click();
  await expect(page.getByRole("heading", { name: "Hồ sơ thương hiệu hiện tại" })).toBeVisible();
  await expect(page.getByText(/Đã lưu · v2/)).toBeVisible();
  await page.getByText("Xem hoặc sửa brief", { exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Brief thương hiệu", exact: true })).toHaveValue(updatedProfile.sources[0].text);
});

test("the newsroom profile supplies B03 and Writer without re-entering the brief", async ({ page }) => {
  const account = { username: "shared_" + Date.now().toString(36), password: "password123" };
  expect((await page.request.post("/api/auth/register", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const existing = {
    name: "Nếp Giấy", description: "Sổ tay giấy dành cho sinh viên đại học.",
    audience: "Sinh viên thường xuyên mang sổ lên lớp.", voice: "Gần gũi, rõ ràng.",
    forbidden: "rẻ nhất thị trường",
  };
  const response = await page.request.post("/api/newsrooms", { data: { name: "Nếp Giấy Blog", brand: existing } });
  const room = await response.json();
  const headers = { "X-Folio-Newsroom": room.id };
  await page.goto("/#newsrooms/" + room.id + "/brand-workflow");
  await expect(page.getByRole("heading", { name: "Hồ sơ thương hiệu hiện tại" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Thông tin hồ sơ", exact: true }).getByText(existing.description, { exact: true })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Brief thương hiệu", exact: true })).toHaveCount(0);
  await page.getByRole("textbox", { name: "Tên hoặc nhãn chân dung" }).fill("Lan");
  await page.getByRole("textbox", { name: "Nhu cầu", exact: true }).fill("Chọn sổ nhẹ, đủ chỗ ghi bài.");
  const saved = page.waitForResponse(r => r.url().endsWith("/api/brand-profiles/from-workspace") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Lưu và dùng hồ sơ này" }).click();
  expect((await saved).ok()).toBeTruthy();
  await expect(page.getByRole("button", { name: /^Tạo câu hỏi(?: Đã thực hiện)?$/ })).toHaveAttribute("aria-current", "step");
  const workspace = await (await page.request.get("/api/workspace", { headers })).json();
  expect(workspace.brand).toMatchObject(existing);
  expect(workspace.brand.personas).toEqual([{ id: "persona-1", name: "Lan", need: "Chọn sổ nhẹ, đủ chỗ ghi bài." }]);
  expect(workspace.brandProfileRef).toEqual(workspace.brand.profileRef);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByRole("button", { name: /^Tạo câu hỏi(?: Đã thực hiện)?$/ })).toHaveAttribute("aria-current", "step");
  await page.getByRole("button", { name: /^Hồ sơ thương hiệu(?: Đã thực hiện)?$/ }).click();
  const profile = page.getByRole("region", { name: "Thông tin hồ sơ", exact: true });
  await expect(profile.getByText("Lan: Chọn sổ nhẹ, đủ chỗ ghi bài.", { exact: true })).toBeVisible();
  await expect(profile.getByText(existing.description, { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Bài viết", exact: true }).click();
  await page.getByRole("complementary", { name: "Hồ sơ thương hiệu", exact: true }).getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  await page.getByRole("tab", { name: "Hồ sơ tòa soạn", exact: true }).click();
  await page.getByRole("button", { name: "Mở hồ sơ thương hiệu", exact: true }).click();
  await expect(page).toHaveURL(/\/brand-workflow$/);
  await expect(page.getByRole("dialog", { name: "Cài đặt tòa soạn" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Hồ sơ thương hiệu hiện tại" })).toBeVisible();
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
  await page.route("**/api/brand-profiles/analyze", route => {
    const brief = route.request().postDataJSON().brief;
    expect(brief).toContain("Tên thương hiệu: Mộc Trà\n");
    expect(brief).toContain("Chân dung khách hàng: Lan: Chọn sổ dễ mang theo và đủ chỗ ghi bài trên lớp.");
    expect(brief).toContain("Tên miền: https://example.org/");
    expect(brief.split("\n").at(-1)).toBe("Từ cấm: Tuyệt đối an toàn.");
    return route.fulfill({
      json: { profile, saved: { id: profile.id, version: profile.version }, origin: "provider", attempts: 2, repairs: 0, suggestions: [] },
    });
  });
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
  await page.getByRole("button", { name: "Nhập brief mới", exact: true }).click();
  await page.route("**/api/brand-profiles/*/versions/*/preview", route =>
    route.fulfill({ json: { canActivate: false } }));
  const fields = page.getByRole("button", { name: "Điền theo mẫu", exact: true });
  await expect(fields).toHaveAttribute("aria-pressed", "true");
  const name = page.getByRole("textbox", { name: "Tên thương hiệu", exact: true });
  await expect(name).toHaveValue("");
  await name.fill("Thương hiệu thử");
  await page.getByRole("textbox", { name: "Tên khách hàng", exact: true }).fill("Lan");
  await expect(page.getByText("Điền cả tên và nhu cầu để đưa chân dung vào brief.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Phân tích brief" })).toBeEnabled();
  await page.getByRole("button", { name: "Dán brief có sẵn" }).click();
  await expect(page.getByRole("textbox", { name: "Brief thương hiệu", exact: true })).toHaveValue("Tên thương hiệu: Thương hiệu thử");
  await fields.click();
  await expect(name).toHaveValue("Thương hiệu thử");
  await page.getByRole("button", { name: "Điền brief mẫu" }).click();
  await expect(name).toHaveValue("Nếp Giấy");
  await name.fill("Mộc Trà");
  await page.getByRole("textbox", { name: "Website", exact: true }).fill("https://example.org/");
  await page.getByRole("textbox", { name: "Khác (tùy chọn)", exact: true }).fill("Từ cấm: Tuyệt đối an toàn.");
  await page.getByRole("button", { name: "Phân tích brief" }).click();
  await expect(page.getByRole("link", { name: url })).toBeVisible();
  const save = page.getByRole("button", { name: "Lưu thông tin đã chọn" });
  await expect(save).toBeDisabled();
  await page.getByRole("checkbox", { name: new RegExp(text) }).check();
  await save.click();
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /^Tạo câu hỏi(?: Đã thực hiện)?$/ }).click();
  await expect(page.getByText(`Mộc Trà · v${replacement.version}`, { exact: true })).toBeVisible();
});
