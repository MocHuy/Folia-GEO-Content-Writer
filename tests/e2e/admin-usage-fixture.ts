import type { Page } from "@playwright/test";
import { expect } from "@playwright/test";
import type { Call, Counts } from "../../src/features/admin/usageFormat";

const toAt = "2026-12-06T17:44:18+07:00";
const modelA = "Model giả lập A", modelB = "Model giả lập B";
const calls: Call[] = Array.from({ length: 55 }, (_, i) => {
  const blocked = i === 2, error = i % 9 === 0;
  // Keep the most recent hour error-only to distinguish missing token data from zero usage.
  const minutesAgo = i === 1 ? 45 : i * 21 + i % 5 * 4;
  return {
    id: `stub-${i}`, at: new Date(Date.parse(toAt) - minutesAgo * 60_000).toISOString(),
    provider: "Nhà cung cấp giả lập", model: i % 3 ? modelA : modelB, operation: ["editor", "writer", "research_outline"][i % 3],
    status: blocked ? "blocked" : error ? "error" : "success",
    errorCode: blocked ? "context_length_exceeded" : error ? "provider_http" : null,
    httpStatus: blocked ? null : error ? 429 : 200, requestCount: blocked ? 0 : error ? 2 : 1,
    inputTokens: blocked || error ? null : 650 + i * 17, outputTokens: blocked || error ? null : 180 + i * 8,
    totalTokens: blocked || error ? null : 830 + i * 25, latencyMs: 250 + (i * 117) % 2100,
  };
});

function aggregate(rows: Call[]): Counts {
  const sum = (key: "inputTokens" | "outputTokens" | "totalTokens") => rows.some((row) => row[key] !== null)
    ? rows.reduce((total, row) => total + (row[key] ?? 0), 0) : null;
  return {
    calls: rows.filter((row) => row.requestCount).length, requests: rows.reduce((total, row) => total + row.requestCount, 0),
    errors: rows.filter((row) => row.status === "error").length, blocked: rows.filter((row) => row.status === "blocked").length,
    missingUsage: rows.filter((row) => row.requestCount && row.totalTokens === null).length,
    inputTokens: sum("inputTokens"), outputTokens: sum("outputTokens"), totalTokens: sum("totalTokens"),
  };
}

const localHour = (at: string) => (new Date(at).getUTCHours() + 7) % 24;
const localIso = (at: string) => new Date(Date.parse(at) + 7 * 3_600_000).toISOString().slice(0, -1) + "+07:00";
const wholeHour = (at: string) => `${localIso(at).slice(0, 13)}:00:00+07:00`;
const wholeDay = (at: string) => `${localIso(at).slice(0, 10)}T00:00:00+07:00`;

export async function mockUsage(page: Page) {
  await page.context().route("**/*", (route) => new URL(route.request().url()).hostname === "127.0.0.1"
    ? route.continue() : route.abort());
  await page.route("**/api/admin/usage?**", (route) => {
    const query = new URL(route.request().url()).searchParams;
    const range = query.get("range");
    expect(query.get("tz")).toBe("420");
    expect(query.has("status")).toBe(false);
    const rows = range === "30d" ? [] : calls;
    const hourly = range === "24h";
    const anchor = hourly ? wholeHour : wholeDay;
    const slots = hourly ? 25 : range === "7d" ? 8 : 31;
    const byTime = Array.from({ length: slots }, (_, i) => {
      const at = anchor(new Date(Date.parse(toAt) - (slots - 1 - i) * (hourly ? 1 : 24) * 3_600_000).toISOString());
      return { at, ...aggregate(rows.filter((row) => anchor(row.at) === at)) };
    });
    return route.fulfill({ json: {
      range, toAt, bucketHours: hourly ? 1 : 24, byTime,
      summary: { ...aggregate(rows), medianLatencyMs: rows.length ? 1240 : null, p95LatencyMs: rows.length ? 2180 : null },
      byHourOfDay: Array.from({ length: 24 }, (_, hour) => ({ hour, ...aggregate(rows.filter((row) => localHour(row.at) === hour)) })),
      byModel: [...new Set(rows.map((row) => row.model))].map((model) => ({
        model, provider: rows[0].provider, ...aggregate(rows.filter((row) => row.model === model)),
      })),
      byOperation: [...new Set(rows.map((row) => row.operation))].map((operation) => ({
        operation, ...aggregate(rows.filter((row) => row.operation === operation)),
      })),
      recent: rows.slice(0, 8),
    } });
  });
  await page.route("**/api/admin/usage/calls?**", (route) => {
    const query = new URL(route.request().url()).searchParams;
    const status = query.get("status"), term = (query.get("q") ?? "").toLowerCase();
    expect(query.get("tz")).toBe("420");
    const rows = query.get("range") === "30d" ? [] : calls.filter((row) => (status === "all" || status === row.status) &&
      [row.operation, row.model, row.errorCode].some((field) => field?.toLowerCase().includes(term)));
    const start = query.get("before") === "fixture-next" ? 50 : 0;
    return route.fulfill({ json: { calls: rows.slice(start, start + 50), nextCursor: rows.length > start + 50 ? "fixture-next" : null } });
  });
}
