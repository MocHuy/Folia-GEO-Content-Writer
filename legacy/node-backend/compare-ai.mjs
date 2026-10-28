import { writeFileSync, mkdirSync } from "node:fs";

const base = `http://127.0.0.1:${process.env.PORT || 3001}`;
const title = "Cách pha trà thảo mộc tại nhà cho người mới";
const results = [];
const call = async (path, method = "GET", body) => {
  const response = await fetch(base + "/api" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
};
try {
  const health = await call("/health");
  if (!health.ai?.configured)
    throw new Error("Restart server với .env để bật AI trước khi so sánh.");
  for (const model of ["solar-mini4", "solar-pro4"]) {
    const start = Date.now();
    const created = await call("/articles", "POST", {
      title,
      keyword: "trà thảo mộc tại nhà",
      engine: "ai",
      model,
    });
    console.log(`${model}: article ${created.id}`);
    let article,
      previous = "";
    const deadline = Date.now() + 12 * 60_000;
    while (Date.now() < deadline) {
      article = await call(`/articles/${created.id}`);
      if (previous !== article.status) {
        console.log(`${model}: ${article.status}`);
        previous = article.status;
      }
      if (["review", "failed"].includes(article.status)) break;
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
    const result = {
      model,
      articleId: created.id,
      status: article.status,
      wordCount: article.wordCount,
      score: article.score,
      claims: article.claims.length,
      unsupported: article.claims.filter(
        (claim) => claim.verdict !== "supported",
      ).length,
      validationIssues: article.validationIssues || [],
      calls: article.llmCalls?.length || 0,
      tokens:
        article.llmCalls?.reduce((sum, item) => sum + item.totalTokens, 0) || 0,
      elapsedSeconds: Math.round((Date.now() - start) / 1000),
      error: article.lastError || null,
    };
    results.push(result);
    mkdirSync(".local", { recursive: true });
    writeFileSync(
      ".local/ai-comparison.json",
      JSON.stringify(
        {
          at: new Date().toISOString(),
          title,
          note: "Một chủ đề, nguồn mẫu và cùng prompt. Điểm là LLM tự chấm, chưa đủ để kết luận model nào tốt hơn.",
          results,
        },
        null,
        2,
      ),
    );
    console.log(JSON.stringify(result));
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
