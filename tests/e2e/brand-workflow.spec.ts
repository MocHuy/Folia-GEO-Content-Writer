import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

const brand = JSON.parse(readFileSync("data/runtime/b04-trial-brand.json", "utf8"));
const promptSet = JSON.parse(readFileSync("data/runtime/b04-trial-prompts.json", "utf8"));

test("the newsroom Brand page passes the exact saved profile and prompt set between steps", async ({ page }) => {
  // One journey through profile, questions and dedup with about seven reloads: it passes in 42 to 48 s,
  // so the shared 45 s budget failed it at whichever step was running. Each step keeps its own expect timeout.
  test.setTimeout(90_000);
  const account = { username: `brand_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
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
        unreadFields: payload.profileId ? [] : ["forbidden", "claims"],
      },
    });
  });
  const versionUrl = `**/api/brand-profiles/${reference.id}/versions/${reference.version}`;
  // The server job generates, saves and dedups; here it saves the fixture set through the real API.
  let input: { key: string } | undefined;
  let job: Record<string, unknown> | null = null;
  await page.route(`${versionUrl}/prompt-jobs`, async route => {
    expect(route.request().headers()["x-folio-newsroom"]).toBe(room.id);
    expect(route.request().postDataJSON()).toEqual({ topics: ["Pha trà tại nhà"], activate: false });
    const response = await page.request.post("/api/b04/inputs", {
      headers: { "X-Folio-Newsroom": room.id },
      data: { brand: updatedProfile, prompt_set: updatedPromptSet, origin: "user_supplied" },
    });
    expect(response.ok()).toBeTruthy();
    input = await response.json();
    const running = { id: "job-1", phase: "generating", topics: updatedPromptSet.topics, profile: reference, updatedAt: new Date().toISOString() };
    job = { ...running, phase: "needs_review", inputKey: input!.key, promptCount: updatedPromptSet.prompts.length };
    return route.fulfill({ status: 202, json: { job: running } });
  });
  await page.route("**/api/prompt-jobs/latest", route => route.fulfill({ json: { job } }));

  await page.goto(`/#newsrooms/${room.id}`, { waitUntil: "domcontentloaded" });
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  await expect(page.getByRole("navigation", { name: "Công việc tòa soạn" })).toHaveCount(0);
  const dedupPanel = page.getByRole("region", { name: "Cấu hình phiên bản và thực thi" });
  await expect(navigation.getByRole("button", { name: "Thương hiệu", exact: true })).not.toHaveAttribute("aria-current", "page");
  await navigation.getByRole("button", { name: "Thương hiệu", exact: true }).click();
  await expect(page).toHaveURL(/\/brand-workflow$/);
  await expect(navigation.getByRole("button", { name: "Thương hiệu", exact: true })).toHaveAttribute("aria-current", "page");
  // The article list stays off the menu until the newsroom has an article.
  await expect(navigation.getByRole("button", { name: "Bài viết", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Nhập brief mới", exact: true }).click();
  await page.getByRole("textbox", { name: "Brief thương hiệu" }).fill("Mộc Trà hướng dẫn người mới pha trà tại nhà.");
  await page.getByRole("button", { name: "Phân tích brief" }).click();
  const useProfile = page.getByRole("button", { name: "Dùng hồ sơ này" });
  await page.route("**/api/brand-profiles/*/versions/*/preview", route =>
    route.fulfill({ json: { canActivate: false } }));
  await expect(useProfile).toBeDisabled();
  await expect(page.getByText("AI chưa đọc chắc phần từ cấm, tuyên bố thương hiệu.", { exact: false })).toBeVisible();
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
  await useProfile.click();
  await expect(page).toHaveURL(/\/prompt-dedup$/);
  await expect(navigation.getByRole("button", { name: "Câu hỏi khách hàng", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(page.getByLabel("Phiên bản hồ sơ thương hiệu")).toHaveCount(0);
  await expect(page.getByText("Mộc Trà, hồ sơ từ brief", { exact: true })).toBeVisible();
  const progress = page.getByRole("list", { name: "Tiến trình tạo bộ câu hỏi" });
  const savedStep = progress.getByRole("listitem").filter({ hasText: "Đã lưu" });
  await expect(progress.getByRole("listitem")).toHaveCount(4);
  await expect(savedStep).toHaveAttribute("data-state", "todo");
  await expect(dedupPanel).toHaveCount(0);
  await page.getByLabel("Chủ đề được chọn").fill("Pha trà tại nhà");
  await page.route("**/api/b04/config", route => route.fulfill({ json: { configured: true, chat_configured: true, workflow_revision: "uc01-intents-v2" } }));
  await page.route("**/api/b04/runs", route => route.fulfill({ json: route.request().method() === "POST" ? { status: "needs_review" } : [] }));
  await page.route("**/api/brand-profiles", route => {
    expect(route.request().headers()["x-folio-newsroom"]).toBe(room.id);
    return route.fulfill({ json: { items: [brand, reference] } });
  });
  await page.route(versionUrl, route => {
    expect(route.request().headers()["x-folio-newsroom"]).toBe(room.id);
    return route.fulfill({ json: { profile: updatedProfile, origin: "provider", profileHash: "test-profile-hash" } });
  });
  await page.getByRole("button", { name: "Tạo bộ câu hỏi" }).click();
  await expect(dedupPanel).toBeVisible();
  await expect(page.getByRole("button", { name: "Chuyển sang lọc trùng" })).toHaveCount(0);
  await expect(page.getByRole("checkbox", { name: /Tôi đồng ý gửi câu hỏi/ })).toHaveCount(0);
  // The saved set folds the topic form to one line; the pre-dedup table moves into a closed fold.
  await expect(page.getByLabel("Chủ đề được chọn")).toHaveCount(0);
  await expect(page.getByRole("list", { name: "Chủ đề đã dùng" }).getByRole("listitem")).toHaveText(["Pha trà tại nhà"]);

  await page.route("**/api/b04/config", route => route.fulfill({
    json: {
      configured: true, chat_configured: true, embedding_model: "fixture-embedding", chat_model: "fixture-chat",
      max_refills: 3, workflow_revision: "uc01-intents-v2", retained_pair_report_version: 9,
    }
  }));
  const filtered = { ...updatedPromptSet, version: 2 };
  await page.route("**/api/b04/runs", route => route.fulfill({
    json: [{
      id: "b04-passed", input_key: input!.key, output_key: "filtered-set", input, status: "passed", origin: "fixture",
      result: {
        status: "passed", prompt_set: filtered, candidate_prompts: filtered.prompts,
        report: {
          threshold: 0.9, kept_ids: filtered.prompts.map((item: { id: string }) => item.id), issues: [],
          rules: null, embedding_model: null, embedding_origin: "fixture", embedding_calls: 1,
          generator_calls: 0, final_pairs: {
            checked_pairs: 435, max_similarity: 0.8, all_pairs_below_threshold: true,
            semantic_decisions: [{
              left_id: filtered.prompts[0].id, right_id: filtered.prompts[1].id, similarity: 0.8,
              verdict: "different_answers", reason: "Một câu hỏi cách pha, một câu hỏi cách bảo quản.",
            }],
          }, rounds: [], reviews: [{ round: 1, accepted_ids: ["refill-good"], rejected_ids: ["refill-bad"], uncertain_ids: [] }]
        },
      },
    }]
  }));
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByRole("list", { name: "Chủ đề đã dùng" }).getByRole("listitem")).toHaveText(updatedPromptSet.topics);
  await expect(page.getByRole("cell", { name: updatedPromptSet.prompts[0].text, exact: true })).toBeVisible();
  await expect(savedStep).toHaveAttribute("data-state", "done");
  await expect(page.getByRole("region", { name: "Câu hỏi khách hàng" }).getByRole("button", { name: "Đo độ hiện diện" })).toBeVisible();
  await expect(page.getByText("1 bộ đã lưu", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Tạo lại bộ câu hỏi" }).click();
  await expect(page.getByLabel("Chủ đề được chọn")).toHaveValue("");
  await page.getByRole("button", { name: "Hủy tạo bộ mới" }).click();
  await expect(savedStep).toHaveAttribute("data-state", "done");
  const setPicker = page.getByRole("combobox", { name: "Bộ câu hỏi", exact: true });
  await expect(setPicker.locator("option:checked")).toHaveText(/^Pha trà tại nhà: \d+ câu, Đã lưu$/);
  await page.getByRole("button", { name: /^Đổi tên bộ / }).click();
  await page.getByRole("textbox", { name: "Tên bộ câu hỏi" }).fill("  Bộ   mùa hè ");
  await page.getByRole("button", { name: "Lưu tên" }).click();
  await expect(setPicker.locator("option:checked")).toHaveText(/^Bộ mùa hè: \d+ câu, Đã lưu$/);
  await page.getByRole("button", { name: "Xóa bộ Bộ mùa hè" }).click();
  await expect(page.getByRole("alertdialog", { name: "Xác nhận xóa bộ câu hỏi" })).toContainText("Kết quả các lần đo đã dùng bộ này vẫn được giữ.");
  await page.getByRole("button", { name: "Giữ lại" }).click();
  await expect(page.getByRole("alertdialog")).toHaveCount(0);

  const questionsRegion = page.getByRole("region", { name: "Câu hỏi khách hàng" });
  await expect(dedupPanel).toHaveCount(0);
  await expect(questionsRegion).not.toContainText("fixture-embedding");
  await expect(questionsRegion).not.toContainText("fixture-chat");
  await expect(page.locator("#b04-set-select")).toHaveCount(0);
  await expect(page.getByText("Chi tiết kiểm tra B04", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Đạt lọc trùng: bộ câu hỏi v2", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Cần câu trả lời riêng: Một câu hỏi cách pha, một câu hỏi cách bảo quản.", { exact: true })).toHaveCount(0);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText("Chi tiết kiểm tra B04", { exact: true })).toHaveCount(0);
  await expect(savedStep).toHaveAttribute("data-state", "done");
  await expect(setPicker.locator("option:checked")).toHaveText(/^Bộ mùa hè: /);
  await expect(page.getByLabel("Vòng bổ sung khi loại trùng")).toHaveCount(0);

  // Deleting the only set returns the page to the first-run generator, also after a reload.
  await page.getByRole("button", { name: "Xóa bộ Bộ mùa hè" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Xóa bộ", exact: true }).click();
  await expect(setPicker).toHaveCount(0);
  await expect(page.getByLabel("Chủ đề được chọn")).toBeEditable();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(setPicker).toHaveCount(0);
  await expect(page.getByLabel("Chủ đề được chọn")).toBeEditable();


  // A 29-row result with no review pairs must still allow a manual addition.
  const retained = filtered.prompts.slice(0, 29);
  const manualDraft = { ...input, key: "manual-draft", review_of: "missing-one" };
  let manualSaved = false;
  const baseReport = {
    threshold: 0.9, kept_ids: retained.map((row: { id: string }) => row.id),
    issues: [{ code: "too_few_prompts", path: "/prompts" }, { code: "refill_limit_exhausted", path: "/generation" }], rules: null,
    embedding_model: null, embedding_origin: "fixture", embedding_calls: 1, generator_calls: 0,
    final_pairs: null, rounds: []
  };
  const missingRun = {
    id: "missing-one", input_key: input.key, input, status: "not_passed", origin: "fixture",
    result: { status: "not_passed", prompt_set: null, candidate_prompts: retained, report: baseReport }
  };
  await page.route("**/api/b04/inputs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({
        review_of: "missing-one", choices: {},
        addition: { text: "Làm sao đo lượng trà khi chỉ có thìa cà phê?", topic: filtered.topics[0] }
      });
      return route.fulfill({ json: manualDraft });
    }
    return route.fulfill({ json: [input, manualDraft] });
  });
  await page.route("**/api/b04/runs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({ input_key: manualDraft.key, max_refills: 0, confirm_provider: true });
      manualSaved = true;
    }
    const checked = {
      ...missingRun, id: "manual-passed", input_key: manualDraft.key, input: manualDraft,
      status: "passed", output_key: "manual-output", result: {
        status: "passed", prompt_set: filtered,
        candidate_prompts: filtered.prompts, report: { ...baseReport, issues: [], kept_ids: filtered.prompts.map((row: { id: string }) => row.id) }
      }
    };
    return route.fulfill({ json: route.request().method() === "POST" ? checked : manualSaved ? [checked, missingRun] : [missingRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  const manualForm = page.getByRole("region", { name: "Nhập thêm câu hỏi" });
  await expect(manualForm).toBeVisible();
  await expect(manualForm.getByRole("heading", { name: "Bổ sung câu hỏi" })).toBeVisible();
  await expect(manualForm.getByText("Thêm 1 câu để hoàn tất bộ câu hỏi.", { exact: true })).toBeVisible();
  await manualForm.screenshot({ path: ".local/b04-unified-manual.png" });
  await manualForm.getByLabel("Câu hỏi mới", { exact: true }).fill("Làm sao đo lượng trà khi chỉ có thìa cà phê?");
  if (filtered.topics.length > 1) await manualForm.getByRole("radio", { name: new RegExp(filtered.topics[0]) }).check();
  const manualCheck = manualForm.getByRole("button", { name: "Kiểm tra câu vừa nhập" });
  await manualCheck.click();
  await expect(manualForm).toHaveCount(0);
  await expect(savedStep).toHaveAttribute("data-state", "done");
  await expect(page.getByText("Đạt lọc trùng: bộ câu hỏi v2", { exact: true })).toHaveCount(0);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(dedupPanel).toHaveCount(0);
  await expect(page.locator("#b04-set-select")).toHaveCount(0);

  let resumed = false;
  const failedBatch = {
    ...missingRun, id: "failed-batch", max_refills: 3,
    input_key: manualDraft.key, input: manualDraft, status: "needs_review",
    result: {
      ...missingRun.result, candidate_prompts: filtered.prompts,
      report: {
        ...baseReport, pair_reviews: [{
          round: 0, status: "failed", calls: 1,
          judgments: [], missing_pairs: [{}, {}, {}, {}, {}], error: { code: "timeout_read", http_status: null, batch_size: 5 }
        }]
      }
    }
  };
  await page.route("**/api/b04/runs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({ resume_of: "failed-batch", max_refills: 3 });
      resumed = true;
    }
    const finished = {
      ...failedBatch, id: "resumed-batch", status: "passed", output_key: "resumed-output",
      result: {
        ...failedBatch.result, status: "passed", prompt_set: filtered,
        report: { ...baseReport, issues: [] }
      }
    };
    return route.fulfill({ json: route.request().method() === "POST" ? finished : resumed ? [finished, missingRun] : [failedBatch, missingRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  const resumeButton = page.getByRole("button", { name: "Tiếp tục xử lý" });
  await expect(resumeButton).toBeEnabled();
  await resumeButton.click();
  await expect(savedStep).toHaveAttribute("data-state", "done");
  await expect(page.getByText("Đạt lọc trùng: bộ câu hỏi v2", { exact: true })).toHaveCount(0);

  // Human decisions below 0.9 are saved; high-cosine pairs cannot bypass acceptance.
  const left = filtered.prompts[0], right = filtered.prompts[1], third = filtered.prompts[2];
  let humanSaved = false;
  let showHighPair = true;
  const humanDraft = { ...manualDraft, key: "human-draft", review_of: "human-review" };
  const humanRun = { ...failedBatch, id: "human-review", status: "needs_review", result: {
    ...failedBatch.result, candidate_prompts: filtered.prompts,
    comparison_prompts: filtered.prompts, report: { ...baseReport,
      rounds: [{ round: 0, input_count: 30, removed: [] }],
      final_pairs: { semantic_decisions: [{ left_id: left.id, right_id: right.id, similarity: 0.85,
        verdict: "same_answer", reason: "Cùng chủ đề" }, { left_id: left.id, right_id: third.id, similarity: 0.897,
        verdict: "same_answer", reason: "Cùng chủ đề" }] } } } };
  await page.route("**/api/b04/inputs", route => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toMatchObject({
        review_of: "human-review",
        distinct_pairs: [[left.id, right.id]], choices: { [left.id]: left.text, [right.id]: right.text }
      });
      return route.fulfill({ json: humanDraft });
    }
    return route.fulfill({ json: [input, manualDraft, humanDraft] });
  });
  await page.route("**/api/b04/runs", route => {
    if (route.request().method() === "POST") humanSaved = true;
    const finished = {
      ...humanRun, id: "human-passed", input_key: humanDraft.key, input: humanDraft,
      status: "passed", output_key: "human-output", result: {
        ...humanRun.result, status: "passed",
        prompt_set: filtered, candidate_prompts: filtered.prompts, report: { ...baseReport, issues: [], rounds: [] }
      }
    };
    const high = {
      ...humanRun, result: {
        ...humanRun.result,
        candidate_prompts: filtered.prompts.filter(row => row.id !== right.id), report: {
          ...humanRun.result.report,
          rounds: [{ round: 0, input_count: 30, removed: [{ kept_id: left.id, dropped_id: right.id, similarity: 0.95 }] }],
          final_pairs: {
            semantic_decisions: [{
              left_id: left.id, right_id: right.id, similarity: 0.95,
              verdict: "same_answer", reason: "Trùng theo ngưỡng cosine"
            }]
          }
        }
      }
    };
    return route.fulfill({ json: route.request().method() === "POST" ? finished : humanSaved ? [finished, humanRun, missingRun] : [showHighPair ? high : humanRun, missingRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  // Pairs the limit already settled sit in a closed list.
  await page.getByText(/^Cặp đã tự lọc \(1\)$/).click();
  await expect(page.getByText("Giống từ 90%: chỉ giữ một câu, hoặc sửa một câu cho khác đi.", { exact: true })).toBeVisible();
  await expect(page.getByRole("radio", { name: "Giữ cả hai" })).toBeDisabled();
  await expect(page.getByText("Trùng theo ngưỡng cosine", { exact: false })).toBeVisible();
  showHighPair = false;
  await page.reload({ waitUntil: "domcontentloaded" });
  const saveReview = page.getByRole("button", { name: "Kiểm tra và lưu tập đã rà" });
  await expect(page.getByText("Xem toàn bộ", { exact: false })).toBeVisible();
  await expect(page.getByText("Chưa chọn", { exact: true })).toHaveCount(2);
  // 0.897 must not read as the 90% limit while "Giữ cả hai" is still allowed.
  await expect(page.locator(".b04-pair-score").nth(1)).toHaveText("giống 89%");
  await expect(page.getByRole("radio", { name: "Giữ cả hai" }).nth(1)).toBeEnabled();
  // A question in two open pairs is named once, with a one-click drop that settles both.
  const shared = page.getByLabel("Câu nằm trong nhiều cặp");
  await expect(shared).toContainText(`${left.id} có trong 2 cặp (cặp 1, cặp 2).`);
  await page.getByRole("button", { name: `Bỏ ${left.id}` }).click();
  await expect(page.getByText("Đã chọn 2/2 cặp", { exact: true })).toBeVisible();
  await expect(shared).toHaveCount(0);
  await page.getByRole("radio", { name: `Chỉ giữ ${left.id}` }).first().check();
  await expect(page.getByText("Đang giữ 29 câu", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sinh thêm 1 câu và kiểm tra" })).toBeEnabled();
  await page.getByLabel("Báo cáo B04").screenshot({ path: ".local/b04-pair-review.png" });
  await page.getByRole("radio", { name: "Giữ cả hai" }).first().check();
  await expect(page.getByText("Đã chọn 1/2 cặp", { exact: true })).toBeVisible();
  await expect(page.getByText("Đang giữ 30 câu", { exact: true })).toBeVisible();
  await expect(saveReview).toBeEnabled();
  await saveReview.click();
  await expect(savedStep).toHaveAttribute("data-state", "done");
  await expect(page.getByText("Đạt lọc trùng: bộ câu hỏi v2", { exact: true })).toHaveCount(0);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(dedupPanel).toHaveCount(0);
  await expect(page.locator("#b04-set-select")).toHaveCount(0);

  const legacyRun = {
    ...humanRun, id: "legacy-policy", input_key: input.key, input,
    config: { retained_pair_report_version: 7 }
  };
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
    const done = {
      ...legacyRun, id: "migrated-result", input_key: migratedInput.key, input: migratedInput,
      config: { retained_pair_report_version: 9 }, status: "passed", output_key: "migrated-output",
      result: {
        ...legacyRun.result, status: "passed", prompt_set: filtered, candidate_prompts: filtered.prompts,
        report: { ...baseReport, issues: [], rounds: [] }
      }
    };
    return route.fulfill({ json: route.request().method() === "POST" ? done : migrated ? [done, legacyRun] : [legacyRun] });
  });
  await page.reload({ waitUntil: "domcontentloaded" });
  const migrateButton = page.getByRole("button", { name: "Bắt đầu lọc trùng" });
  await expect(migrateButton).toBeEnabled();
  await expect(page.getByRole("radio", { name: "Giữ cả hai" })).toHaveCount(0);
  await migrateButton.click();
  await expect(savedStep).toHaveAttribute("data-state", "done");
  await expect(page.getByText("Đạt lọc trùng: bộ câu hỏi v2", { exact: true })).toHaveCount(0);

  await navigation.getByRole("button", { name: "Thương hiệu", exact: true }).click();
  await expect(page).toHaveURL(/\/brand-workflow$/);
  await expect(page.getByRole("heading", { name: "Hồ sơ thương hiệu hiện tại" })).toBeVisible();
  await expect(page.locator(".brief-state").getByText("Đã lưu", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /Xem hoặc sửa brief/ }).click();
  await expect(page.getByRole("textbox", { name: "Brief thương hiệu", exact: true })).toHaveValue(updatedProfile.sources[0].text);
});

test("the newsroom profile supplies B03 and Writer without re-entering the brief", async ({ page }) => {
  const account = { username: "shared_" + Date.now().toString(36), password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const existing = {
    name: "Nếp Giấy", description: "Sổ tay giấy dành cho sinh viên đại học.",
    audience: "Sinh viên thường xuyên mang sổ lên lớp.", voice: "Gần gũi, rõ ràng.",
    forbidden: "rẻ nhất thị trường",
    website: "https://nepgiay.example/about",
  };
  const response = await page.request.post("/api/newsrooms", { data: { name: "Nếp Giấy Blog", brand: existing } });
  const room = await response.json();
  const headers = { "X-Folio-Newsroom": room.id };
  // Main now hides the article navigation until the newsroom has its first draft.
  const draft = await page.request.post("/api/articles", { headers, data: { title: "Bản nháp kiểm thử hồ sơ", engine: "demo", run: false } });
  expect(draft.status()).toBe(201);
  await page.goto("/#newsrooms/" + room.id + "/brand-workflow");
  await expect(page.getByRole("heading", { name: existing.name, exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Thông tin hồ sơ", exact: true }).getByText(existing.description, { exact: true })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Brief thương hiệu", exact: true })).toHaveCount(0);
  const navigation = page.getByRole("navigation", { name: "Điều hướng tòa soạn" });
  await expect(navigation.getByRole("button", { name: "Thương hiệu", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(navigation.getByRole("button", { name: "Đo độ hiện diện", exact: true })).toBeVisible();
  await expect(page.getByRole("list", { name: "Tiến trình tạo bộ câu hỏi" })).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "Thanh điều hướng chính" })
    .getByRole("button", { name: "Folia, về trang chủ" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Thông tin hồ sơ", exact: true })
    .getByText("Chưa có", { exact: true }).first()).toBeVisible();

  const desktop = page.viewportSize()!;
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("textbox", { name: "Tên hoặc nhãn chân dung" }).first()).toBeVisible();
  const fitsViewport = () => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  await expect.poll(fitsViewport).toBe(true);
  await page.setViewportSize(desktop);
  await expect.poll(fitsViewport).toBe(true);

  const personas = [
    { name: "Lan", need: "Chọn sổ nhẹ, đủ chỗ ghi bài." },
    { name: "Minh", need: "Cần giấy dày để dùng bút mực." },
  ];
  const saveButton = page.getByRole("button", { name: "Lưu và dùng hồ sơ này" });
  for (const [index, row] of personas.entries()) {
    await expect(saveButton).toBeDisabled();
    await expect(saveButton).toHaveAccessibleDescription(`Còn ${personas.length - index} chân dung thiếu tên hoặc nhu cầu.`);
    const group = page.getByRole("group", { name: `Chân dung ${index + 1}`, exact: true });
    await group.getByRole("textbox", { name: "Tên hoặc nhãn chân dung" }).fill(row.name);
    await group.getByRole("textbox", { name: "Nhu cầu", exact: true }).fill(row.need);
  }
  await expect(page.getByRole("button", { name: /^Xóa chân dung/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Thêm chân dung", exact: true }).click();
  await expect(saveButton).toBeDisabled();
  await page.getByRole("button", { name: "Xóa chân dung 3", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Tên hoặc nhãn chân dung" })).toHaveCount(2);

  const updatedVoice = "Gần gũi, rõ ràng và thực tế.";
  const beforeEdit = await (await page.request.get("/api/brand-profiles/from-workspace", { headers })).json();
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  await page.getByRole("textbox", { name: "Giọng thương hiệu", exact: true }).fill(updatedVoice);
  await expect(saveButton).toBeDisabled();
  await expect(page.getByRole("region", { name: "Thông tin hồ sơ" })).toContainText(existing.website);
  await page.getByRole("button", { name: "Lưu thay đổi", exact: true }).click();
  await page.getByRole("dialog", { name: "Lưu thay đổi hồ sơ?" }).getByRole("button", { name: "Xác nhận lưu" }).click();
  await expect(page.getByRole("region", { name: "Thông tin hồ sơ" })).toContainText(updatedVoice);
  await expect(page.getByRole("textbox", { name: "Tên hoặc nhãn chân dung" }).first()).toHaveValue(personas[0].name);
  const afterEdit = await (await page.request.get("/api/brand-profiles/from-workspace", { headers })).json();
  expect(afterEdit.brandHash).not.toBe(beforeEdit.brandHash);

  const confirm = page.getByRole("dialog", { name: "Lưu và dùng hồ sơ này?" });
  await saveButton.click();
  await expect(confirm.getByText("Hồ sơ gồm 2 chân dung khách hàng.", { exact: true })).toBeVisible();
  await confirm.getByRole("button", { name: "Quay lại", exact: true }).click();
  await expect(confirm).toHaveCount(0);
  await expect(saveButton).toBeFocused();
  const beforeConfirm = await (await page.request.get("/api/brand-profiles", { headers })).json();
  expect(beforeConfirm.items).toEqual([]);

  await saveButton.click();
  const saved = page.waitForResponse(r => r.url().endsWith("/api/brand-profiles/from-workspace") && r.request().method() === "POST");
  await confirm.getByRole("button", { name: "Xác nhận lưu", exact: true }).click();
  const saveResponse = await saved;
  expect(saveResponse.ok()).toBeTruthy();
  expect(saveResponse.request().postDataJSON()).toEqual({ personas, expectedBrandHash: afterEdit.brandHash });
  await expect(page).toHaveURL(/\/prompt-dedup$/);
  await expect(page.getByLabel("Chủ đề được chọn")).toBeVisible();
  const workspace = await (await page.request.get("/api/workspace", { headers })).json();
  expect(workspace.brand).toMatchObject({ ...existing, voice: updatedVoice });
  expect(workspace.brand.personas).toEqual(personas.map((row, index) => ({ ...row, id: `persona-${index + 1}` })));
  expect(workspace.brandProfileRef).toEqual(workspace.brand.profileRef);
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByLabel("Chủ đề được chọn")).toBeVisible();
  await navigation.getByRole("button", { name: "Thương hiệu", exact: true }).click();
  const profile = page.getByRole("region", { name: "Thông tin hồ sơ", exact: true });
  await expect(profile.getByText("Lan: Chọn sổ nhẹ, đủ chỗ ghi bài.", { exact: true })).toBeVisible();
  await expect(profile.getByText(existing.description, { exact: true })).toBeVisible();

  // A profile built from the newsroom has no brief: answers are written into it without AI.
  await expect(page.getByRole("button", { name: /Xem hoặc sửa brief/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Phân tích từ brief khác/ })).toBeVisible();
  let analyzed = false;
  await page.route("**/api/brand-profiles/analyze", route => { analyzed = true; return route.abort(); });
  const versions = async () => (await (await page.request.get("/api/brand-profiles", { headers })).json()).items.length;
  const before = await versions();
  await page.getByText(/Thông tin có thể bổ sung sau/).click();
  await page.getByRole("textbox", { name: "Tên gọi khác", exact: true }).fill("NG, Nep Giay");
  await page.getByRole("button", { name: "Lưu vào hồ sơ", exact: true }).click();
  await expect(profile.getByText("Nep Giay", { exact: true })).toBeVisible();
  expect(await versions()).toBe(before + 1);
  expect(analyzed).toBe(false);
  await page.getByRole("navigation", { name: "Điều hướng tòa soạn" }).getByRole("button", { name: "Đo độ hiện diện", exact: true }).click();
  await expect(page.getByRole("complementary", { name: "Hồ sơ thương hiệu", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: /mở menu tài khoản$/ }).click();
  await page.getByRole("menuitem", { name: "Cài đặt tòa soạn" }).click();
  await page.getByRole("tab", { name: "Hồ sơ tòa soạn", exact: true }).click();
  await page.getByRole("button", { name: "Mở hồ sơ thương hiệu", exact: true }).click();
  await expect(page).toHaveURL(/\/brand-workflow$/);
  await expect(page.getByRole("dialog", { name: "Cài đặt tòa soạn" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Hồ sơ thương hiệu hiện tại" })).toBeVisible();
});

test("manual edits to a versioned Brand profile stay inactive until applied", async ({ page }, testInfo) => {
  const account = { username: `edit_brand_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const response = await page.request.post("/api/newsrooms", {
    data: {
      name: "Sổ tay thử", brand: {
        name: "Nếp Giấy", description: "Sổ tay giấy dùng cho sinh viên đại học.", audience: "Sinh viên ghi bài", voice: "Gần gũi, dễ đọc",
      }
    }
  });
  expect(response.ok()).toBeTruthy();
  const room = await response.json();
  const headers = { "X-Folio-Newsroom": room.id };
  const source = await (await page.request.get("/api/brand-profiles/from-workspace", { headers })).json();
  const seed = await page.request.post("/api/brand-profiles/from-workspace", {
    headers, data: {
      expectedBrandHash: source.brandHash, personas: [{ name: "Lan", need: "Cần sổ dễ mang lên lớp." }],
    }
  });
  expect(seed.ok(), await seed.text()).toBeTruthy();
  const { profile: first } = await seed.json();
  const versionPath = `/api/brand-profiles/${first.id}/versions/1`;
  const preview = await (await page.request.get(`${versionPath}/preview`, { headers })).json();
  expect((await page.request.post(`${versionPath}/activate`, {
    headers, data: {
      confirm: true, expectedBrandHash: preview.baseBrandHash,
    }
  })).ok()).toBeTruthy();

  await page.goto(`/#newsrooms/${room.id}/brand-workflow`);
  const edit = page.getByRole("button", { name: "Chỉnh sửa", exact: true });
  const tagline = page.getByRole("textbox", { name: "Khẩu hiệu", exact: true });
  const save = page.getByRole("button", { name: "Lưu bản mới", exact: true });
  const confirm = page.getByRole("dialog", { name: "Lưu bản hồ sơ mới?" });
  const listVersions = async () => (await page.request.get("/api/brand-profiles", { headers })).json();
  await edit.click();
  await expect(tagline).toHaveValue("");
  await expect(save).toBeDisabled();
  await tagline.fill("Nội dung bỏ đi");
  let writes = 0;
  page.on("request", request => {
    if (request.method() === "POST" && request.url().endsWith(`${versionPath}/edit`)) writes += 1;
  });
  await page.getByRole("button", { name: "Hủy", exact: true }).click();
  await expect(edit).toBeFocused();
  expect(writes).toBe(0);
  expect((await listVersions()).items).toHaveLength(1);

  await edit.click();
  await expect(tagline).toHaveValue("");
  await tagline.fill("Ghi lại mỗi ngày");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: testInfo.outputPath("brand-edit-1440.png"), animations: "disabled" });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.screenshot({ path: testInfo.outputPath("brand-edit-390.png"), animations: "disabled" });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await save.click();
  await confirm.getByRole("button", { name: "Quay lại", exact: true }).click();
  await expect(save).toBeFocused();
  expect(writes).toBe(0);
  await save.click();
  await confirm.getByRole("button", { name: "Xác nhận lưu", exact: true }).click();
  await expect(page.locator(".brief-state").getByText("Đã lưu", { exact: true })).toBeVisible();
  expect(writes).toBe(1);
  expect((await listVersions()).active).toEqual({ id: first.id, version: 1 });
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText("Phiên bản này có thông tin chỉnh sửa thủ công.", { exact: false })).toBeVisible();
  // A manual version not yet applied cannot feed question generation.
  await page.getByRole("navigation", { name: "Điều hướng tòa soạn" }).getByRole("button", { name: "Câu hỏi khách hàng", exact: true }).click();
  await expect(page.getByText("Cần một hồ sơ thương hiệu đã xác nhận trước khi sinh câu hỏi.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Chủ đề được chọn")).toHaveCount(0);
  await page.getByRole("button", { name: "Mở hồ sơ thương hiệu", exact: true }).click();
  await page.getByRole("button", { name: "Dùng hồ sơ này" }).click();
  await expect(page.getByLabel("Chủ đề được chọn")).toBeVisible();
  const current = await (await page.request.get("/api/workspace", { headers })).json();
  expect(current.brand).toMatchObject({ tagline: "Ghi lại mỗi ngày", profileRef: { id: first.id, version: 2 } });
});

test("a brief profile sits beside the newsroom profile and neither replaces the other", async ({ page }, testInfo) => {
  const account = { username: `two_profiles_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const { id } = await (await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn hai hồ sơ", brand: { name: "Trạm Giấy", description: "Văn phòng phẩm làm từ giấy tái chế", audience: "Học sinh, sinh viên", voice: "Gần gũi", forbidden: "" } },
  })).json();
  const headers = { "X-Folio-Newsroom": id };
  const source = await (await page.request.get("/api/brand-profiles/from-workspace", { headers })).json();
  const { profile: first } = await (await page.request.post("/api/brand-profiles/from-workspace", {
    headers, data: { expectedBrandHash: source.brandHash, personas: [{ name: "Lan", need: "Cần sổ dễ mang lên lớp." }] },
  })).json();
  const apply = async (version: number) => {
    const path = `/api/brand-profiles/${first.id}/versions/${version}`;
    const preview = await (await page.request.get(`${path}/preview`, { headers })).json();
    expect((await page.request.post(`${path}/activate`, { headers, data: { confirm: true, expectedBrandHash: preview.baseBrandHash } })).ok()).toBeTruthy();
  };
  await apply(1);
  await page.goto(`/#newsrooms/${id}/brand-workflow`);
  await expect(page.locator(".brief-state").getByText("Đã lưu", { exact: true })).toBeVisible();
  const choice = page.getByRole("group", { name: "Hồ sơ đang xem" });
  await expect(choice).toHaveCount(0);

  // The stored brief result keeps the newsroom id and takes the next version, as the analyze route does.
  const text = "Trạm Giấy Brief giúp người đi làm ghi chép gọn. An cần sổ nhỏ để ghi việc. Giọng văn rõ ràng, thân thiện. Dành cho người đi làm bận rộn.";
  const cite = (path: string, quote: string) => ({ path, source_id: "brief-1", quote, start: text.indexOf(quote), end: text.indexOf(quote) + quote.length });
  const briefProfile = (version: number, name: string) => ({
    ...first, version,
    sources: [{ id: "brief-1", kind: "brief", reference: "user:brief", text }],
    attributes: {
      ...first.attributes, name, description: "giúp người đi làm ghi chép gọn", audience: "người đi làm bận rộn",
      voice: "rõ ràng, thân thiện", personas: [{ id: "persona-an", name: "An", need: "cần sổ nhỏ để ghi việc" }],
    },
    provenance: [
      cite("/attributes/name", name), cite("/attributes/description", "giúp người đi làm ghi chép gọn"),
      cite("/attributes/audience", "người đi làm bận rộn"), cite("/attributes/voice", "rõ ràng, thân thiện"),
      cite("/attributes/personas/0/name", "An"), cite("/attributes/personas/0/need", "cần sổ nhỏ để ghi việc"),
    ],
  });
  const add = async (version: number, name: string) => {
    const saved = await page.request.post("/api/brand-profiles", { headers, data: { profile: briefProfile(version, name), expectedVersion: version - 1 } });
    expect(saved.ok(), await saved.text()).toBeTruthy();
  };
  await add(2, "Trạm Giấy Brief giúp");
  await add(3, "Trạm Giấy Brief");

  await page.reload({ waitUntil: "domcontentloaded" });
  const own = choice.getByRole("button", { name: /^Từ thông tin tòa soạn/ });
  const brief = choice.getByRole("button", { name: /^Từ brief/ });
  await expect(choice.getByRole("button")).toHaveCount(2);
  await expect(own).toHaveAttribute("aria-pressed", "true");
  await expect(own).toContainText("Đang dùng");
  await expect(brief).not.toContainText("Đang dùng");
  // Briefs are entered on the brief profile only.
  await expect(page.getByRole("button", { name: /Phân tích từ brief khác/ })).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Brief thương hiệu" })).toHaveCount(0);
  await expect(page.getByText(/hồ sơ v\d/)).toHaveCount(0);
  await brief.click();
  await expect(brief).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".brand-workflow-panel").first()).toContainText("Trạm Giấy Brief");
  await expect(page.getByRole("button", { name: /Xem hoặc sửa brief/ })).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: testInfo.outputPath("two-profiles-1440.png"), animations: "disabled" });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.screenshot({ path: testInfo.outputPath("two-profiles-390.png"), animations: "disabled" });
  await page.setViewportSize({ width: 1440, height: 1000 });

  // Looking at the brief profile changes nothing; a reload returns to the one in use.
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(own).toHaveAttribute("aria-pressed", "true");

  // Editing the newsroom profile still works after a brief, and leaves the brief profile alone.
  await page.getByRole("button", { name: "Chỉnh sửa", exact: true }).click();
  await expect(choice).toHaveCount(0);
  await page.getByRole("textbox", { name: "Khẩu hiệu", exact: true }).fill("Ghi lại mỗi ngày");
  await page.getByRole("button", { name: "Lưu bản mới", exact: true }).click();
  await page.getByRole("dialog", { name: "Lưu bản hồ sơ mới?" }).getByRole("button", { name: "Xác nhận lưu", exact: true }).click();
  await expect(own).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".brand-workflow-panel").first()).toContainText("Ghi lại mỗi ngày");
  await brief.click();
  await expect(brief).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".brand-workflow-panel").first()).not.toContainText("Ghi lại mỗi ngày");

  // Applying moves the mark, and the questions page names the profile it works from.
  await page.getByRole("button", { name: "Dùng hồ sơ này" }).click();
  await expect(page.getByText("Trạm Giấy Brief, hồ sơ từ brief", { exact: true })).toBeVisible();
  const { active } = await (await page.request.get("/api/brand-profiles", { headers })).json();
  expect(active).toEqual({ id: first.id, version: 3 });
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.getByRole("navigation", { name: "Điều hướng tòa soạn" }).getByRole("button", { name: "Thương hiệu", exact: true }).click();
  await expect(brief).toHaveAttribute("aria-pressed", "true");
  await expect(brief).toContainText("Đang dùng");
  await own.click();
  await expect(page.locator(".brand-workflow-panel").first()).toContainText("Ghi lại mỗi ngày");
});

test("B02 automatically previews the homepage and only saves checked information", async ({ page }) => {
  const account = { username: `website_${Date.now().toString(36)}`, password: "Folia sample password 2026!" };
  expect((await page.request.post("/api/__qa/account", { data: account })).status()).toBe(201);
  expect((await page.request.post("/api/auth/login", { data: account })).ok()).toBeTruthy();
  const workspace = await page.request.post("/api/newsrooms", {
    data: { name: "Tòa soạn website", brand: { name: "Mộc Trà", description: "Thương hiệu trà thảo mộc của nhóm", audience: "Người pha trà", voice: "Gần gũi", forbidden: "Tuyên bố chưa kiểm chứng" } },
  });
  expect(workspace.ok()).toBeTruthy();
  const { id } = await workspace.json();
  const profile = { ...brand, attributes: { ...brand.attributes, website_domains: ["example.org"] } };
  const text = "Trà hoa cúc đóng gói 50 g";
  const url = "https://example.org/";
  const typed = "Mộc Trà bán trà thảo mộc. Lan cần chọn trà dễ pha tại nhà. Website: https://example.org/";
  const replacement = { ...profile, version: profile.version + 1, attributes: { ...profile.attributes, products: [text] } };
  await page.route("**/api/brand-profiles/analyze", route => {
    const brief = route.request().postDataJSON().brief;
    expect(brief).toBe(typed);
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
  // Only free text is accepted here; the structured form lives with the newsroom profile.
  await expect(page.getByRole("button", { name: "Điền theo mẫu" })).toHaveCount(0);
  const brief = page.getByRole("textbox", { name: "Brief thương hiệu", exact: true });
  await expect(brief).toHaveValue("");
  await page.getByRole("button", { name: "Điền brief mẫu" }).click();
  await expect(brief).toHaveValue(/^Nếp Giấy cung cấp sổ tay giấy/);
  await brief.fill(typed);
  await page.getByRole("button", { name: "Phân tích brief" }).click();
  await expect(page.getByRole("link", { name: url })).toBeVisible();
  const save = page.getByRole("button", { name: "Lưu thông tin đã chọn" });
  await expect(save).toBeDisabled();
  await page.getByRole("checkbox", { name: new RegExp(text) }).check();
  await save.click();
  await expect(page.getByText(text, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Dùng hồ sơ này" }).click();
  await expect(page.getByText("Mộc Trà, hồ sơ từ brief", { exact: true })).toBeVisible();
});
