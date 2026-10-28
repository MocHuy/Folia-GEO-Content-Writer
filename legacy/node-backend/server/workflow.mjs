import { randomUUID } from "node:crypto";
import { makeClaims, makeContent } from "./seed.mjs";
import { retrieve } from "./agent/retrieval.ts";
import {
  invalidateVerification,
  stampDemoVerification,
  touchContent,
  verificationReasons,
} from "./agent/content.ts";

export const stages = [
  {
    status: "researching",
    progress: 20,
    node: "research",
    message: "Tra cứu kho nguồn mẫu. Trang chứa chỉ dẫn vượt quyền đã bị loại.",
  },
  {
    status: "writing",
    progress: 48,
    node: "writer",
    message:
      "Dùng hướng dẫn brand-voice và geo-outline để dựng bản thảo mẫu theo chủ đề.",
  },
  {
    status: "checking",
    progress: 78,
    node: "fact-check",
    message:
      "Đối chiếu các trích đoạn với tài liệu mẫu; kiểm tra từ cấm và nhãn AI.",
  },
  {
    status: "review",
    progress: 100,
    node: "approval",
    message:
      "Bản demo hoàn tất. Dừng chờ người biên tập duyệt trước khi đưa lên trang thử nghiệm local.",
  },
];

export function log(article, node, message, kind = "info") {
  article.trace.push({
    id: randomUUID(),
    at: new Date().toISOString(),
    node,
    message,
    kind,
  });
}

export function canApprove(article) {
  const reasons = [];
  if (article.status !== "review")
    reasons.push("Bài chưa ở trạng thái chờ duyệt.");
  if (!article.aiDisclosure) reasons.push("Thiếu nhãn nội dung có AI hỗ trợ.");
  if (!article.content.length) reasons.push("Bài chưa có nội dung.");
  if (article.engine === "ai" && article.validationIssues?.length)
    reasons.push(...article.validationIssues);
  reasons.push(...verificationReasons(article));
  return reasons;
}

export function startWorkflow(article, brand) {
  article.status = "researching";
  article.progress = 2;
  article.stageIndex = -1;
  article.score = null;
  article.claims = [];
  article.validationIssues = [];
  article.review = null;
  article.llmCalls = [];
  article.runCallCount = 0;
  article.revisionCount = 0;
  article.lastError = null;
  article.evidenceSources = [];
  article.researchResult = null;
  invalidateVerification(article);
  touchContent(article);
  article.brandSnapshot = structuredClone(brand);
  article.updatedAt = new Date().toISOString();
  log(
    article,
    "start",
    article.engine === "ai"
      ? `Bắt đầu workflow AI thật với ${article.model}.`
      : "Bắt đầu workflow mô phỏng, không gọi LLM hoặc dịch vụ bên ngoài.",
  );
}

export function advanceWorkflow(article, sources) {
  const index = (article.stageIndex ?? -1) + 1;
  const stage = stages[index];
  if (!stage) return;
  article.stageIndex = index;
  article.status = stage.status;
  article.progress = stage.progress;
  article.updatedAt = new Date().toISOString();
  if (stage.node === "research") {
    const result = retrieve(sources, `${article.title} ${article.keyword || ""}`, {
      brand: article.brandSnapshot,
      topK: 16,
      maxSources: 4,
    });
    article.researchResult = result;
    article.evidenceSources = result.sources;
    article.sourceIds = result.sources.map((source) => source.id);
    log(article, "kb-search", `Truy hồi từ khóa theo chủ đề: ${result.sources.length} nguồn / ${result.chunks.length} đoạn. Loại ${result.excludedChunks} đoạn có dấu hiệu chỉ dẫn; không dùng nhãn đáp án.`);
  }
  if (stage.node === "writer") {
    article.content = makeContent(article.title, article.keyword, article.sourceIds);
    article.excerpt = article.content[0].paragraphs[0];
    article.claims = makeClaims(false, article.sourceIds, article.evidenceSources);
    for (const claim of article.claims) {
      const citation = `[${article.sourceIds.indexOf(claim.sourceId) + 1}]`;
      const sectionIndex = claim.id === "c1" || claim.id === "c2" ? 2 : claim.id === "c3" ? 1 : 3;
      article.content[sectionIndex].paragraphs.push(`${claim.text} ${citation}`);
    }
    article.wordCount = article.content.reduce(
      (n, section) => n + [...section.paragraphs, ...section.list || [], ...(section.table || []).flat()].join(" ").split(/\s+/).length,
      0,
    );
    touchContent(article);
  }
  if (stage.node === "fact-check") {
    article.claims = (article.claims || []).map((claim) => ({ ...claim, checked: true }));
    article.score = 92;
    article.aiDisclosure = true;
    stampDemoVerification(article);
  }
  log(
    article,
    stage.node,
    stage.message,
    stage.node === "approval" ? "approval" : "info",
  );
}
