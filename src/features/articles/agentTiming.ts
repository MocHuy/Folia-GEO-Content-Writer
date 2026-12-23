import type { Article, AgentTiming } from "../../types";

type Span = [number, number];

/** Length of the union of the spans, so parallel work is not counted twice. */
function covered(spans: Span[]): number {
  let total = 0;
  let end = -Infinity;
  for (const [from, to] of [...spans].sort((a, b) => a[0] - b[0])) {
    if (to <= end) continue;
    total += to - Math.max(from, end);
    end = to;
  }
  return total;
}

/** null for articles without recorded timing (sample data or runs from before this was stored). */
export function computeAgentTiming(article: Article | undefined, running: boolean, nowMs: number) {
  if (!article) return null;
  let timing: AgentTiming | undefined = (running ? article.activeActivity?.agentTiming : undefined) ?? article.agentTiming;
  if (!timing) return null;
  // A new writing run has not recorded anything yet; a chat question keeps the last run on screen.
  if (running && timing.runId !== article.activityId && article.editorialRequest?.kind !== "chat") {
    timing = { runId: article.activityId ?? "", spans: [] };
  }
  const active = running ? timing.active ?? [] : [];
  const spans = new Map<string, Span[]>();
  const all: Span[] = [];
  const push = (agent: string, from: number, to: number) => {
    const span: Span = [from, Math.max(from, to)];
    all.push(span);
    spans.set(agent, [...(spans.get(agent) ?? []), span]);
  };
  for (const [agent, from, to] of timing.spans) push(agent, from, to);
  for (const [agent, from] of active) push(agent, from, nowMs);

  const agents: Record<string, number> = {};
  for (const [agent, list] of spans) agents[agent] = covered(list);
  // Bé Bắp filters pages while Bé Tiêu's web search is still open: give that part to Bé Bắp only.
  if (spans.has("research") && spans.has("curator")) {
    agents.research = covered([...spans.get("research")!, ...spans.get("curator")!]) - agents.curator;
  }
  return { total: covered(all), agents, working: new Set(active.map(([agent]) => agent)) };
}
