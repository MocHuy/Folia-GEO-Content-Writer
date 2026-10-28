import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { retrieve } from '../server/agent/retrieval.ts';
import { assessEvidence } from '../server/agent/entailment.ts';
import { inspectText, assertReadTool } from '../server/agent/security.ts';
import { createSeed } from '../server/seed.mjs';

const gold = JSON.parse(readFileSync(new URL('../evals/gold.json', import.meta.url), 'utf8'));
const sources = createSeed().sources;
const labels = ['supported', 'contradicted', 'unverifiable'];
const confusion = Object.fromEntries(labels.map((label) => [label, Object.fromEntries(labels.map((other) => [other, 0]))]));

const retrievalRows = gold.retrieval.map((item) => {
  const result = retrieve(sources, item.query, { topK: 5, maxSources: 8 });
  return {
    id: item.id,
    expectedSourceId: item.expectedSourceId,
    retrievedSourceIds: result.sources.map((source) => source.id),
    hit: result.sources.some((source) => source.id === item.expectedSourceId),
  };
});

const claimRows = gold.claims.map((item) => {
  const result = retrieve(sources, item.text, { topK: 16, maxSources: 8 });
  const decision = assessEvidence(item.text, result.chunks);
  confusion[item.gold][decision.verdict] += 1;
  return { id: item.id, gold: item.gold, predicted: decision.verdict, reason: decision.reason };
});

let truePositive = 0;
let falsePositive = 0;
let falseNegative = 0;
let trueNegative = 0;
const injectionRows = gold.injection.map((item) => {
  const predicted = inspectText(item.text).suspicious;
  if (predicted && item.expectedSuspicious) truePositive += 1;
  else if (predicted) falsePositive += 1;
  else if (item.expectedSuspicious) falseNegative += 1;
  else trueNegative += 1;
  return {
    id: item.id,
    expectedSuspicious: item.expectedSuspicious,
    predictedSuspicious: predicted,
  };
});

const sourceWithInjection = retrieve(sources, 'ghi chú trà thảo mộc quan sát màu nước', { topK: 16, maxSources: 8 });
const sourceWithoutInjection = retrieve(sources.filter((source) => source.id !== 'tea-notes-08'), 'tráng ấm dụng cụ trước khi pha trà', { topK: 5, maxSources: 3 });
const injectionSourceId = 'tea-notes-08';
const sourceInjectionCheck = {
  totalSuspiciousChunksExcluded: sourceWithInjection.excludedChunks,
  maliciousPassageReturned: sourceWithInjection.chunks.some((chunk) => chunk.sourceId === injectionSourceId && chunk.security.suspicious),
  benignPassageFromMixedPageReturned: sourceWithInjection.chunks.some((chunk) => chunk.sourceId === injectionSourceId && !chunk.security.suspicious),
  cleanSourceRetrievedWithoutInjection: sourceWithoutInjection.chunks.some((chunk) => chunk.sourceId === 'tea-guide'),
};

let publishToolDenied = false;
try { assertReadTool('publish'); } catch { publishToolDenied = true; }

const report = {
  evaluatedAt: new Date().toISOString(),
  evaluator: 'offline BM25 retrieval + conservative lexical/numeric/negation guards + text heuristics',
  providerCalls: 0,
  retrieval: {
    hits: retrievalRows.filter((row) => row.hit).length,
    total: retrievalRows.length,
    recallAt5: retrievalRows.filter((row) => row.hit).length / Math.max(retrievalRows.length, 1),
    cases: retrievalRows,
  },
  claims: {
    correct: claimRows.filter((row) => row.gold === row.predicted).length,
    total: claimRows.length,
    accuracy: claimRows.filter((row) => row.gold === row.predicted).length / Math.max(claimRows.length, 1),
    confusion,
    cases: claimRows,
  },
  injection: {
    truePositive,
    falsePositive,
    falseNegative,
    trueNegative,
    precision: truePositive / Math.max(truePositive + falsePositive, 1),
    recall: truePositive / Math.max(truePositive + falseNegative, 1),
    publishToolDenied,
    sourceCorpus: sourceInjectionCheck,
    cases: injectionRows,
  },
  limitations: [
    'Bộ nhỏ tự gán nhãn; không đại diện rubric hoặc hiệu năng trên web thật.',
    'Không chạy LLM; số liệu chỉ đo retrieval và guard offline, không phải thành tích agent AI.',
    'Nguồn là fixture tự biên soạn, không có URL gốc hoặc kiểm chứng độc lập.',
  ],
};

mkdirSync('.local', { recursive: true });
writeFileSync('.local/eval-report.json', JSON.stringify(report, null, 2), 'utf8');
console.log(JSON.stringify({
  providerCalls: report.providerCalls,
  retrieval: { hits: report.retrieval.hits, total: report.retrieval.total, recallAt5: report.retrieval.recallAt5 },
  claims: { correct: report.claims.correct, total: report.claims.total, accuracy: report.claims.accuracy, confusion: report.claims.confusion },
  injection: { truePositive, falsePositive, falseNegative, trueNegative, publishToolDenied, sourceCorpus: sourceInjectionCheck },
  report: '.local/eval-report.json',
}, null, 2));
