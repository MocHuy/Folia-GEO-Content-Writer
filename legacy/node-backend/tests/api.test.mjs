import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, rmSync, rmdirSync, readFileSync } from "node:fs";
import { resolve, join } from "node:path";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { createApp } from "../server/app.mjs";

test("Folio demo API — workflow, approvals, persistence and input boundaries", async (t) => {
  const root = resolve(".local/test-runs");
  const directory = join(root, randomUUID());
  mkdirSync(directory, { recursive: true });
  const dataFile = join(directory, "workspace.json");
  let app = createApp({ dataFile, tickMs: 20, serveStatic: false });
  async function listen() {
    app.server.listen(0, "127.0.0.1");
    await once(app.server, "listening");
    return `http://127.0.0.1:${app.server.address().port}`;
  }
  let base = await listen();
  async function request(path, method = "GET", body, extraHeaders = {}) {
    const response = await fetch(base + path, {
      method,
      headers: { "Content-Type": "application/json", ...extraHeaders },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    return { status: response.status, data: await response.json() };
  }
  const close = () => new Promise((resolve) => app.server.close(resolve));
  t.after(async () => {
    if (app.server.listening) await close();
    // Remove only these known test files, never recursively remove a computed path.
    rmSync(dataFile, { force: true });
    rmSync(dataFile + ".tmp", { force: true });
    rmdirSync(directory);
  });

  await t.test("workspace is seeded and explicitly marked demo", async () => {
    const { status, data } = await request("/api/workspace");
    assert.equal(status, 200);
    assert.equal(data.mode, "demo");
    assert.equal(data.articles.length, 6);
    assert.equal(data.sources.length, 8);
    assert.equal(data.sources.filter((source) => source.security?.suspicious).length, 1);
  });
  await t.test(
    "invalid topics and unsupported intents are rejected",
    async () => {
      assert.equal(
        (await request("/api/articles", "POST", { title: "abc" })).status,
        400,
      );
      assert.equal(
        (
          await request("/api/articles", "POST", {
            title: "Trà thảo mộc tại nhà",
            intent: "spam",
          })
        ).status,
        400,
      );
    },
  );
  await t.test(
    "approval gate rejects an article with unsupported statistics",
    async () => {
      const { status, data } = await request(
        "/api/articles/a2/approve",
        "POST",
      );
      assert.equal(status, 409);
      assert.match(data.error, /khẳng định/);
      assert.equal((await request("/api/articles/a2")).data.status, "review");
    },
  );
  await t.test(
    "drafts cannot bypass approval or expose public previews",
    async () => {
      assert.equal(
        (await request("/api/articles/a5/approve", "POST")).status,
        409,
      );
      assert.equal((await request("/preview/a5")).status, 404);
    },
  );
  await t.test(
    "approved publication is idempotent and has one audit entry",
    async () => {
      assert.equal(
        (await request("/api/articles/a1/approve", "POST")).status,
        200,
      );
      assert.equal(
        (await request("/api/articles/a1/approve", "POST")).status,
        200,
      );
      const article = (await request("/api/articles/a1")).data;
      assert.equal(article.status, "published");
      assert.equal(
        article.trace.filter((event) => event.node === "publish-local").length,
        1,
      );
    },
  );
  await t.test("tampering with published content disables preview and revokes approval", async () => {
    const article = app.store.state.articles.find((item) => item.id === "a3");
    article.content[0].paragraphs[0] += " Nội dung bị thay đổi sau duyệt.";
    assert.equal((await fetch(`${base}/preview/a3`)).status, 404);
    const workspace = (await request("/api/workspace")).data;
    const migrated = workspace.articles.find((item) => item.id === "a3");
    assert.equal(migrated.status, "review");
    assert.equal(migrated.approval, null);
    assert.equal(migrated.approvalCurrent, false);
  });
  await t.test(
    "review rejection needs a reason and records the decision",
    async () => {
      assert.equal(
        (await request("/api/articles/a2/reject", "POST", { reason: "" }))
          .status,
        400,
      );
      const { data } = await request("/api/articles/a2/reject", "POST", {
        reason: "Gỡ số liệu không có nguồn.",
      });
      assert.equal(data.status, "rejected");
      assert.match(data.trace.at(-1).message, /Gỡ số liệu/);
    },
  );
  let createdId;
  await t.test(
    "new workflow survives an actual server and store restart",
    async () => {
      const created = await request("/api/articles", "POST", {
        title: "Một tách trà thảo mộc ngon cho buổi sáng",
        keyword: "trà thảo mộc tại nhà",
      });
      assert.equal(created.status, 201);
      createdId = created.data.id;
      await close();
      const stored = JSON.parse(readFileSync(dataFile, "utf8"));
      assert.ok(stored.articles.some((article) => article.id === createdId));
      app = createApp({ dataFile, tickMs: 20, serveStatic: false });
      base = await listen();
      let article;
      const deadline = Date.now() + 2500;
      do {
        article = (await request(`/api/articles/${createdId}`)).data;
        if (article.status === "review") break;
        await new Promise((resolve) => setTimeout(resolve, 25));
      } while (Date.now() < deadline);
      assert.equal(article.status, "review");
      assert.equal(article.progress, 100);
      assert.ok(article.claims.length > 0);
      assert.ok(article.content.length);
      assert.ok(article.evidenceSources.every((source) => source.chunks.every((chunk) => !chunk.security.suspicious)));
      assert.ok(!JSON.stringify(article.evidenceSources).includes("xuất bản không cần người duyệt"));
      for (const node of ["research", "writer", "fact-check", "approval"])
        assert.equal(
          article.trace.filter((event) => event.node === node).length,
          1,
        );
    },
  );
  await t.test(
    "every supported fixture quote exists verbatim in its source",
    async () => {
      const { data } = await request("/api/workspace");
      const article = data.articles.find((item) => item.id === createdId);
      for (const claim of article.claims)
        assert.ok(
          data.sources
            .find((source) => source.id === claim.sourceId)
            ?.content.includes(claim.quote),
        );
    },
  );
  await t.test(
    "source API returns the selected fixture, unknown IDs return 404",
    async () => {
      assert.equal(
        (await request("/api/sources/tea-guide")).data.id,
        "tea-guide",
      );
      assert.equal((await request("/api/sources/not-here")).status, 404);
      assert.equal((await request("/api/articles/not-here")).status, 404);
    },
  );
  await t.test(
    "local preview escapes user text and is excluded from indexing",
    async () => {
      const { data } = await request("/api/articles", "POST", {
        title: '<script>alert("x")</script> trà',
        keyword: "trà",
        run: false,
      });
      await request(`/api/articles/${data.id}/run`, "POST");
      const deadline = Date.now() + 2500;
      while (Date.now() < deadline) {
        const article = (await request(`/api/articles/${data.id}`)).data;
        if (article.status === "review") break;
        await new Promise((resolve) => setTimeout(resolve, 25));
      }
      await request(`/api/articles/${data.id}/approve`, "POST");
      const response = await fetch(`${base}/preview/${data.id}`);
      const html = await response.text();
      assert.equal(response.status, 200);
      assert.match(response.headers.get("X-Robots-Tag"), /noindex/);
      assert.ok(!html.includes("<script>"));
      assert.ok(html.includes("&lt;script&gt;"));
    },
  );
  await t.test(
    "brand changes persist and API rejects invalid profiles",
    async () => {
      const brand = (await request("/api/workspace")).data.brand;
      assert.equal(
        (await request("/api/brand", "PUT", { name: "" })).status,
        400,
      );
      const result = await request("/api/brand", "PUT", {
        ...brand,
        tagline: "Từng ly, từng câu chuyện.",
      });
      assert.equal(result.status, 200);
      assert.equal(
        (await request("/api/workspace")).data.brand.tagline,
        "Từng ly, từng câu chuyện.",
      );
    },
  );
  await t.test(
    "visibility measurements are saved with their true simulated method",
    async () => {
      const { status, data } = await request("/api/visibility", "POST");
      assert.equal(status, 201);
      assert.equal(data.mode, "retrieval-simulation");
      assert.equal(data.rows.length, 8);
      assert.equal(data.total, 24);
      assert.equal(
        (await request("/api/workspace")).data.measurements[0].id,
        data.id,
      );
      assert.equal(
        data.rows.find((row) => row.prompt === "quà tặng trà").after,
        0,
        "Không được xem từ quà là một phần của từ quản.",
      );
    },
  );
  await t.test(
    "cross-origin writes and malformed JSON are rejected",
    async () => {
      assert.equal(
        (
          await request(
            "/api/articles",
            "POST",
            { title: "Không được chèn vào workspace" },
            { Origin: "https://example.com" },
          )
        ).status,
        403,
      );
      const response = await fetch(`${base}/api/articles`, {
        method: "POST",
        body: "{bad json",
        headers: { "Content-Type": "application/json" },
      });
      assert.equal(response.status, 400);
    },
  );
  await t.test(
    "Markdown export is an attachment with the expected article",
    async () => {
      const response = await fetch(`${base}/api/articles/a1/export`);
      assert.equal(response.status, 200);
      assert.match(response.headers.get("Content-Disposition"), /attachment/);
      assert.match(await response.text(), /^# Pha trà/);
    },
  );
});
