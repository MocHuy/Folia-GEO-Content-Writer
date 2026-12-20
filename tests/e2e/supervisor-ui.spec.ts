import { expect, test } from "@playwright/test";
import type { Workspace } from "../../src/types";

test("Bé Lứt renders separated from the 6 worker steps, reports states, and syncs document readiness", async ({ page }, testInfo) => {
  const login = await page.request.post("/api/auth/login", {
    data: { username: "user", password: "123" },
  });
  expect(login.ok()).toBeTruthy();

  const supervisorMessage = "Mình phát hiện 4 ý chưa đủ bằng chứng. Mình đã nhờ Bé Tiêu tìm thêm tài liệu cho các nội dung còn thiếu.";

  // Case 1: Active run with Bé Lứt coordinating & Trao đổi messages (fixture test data)
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    expect(response.ok()).toBeTruthy();
    const workspace: Workspace = await response.json();
    await route.fulfill({
      response,
      json: {
        ...workspace,
        articles: workspace.articles.map((article) =>
          article.id === "a4"
            ? {
                ...article,
                engine: "ai",
                status: "checking",
                stageIndex: 1,
                progress: 70,
                activityId: "fixture-supervisor-run",
                supervisor: {
                  state: "coordinating",
                  llmCalls: 1,
                  maxLlmCalls: 2,
                  autoRevisions: 1,
                  maxAutoRevisions: 3,
                  interventions: 1,
                  lastSummary: supervisorMessage,
                },
                activeActivity: {
                  node: "supervisor",
                  supervisorState: "coordinating",
                  message: "Đang điều phối tìm kiếm bổ sung cho các khẳng định thiếu nguồn.",
                  at: article.updatedAt,
                },
                trace: [
                  ...article.trace,
                  {
                    id: "sup-evt-1",
                    at: article.updatedAt,
                    activityId: "fixture-supervisor-run",
                    node: "supervisor",
                    kind: "handoff",
                    recipient: "research",
                    message: supervisorMessage,
                  },
                ],
              }
            : article,
        ),
      },
    });
  });

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/#articles/a4");

  const workflow = page.getByRole("region", { name: "Tiến độ tạo bài" });
  await expect(workflow).toBeVisible();
  // Bé Lứt must be separated from the 6 sequential worker agents (not step 7).
  await expect(workflow.locator(".agent-steps > li")).toHaveCount(6);
  const supervisorBox = workflow.locator(".agent-supervisor");
  await expect(supervisorBox).toBeVisible();
  await expect(supervisorBox).toContainText("Bé Lứt");
  await expect(supervisorBox).toContainText("Giám sát và điều phối");
  await expect(supervisorBox).toContainText("Đang điều phối");

  // Hovering Bé Lứt shows its tooltip bubble.
  await supervisorBox.hover();
  await expect(page.getByRole("tooltip")).toContainText("Bé Lứt");
  await page.keyboard.press("Escape");

  // Right column Trao đổi shows Bé Lứt's handoff message with @Bé Tiêu.
  const activity = page.getByRole("complementary", { name: "Quá trình làm bài" });
  await expect(activity).toContainText("Bé Lứt");
  await expect(activity).toContainText("@Bé Tiêu");
  await expect(activity).toContainText(supervisorMessage);

  // Kiểm tra and Nguồn tabs remain intact.
  await expect(page.getByRole("tab", { name: /^Kiểm tra/ })).toBeVisible();
  await expect(page.getByRole("tab", { name: /^Nguồn/ })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("supervisor-coordinating.png") });
  await page.unrouteAll({ behavior: "wait" });

  // Case 2: Article in status="review" with mandatory blockers must NOT say "Bản chờ duyệt"
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace: Workspace = await response.json();
    await route.fulfill({
      response,
      json: {
        ...workspace,
        articles: workspace.articles.map((article) =>
          article.id === "a4"
            ? {
                ...article,
                engine: "ai",
                status: "review",
                stageIndex: 3,
                progress: 100,
                approvalReasons: ["Còn khẳng định chưa đủ nguồn, mâu thuẫn hoặc chưa kiểm."],
                supervisor: {
                  state: "escalated",
                  llmCalls: 1,
                  maxLlmCalls: 2,
                  autoRevisions: 2,
                  maxAutoRevisions: 3,
                  interventions: 2,
                  lastSummary: "Còn 2 khẳng định cần biên tập viên xem xét.",
                },
              }
            : article,
        ),
      },
    });
  });

  await page.reload();
  const topline = page.locator(".document-topline");
  await expect(topline).toHaveText("Bản thảo cần xử lý");
  await expect(page.locator(".agent-supervisor")).toContainText("Cần quyết định");
  await page.unrouteAll({ behavior: "wait" });

  // Case 3: Article ready for review (all gates pass, not yet submitted) -> "Bản sẵn sàng duyệt"
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace: Workspace = await response.json();
    await route.fulfill({
      response,
      json: {
        ...workspace,
        articles: workspace.articles.map((article) =>
          article.id === "a4"
            ? {
                ...article,
                engine: "ai",
                status: "review",
                stageIndex: 3,
                progress: 100,
                aiDisclosure: true,
                validationIssues: [],
                approvalReasons: [],
                n5SubmissionId: undefined,
                verification: {
                  ...(article.verification || { id: "v-ok", evidenceHash: "eh", units: [], classifications: [], claims: [] }),
                  complete: true,
                  phase: "complete",
                  contentVersion: article.contentVersion,
                  contentHash: article.contentHash,
                },
                claims: [
                  {
                    id: "c-ok",
                    text: "Khẳng định đã kiểm chứng.",
                    verdict: "supported",
                    checked: true,
                    sourceId: article.sourceIds[0] || "s1",
                    quote: "Trích dẫn nguồn.",
                  },
                ],
                supervisor: {
                  state: "ready",
                  llmCalls: 0,
                  maxLlmCalls: 2,
                  autoRevisions: 0,
                  maxAutoRevisions: 3,
                  interventions: 0,
                  lastSummary: "Bài viết đã đủ điều kiện gửi duyệt.",
                },
              }
            : article,
        ),
      },
    });
  });

  await page.reload();
  await expect(page.locator(".document-topline")).toHaveText("Bản sẵn sàng duyệt");
  await expect(page.locator(".agent-supervisor")).toContainText("Đã rà soát đạt");
  await page.screenshot({ path: testInfo.outputPath("supervisor-ready.png") });
  await page.unrouteAll({ behavior: "wait" });

  // Case 4: After manual edit invalidates reports, Bé Lứt must show "Cần kiểm tra lại", NEVER "Đã rà soát đạt"
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace: Workspace = await response.json();
    await route.fulfill({
      response,
      json: {
        ...workspace,
        articles: workspace.articles.map((article) =>
          article.id === "a4"
            ? {
                ...article,
                engine: "ai",
                status: "review",
                stageIndex: 3,
                progress: 100,
                approvalReasons: ["Chưa có kiểm chứng cho phiên bản hiện tại."],
                supervisor: {
                  state: "stale",
                  llmCalls: 1,
                  maxLlmCalls: 2,
                  autoRevisions: 1,
                  maxAutoRevisions: 3,
                  interventions: 1,
                  lastSummary: "Nội dung hoặc nguồn đã thay đổi; cần kiểm chứng và đánh giá lại trước khi gửi duyệt.",
                },
              }
            : article,
        ),
      },
    });
  });

  await page.reload();
  await expect(page.locator(".document-topline")).toHaveText("Bản thảo cần xử lý");
  await expect(page.locator(".agent-supervisor")).toContainText("Cần kiểm tra lại");
  await expect(page.locator(".agent-supervisor")).not.toContainText("Đã rà soát đạt");
  await page.unrouteAll({ behavior: "wait" });
});
