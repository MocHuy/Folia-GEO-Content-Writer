import { expect, test } from "@playwright/test";
import type { Claim, Workspace } from "../../src/types";

test("claim evidence checks expose reasons and unknown dates without a trust score", async ({ page }) => {
  await page.request.post("/api/auth/login", { data: { username: "user", password: "123" } });
  const claim: Claim = {
    id: "assessment-fixture", text: "Tai nghe mẫu phát nhạc liên tục 8 giờ.", checked: true,
    verdict: "unverifiable", abstainReason: "citation_mismatch", action: "rewrite",
    sourceId: null, quote: "", explanation: "Trích dẫn tại câu chưa khớp đủ bằng chứng.",
    evidenceAssessment: {
      method: "claim-evidence-rubric-v1", metrics: { directSupport: "pass", currency: "unknown", citationBinding: "fail" },
      items: [{ evidenceId: "chunk-fixture", sourceId: "source-fixture", quote: "Phát nhạc 8 giờ.",
        relation: "entails", tier: "B", currency: "unknown", reason: "Nguồn mẫu hỗ trợ thời lượng nhưng chưa ghi ngày xuất bản." }],
    },
  };
  await page.route("**/api/workspace", async (route) => {
    const response = await route.fetch();
    const workspace: Workspace = await response.json();
    await route.fulfill({ response, json: { ...workspace, articles: workspace.articles.map((a) =>
      a.id === "a4" ? { ...a, engine: "ai", status: "review", claims: [claim] } : a) } });
  });
  await page.goto("/#articles/a4");
  await page.getByRole("tab", { name: /Kiểm tra/ }).click();
  await page.getByText("Kiểm tra dẫn chứng", { exact: true }).click();
  const details = page.locator(".evidence-assessment");
  await expect(details).toContainText("Hỗ trợ trực tiếp");
  await expect(details).toContainText("Chưa rõ");
  await expect(details).toContainText("Chưa đạt");
  await expect(details).toContainText("Nguồn mẫu hỗ trợ thời lượng nhưng chưa ghi ngày xuất bản.");
  await expect(details).not.toContainText("/100");
});
