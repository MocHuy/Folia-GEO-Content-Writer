import { createServer } from "node:http";
import { randomUUID } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { resolve, extname, sep } from "node:path";
import { openStore } from "./store.mjs";
import { advanceAiWorkflow, ensureDraft, wordCount } from "./ai-workflow.mjs";
import { probeAi } from "./ai-client.mjs";
import { prepareCorpus, retrieve } from "./agent/retrieval.ts";
import {
  approvalCurrent,
  approveCurrentVersion,
  invalidateVerification,
  touchContent,
} from "./agent/content.ts";
import {
  advanceWorkflow,
  canApprove,
  log,
  startWorkflow,
} from "./workflow.mjs";

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}
const active = new Set(["researching", "writing", "checking"]);
const escape = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        char
      ],
  );
const text = (value, label, min = 1, max = 200) => {
  if (
    typeof value !== "string" ||
    value.trim().length < min ||
    value.trim().length > max
  )
    throw new HttpError(400, `${label} cần từ ${min} đến ${max} ký tự.`);
  return value.trim();
};
async function bodyOf(req) {
  let size = 0;
  const buffers = [];
  for await (const chunk of req) {
    size += chunk.length;
    if (size > 64 * 1024) throw new HttpError(413, "Nội dung yêu cầu quá lớn.");
    buffers.push(chunk);
  }
  try {
    return JSON.parse(Buffer.concat(buffers).toString("utf8") || "{}");
  } catch {
    throw new HttpError(400, "Dữ liệu JSON không hợp lệ.");
  }
}
function json(res, status, data) {
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
  });
  res.end(JSON.stringify(data));
}

function disclosure(article) {
  return article.engine === "ai"
    ? `Nội dung có AI hỗ trợ, viết và kiểm tra bằng ${article.model}. Nguồn là tài liệu nội bộ mẫu.`
    : "Nội dung có AI hỗ trợ. Bài dựng từ dữ liệu mẫu, chưa gọi LLM.";
}

function revokeStalePublication(article) {
  if (article.status !== "published" || approvalCurrent(article)) return false;
  article.status = "review";
  article.approval = null;
  article.approvedAt = null;
  log(article, "approval-invalidated", "Nội dung hoặc snapshot nguồn đã đổi sau khi duyệt. Bài quay lại hàng chờ kiểm tra.", "warning");
  return true;
}

export function markdownOf(article) {
  return `# ${article.title}\n\n${article.content.map((section) => `## ${section.heading}\n\n${section.paragraphs.join("\n\n")}${section.list ? "\n\n" + section.list.map((item) => `- ${item}`).join("\n") : ""}${section.table ? "\n\n" + section.table.map((row, index) => `| ${row.join(" | ")} |${index === 0 ? "\n| --- | --- |" : ""}`).join("\n") : ""}`).join("\n\n")}\n\n---\n${disclosure(article)}\n`;
}

function visibilityMeasurement(state) {
  // Deliberately small, transparent retrieval experiment. No fabricated engine responses.
  const prompts = [
    "cách pha trà thảo mộc",
    "chọn trà thảo mộc",
    "bảo quản trà thảo mộc",
    "dụng cụ pha trà",
    "trà hoa cúc",
    "quà tặng trà",
    "trà tại nhà",
    "trà pha tại nhà",
  ];
  const published = state.articles.filter(
    (article) => article.status === "published",
  );
  const normalize = (value) =>
    value
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  const rows = prompts.map((prompt, index) => {
    const words = normalize(prompt).split(" ");
    const matches = published.filter((article) => {
      const keyword = new Set(normalize(article.keyword).split(/\s+/));
      return (
        words.filter((word) => keyword.has(word)).length / words.length >= 0.7
      );
    });
    return {
      id: `p${index + 1}`,
      prompt,
      before: 0,
      after: matches.length ? 3 : 0,
      citations: matches.length ? [matches[0].id] : [],
    };
  });
  const total = prompts.length * 3;
  const after = rows.reduce((sum, row) => sum + row.after, 0);
  const measurement = {
    id: randomUUID(),
    at: new Date().toISOString(),
    mode: "retrieval-simulation",
    total,
    repeats: 3,
    before: 0,
    after,
    rate: Math.round((after / total) * 100),
    rows,
    publishedCount: published.length,
  };
  state.measurements.unshift(measurement);
  return measurement;
}

export function createApp({
  dataFile = ".local/workspace.json",
  tickMs = 1100,
  serveStatic = true,
  aiClient = null,
} = {}) {
  const store = openStore(dataFile);
  const { state, save } = store;
  const inFlight = new Set();
  const aiMetadata = () => ({
    configured: !!aiClient,
    provider: aiClient?.provider || null,
    model: aiClient?.model || null,
    models: aiClient ? ["solar-mini4", "solar-pro4"] : [],
  });
  const timer = setInterval(() => {
    try {
      let changed = false;
      for (const article of state.articles) {
        if (!active.has(article.status)) continue;
        if (article.engine === "ai") {
          if (!aiClient || inFlight.size >= 1) continue;
          inFlight.add(article.id);
          advanceAiWorkflow(article, state, aiClient)
            .then(save)
            .catch((error) => {
              article.status = "failed";
              article.lastError = error.message;
              article.updatedAt = new Date().toISOString();
              log(article, "error", error.message, "warning");
              save();
            })
            .finally(() => inFlight.delete(article.id));
          continue;
        }
        advanceWorkflow(article, state.sources);
        changed = true;
      }
      if (changed) save();
    } catch (error) {
      console.error("Không lưu được workflow:", error.message);
    }
  }, tickMs);
  timer.unref();

  const server = createServer(async (req, res) => {
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Referrer-Policy", "same-origin");
    try {
      const url = new URL(req.url, "http://localhost");
      const path = url.pathname;
      if (["POST", "PUT", "PATCH", "DELETE"].includes(req.method)) {
        const origin = req.headers.origin;
        const host = req.headers.host;
        if (origin) {
          const parsed = new URL(origin);
          if (
            !["127.0.0.1", "localhost"].includes(parsed.hostname) ||
            !["5173", "3001", String(server.address()?.port)].includes(
              parsed.port,
            )
          )
            throw new HttpError(403, "Nguồn gửi yêu cầu không được phép.");
        }
        if (host && !/^(localhost|127\.0\.0\.1)(:\d+)?$/.test(host))
          throw new HttpError(403, "Demo chỉ nhận yêu cầu từ localhost.");
      }
      if (path === "/api/health" && req.method === "GET")
        return json(res, 200, {
          ok: true,
          mode: aiClient ? "ai-enabled" : "demo",
          provider: aiClient?.provider || "local-fixtures",
          ai: aiMetadata(),
        });
      if (path === "/api/workspace" && req.method === "GET")
        {
          let changed = false;
          for (const article of state.articles) {
            changed = revokeStalePublication(article) || changed;
          }
          if (changed) save();
          return json(res, 200, {
            ...state,
            articles: state.articles.map((article) => ({
              ...article,
              approvalCurrent: approvalCurrent(article),
              approvalReasons: article.status === "published" && approvalCurrent(article) ? [] : canApprove(article),
            })),
            mode: aiClient ? "ai-enabled" : "demo",
            ai: aiMetadata(),
          });
        }
      if (path === "/api/ai/test" && req.method === "POST") {
        if (!aiClient)
          throw new HttpError(
            503,
            "Chưa cấu hình AI. Thêm UPSTAGE_API_KEY vào .env và restart.",
          );
        return json(res, 200, await probeAi(aiClient));
      }
      if (path === "/api/brand" && req.method === "PUT") {
        const input = await bodyOf(req);
        const brand = {
          ...state.brand,
          name: text(input.name, "Tên thương hiệu", 2, 80),
          tagline: text(input.tagline, "Tagline", 1, 160),
          description: text(input.description, "Giới thiệu", 10, 2000),
          audience: text(input.audience, "Khách hàng", 5, 1000),
          voice: text(input.voice, "Giọng thương hiệu", 5, 1000),
          forbidden: text(input.forbidden, "Từ cấm", 1, 500),
        };
        state.brand = brand;
        state.sources = prepareCorpus(state.sources, brand);
        for (const article of state.articles) {
          if (!article.verification && article.status !== "published") continue;
          invalidateVerification(article);
          if (article.status === "published") article.status = "review";
          article.claims = (article.claims || []).map((claim) => ({
            ...claim, verdict: "unverifiable", checked: false,
            sourceId: null, quote: "", evidenceIds: [], evidence: [],
          }));
          log(article, "brand-change", "Brand kit đã đổi; kiểm chứng và quyết định duyệt cũ mất hiệu lực.", "warning");
        }
        save();
        return json(res, 200, brand);
      }
      if (path === "/api/articles" && req.method === "POST") {
        const input = await bodyOf(req);
        const title = text(input.title, "Chủ đề", 8, 180);
        const keyword = text(input.keyword || title, "Từ khóa", 2, 120);
        const engine = input.engine || (aiClient ? "ai" : "demo");
        if (!["ai", "demo"].includes(engine))
          throw new HttpError(400, "Chế độ chạy không hợp lệ.");
        if (engine === "ai" && !aiClient)
          throw new HttpError(503, "Chưa cấu hình Upstage API.");
        const model = input.model || aiClient?.model || null;
        if (engine === "ai" && !["solar-mini4", "solar-pro4"].includes(model))
          throw new HttpError(400, "Model chưa được hỗ trợ.");
        const intent = input.intent || "informational";
        if (
          ![
            "informational",
            "commercial",
            "navigational",
            "transactional",
          ].includes(intent)
        )
          throw new HttpError(400, "Intent không hợp lệ.");
        if (
          state.articles.filter((article) => active.has(article.status))
            .length >= 5
        )
          throw new HttpError(
            409,
            "Đã có 5 bài đang xử lý. Vui lòng chờ một bài hoàn tất.",
          );
        const article = {
          engine,
          model,
          id: randomUUID(),
          title,
          keyword,
          intent,
          status: "draft",
          score: null,
          content: [],
          excerpt: "",
          wordCount: 0,
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
          author: "Bạn",
          aiDisclosure: true,
          progress: 0,
          sourceIds: [],
          claims: [],
          trace: [],
          contentVersion: 0,
        };
        touchContent(article);
        state.articles.unshift(article);
        if (input.run !== false) startWorkflow(article, state.brand);
        else log(article, "draft", "Người dùng lưu ý tưởng vào workspace.");
        save();
        return json(res, 201, article);
      }
      const match = path.match(
        /^\/api\/articles\/([^/]+)(?:\/(run|edit|recheck|approve|reject|export))?$/,
      );
      if (match) {
        const article = state.articles.find((item) => item.id === match[1]);
        if (!article) throw new HttpError(404, "Không tìm thấy bài viết.");
        const action = match[2];
        if (req.method === "GET" && !action) {
          if (revokeStalePublication(article)) save();
          return json(res, 200, {
            ...article,
            approvalReasons: canApprove(article),
            approvalCurrent: approvalCurrent(article),
          });
        }
        if (req.method === "GET" && action === "export") {
          res.writeHead(200, {
            "Content-Type": "text/markdown; charset=utf-8",
            "Content-Disposition": `attachment; filename="folio-${article.id}.md"`,
          });
          return res.end(markdownOf(article));
        }
        if (req.method === "POST") {
          if (action === "run") {
            if (article.engine === "ai" && !aiClient)
              throw new HttpError(
                503,
                "Cần cấu hình Upstage API để chạy lại bài AI.",
              );
            if (active.has(article.status) || article.status === "published")
              throw new HttpError(
                409,
                "Không thể chạy lại bài đang xử lý hoặc đã xuất bản.",
              );
            startWorkflow(article, state.brand);
          } else if (action === "edit") {
            if (!aiClient || article.engine !== "ai")
              throw new HttpError(
                409,
                "Cần AI đã cấu hình để kiểm tra bản sửa.",
              );
            if (active.has(article.status) || article.status === "published")
              throw new HttpError(409, "Không sửa bài đang chạy hoặc đã đăng.");
            const input = await bodyOf(req);
            try {
              input.content = input.content.map((section) => ({
                ...section,
                list: section.list ?? [],
                table: section.table ?? [],
              }));
              ensureDraft({
                excerpt: input.excerpt === undefined ? article.excerpt : text(input.excerpt, "Mở bài", 1, 1200),
                sections: input.content,
              });
            } catch {
              throw new HttpError(400, "Cấu trúc bản thảo không hợp lệ.");
            }
            article.versions ||= [];
            article.versions.push({
              at: new Date().toISOString(),
              title: article.title,
              excerpt: article.excerpt,
              content: structuredClone(article.content),
              claims: structuredClone(article.claims),
              contentHash: article.contentHash,
              contentVersion: article.contentVersion,
              verification: structuredClone(article.verification || null),
              approval: structuredClone(article.approval || null),
            });
            if (input.title !== undefined)
              article.title = text(input.title, "Tiêu đề", 8, 180);
            if (input.excerpt !== undefined)
              article.excerpt = text(input.excerpt, "Mở bài", 1, 1200);
            article.content = input.content;
            touchContent(article);
            invalidateVerification(article);
            article.wordCount = wordCount(input.content);
            article.stageIndex = 1;
            article.status = "checking";
            article.progress = 65;
            article.claims = [];
            article.score = null;
            article.review = null;
            article.validationIssues = [];
            article.revisionCount = 1;
            article.runCallCount = 0;
            article.lastError = null;
            article.updatedAt = new Date().toISOString();
            log(
              article,
              "edit",
              "Người biên tập lưu bản sửa. Đã giữ phiên bản trước và yêu cầu kiểm chứng lại.",
              "approval",
            );
          } else if (action === "recheck") {
            if (!aiClient || article.engine !== "ai")
              throw new HttpError(
                409,
                "Chỉ kiểm tra lại bài dùng AI khi đã cấu hình API.",
              );
            if (
              active.has(article.status) ||
              article.status === "published" ||
              !article.content.length ||
              !article.evidenceSources?.length
            )
              throw new HttpError(409, "Bài hiện chưa thể kiểm tra lại.");
            article.stageIndex = 1;
            article.status = "checking";
            article.progress = 65;
            article.revisionCount = 1;
            article.runCallCount = 0;
            article.lastError = null;
            article.updatedAt = new Date().toISOString();
            const research = retrieve(state.sources, `${article.title} ${article.keyword || ""}`, {
              brand: state.brand, topK: 16, maxSources: 4,
            });
            article.brandSnapshot = structuredClone(state.brand);
            article.researchResult = research;
            article.evidenceSources = research.sources;
            article.sourceIds = research.sources.map((source) => source.id);
            article.claims = [];
            article.score = null;
            article.review = null;
            article.validationIssues = [];
            invalidateVerification(article);
            touchContent(article);
            log(
              article,
              "recheck",
              "Người biên tập yêu cầu Fact-checker kiểm lại bản hiện tại, giữ nguyên nội dung.",
            );
          } else if (action === "approve") {
            if (article.status === "published" && approvalCurrent(article)) return json(res, 200, article);
            if (revokeStalePublication(article)) save();
            const reasons = canApprove(article);
            if (reasons.length) throw new HttpError(409, reasons.join(" "));
            approveCurrentVersion(article);
            article.status = "published";
            article.updatedAt = article.approvedAt;
            log(
              article,
              "publish-local",
              "Người biên tập duyệt. Bài được hiển thị trên trang thử nghiệm local; không gọi WordPress.",
              "approval",
            );
          } else if (action === "reject") {
            if (article.status !== "review")
              throw new HttpError(
                409,
                "Chỉ có thể trả lại bài đang chờ duyệt.",
              );
            const input = await bodyOf(req);
            const reason = text(input.reason, "Lý do trả lại", 5, 1000);
            article.status = "rejected";
            article.updatedAt = new Date().toISOString();
            log(
              article,
              "review",
              `Người biên tập yêu cầu sửa: ${reason}`,
              "warning",
            );
          } else throw new HttpError(404, "Hành động không tồn tại.");
          save();
          return json(res, 200, article);
        }
      }
      if (path === "/api/visibility" && req.method === "POST") {
        const measurement = visibilityMeasurement(state);
        save();
        return json(res, 201, measurement);
      }
      const sourceMatch = path.match(/^\/api\/sources\/([^/]+)$/);
      if (sourceMatch && req.method === "GET") {
        const source = state.sources.find((item) => item.id === sourceMatch[1]);
        if (!source) throw new HttpError(404, "Không tìm thấy nguồn.");
        return json(res, 200, source);
      }
      const previewMatch = path.match(/^\/preview\/([^/]+)$/);
      if (previewMatch && req.method === "GET") {
        const article = state.articles.find(
          (item) => item.id === previewMatch[1] && item.status === "published" && approvalCurrent(item),
        );
        if (!article)
          throw new HttpError(404, "Bài chưa được duyệt hoặc không tồn tại.");
        res.writeHead(200, {
          "Content-Type": "text/html; charset=utf-8",
          "X-Robots-Tag": "noindex, nofollow",
          "Content-Security-Policy":
            "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
        });
        return res.end(
          `<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>${escape(article.title)} — Folio</title><style>body{font:17px/1.8 Georgia,serif;color:#292e28;background:#f8f7f2;margin:0}main{max-width:720px;margin:auto;padding:64px 24px}header{font:12px/1.5 system-ui;letter-spacing:2px;border-bottom:1px solid #ccc;padding-bottom:24px}h1{font-size:44px;line-height:1.2}h2{font-size:25px;margin-top:40px}aside{padding:20px;background:#efede5;font:13px/1.7 system-ui}table{border-collapse:collapse;width:100%;font-size:15px}td{border-bottom:1px solid #ddd;padding:10px}a{color:inherit}</style><main><header>FOLIO / ${escape(state.brand.name.toUpperCase())} / TRANG THỬ NGHIỆM LOCAL</header><h1>${escape(article.title)}</h1><aside>${escape(disclosure(article))} Đã được người duyệt. Thương hiệu và sản phẩm là hư cấu; không dùng làm nguồn tham khảo thực tế.</aside>${article.content.map((section) => `<h2>${escape(section.heading)}</h2>${section.paragraphs.map((paragraph) => `<p>${escape(paragraph)}</p>`).join("")}${section.list ? `<ul>${section.list.map((item) => `<li>${escape(item)}</li>`).join("")}</ul>` : ""}${section.table ? `<table>${section.table.map((row) => `<tr>${row.map((cell) => `<td>${escape(cell)}</td>`).join("")}</tr>`).join("")}</table>` : ""}`).join("")}<h2>Tài liệu mẫu</h2><ol>${article.sourceIds.map((id) => `<li>${escape(state.sources.find((source) => source.id === id)?.title || id)}</li>`).join("")}</ol></main></html>`,
        );
      }
      if (path.startsWith("/api/") || path.startsWith("/preview/"))
        throw new HttpError(404, "Không tìm thấy đường dẫn.");
      if (!["GET", "HEAD"].includes(req.method))
        throw new HttpError(405, "Phương thức không được hỗ trợ.");
      const root = resolve("dist");
      const requested = resolve(root, `.${decodeURIComponent(path)}`);
      if (!requested.startsWith(root + sep) && requested !== root)
        throw new HttpError(403, "Đường dẫn không hợp lệ.");
      const file =
        serveStatic && existsSync(requested) && extname(requested)
          ? requested
          : resolve(root, "index.html");
      if (!serveStatic || !existsSync(file))
        throw new HttpError(
          404,
          "Chạy npm run dev hoặc npm run build trước khi mở ứng dụng.",
        );
      const types = {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".svg": "image/svg+xml",
        ".woff2": "font/woff2",
        ".woff": "font/woff",
        ".json": "application/json",
      };
      res.writeHead(200, {
        "Content-Type": types[extname(file)] || "application/octet-stream",
      });
      res.end(req.method === "HEAD" ? undefined : readFileSync(file));
    } catch (error) {
      if (!res.headersSent)
        json(res, error.status || 500, {
          error: error.status
            ? error.message
            : "Có lỗi khi xử lý. Vui lòng thử lại.",
        });
      if (!error.status) console.error(error);
    }
  });
  server.on("close", () => clearInterval(timer));
  return { server, store };
}
