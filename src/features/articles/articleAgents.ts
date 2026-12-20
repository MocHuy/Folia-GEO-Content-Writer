import { BookOpen, ClipboardCheck, Compass, ListTree, PenLine, Search, ShieldCheck } from "lucide-react";
import type { Article, Trace } from "../../types";

export const articleAgents = {
  research: {
    name: "Bé Tiêu",
    role: "Tìm kiếm nguồn",
    icon: Search,
    avatar: "/agents/tieu.webp",
    originalAvatar: "/agents/original/tieu.png",
  },
  curator: {
    name: "Bé Bắp",
    role: "Kiểm duyệt và lọc nguồn",
    icon: ClipboardCheck,
    avatar: "/agents/bap.webp",
    originalAvatar: "/agents/original/bap.png",
  },
  outline: {
    name: "Bé Mè",
    role: "Lập dàn ý",
    icon: ListTree,
    avatar: "/agents/me.webp",
    originalAvatar: "/agents/original/me.png",
  },
  writer: {
    name: "Bé Gạo",
    role: "Viết bản thảo",
    icon: PenLine,
    avatar: "/agents/gao.webp",
    originalAvatar: "/agents/original/gao.png",
  },
  check: {
    name: "Bé Đậu",
    role: "Kiểm chứng",
    icon: ShieldCheck,
    avatar: "/agents/dau.webp",
    originalAvatar: "/agents/original/dau.png",
  },
  editor: {
    name: "Bé Cám",
    role: "Rà soát biên tập",
    icon: BookOpen,
    avatar: "/agents/cam.webp",
    originalAvatar: "/agents/original/cam.png",
  },
  supervisor: {
    name: "Bé Lứt",
    role: "Giám sát và điều phối",
    icon: Compass,
    avatar: "/agents/lut.webp",
    originalAvatar: "/agents/original/lut.png",
  },
};

export type ArticleAgent = keyof typeof articleAgents;

export function editorialRounds(events: Trace[]) {
  const rounds: Trace[][] = [[]];
  for (const event of events) {
    if (event.node === "writer-revision") rounds.push([]);
    rounds[rounds.length - 1].push(event);
  }
  return rounds;
}

export function agentTask(agent: ArticleAgent, round: number) {
  if (!round) return articleAgents[agent].role;
  if (agent === "writer") return `Sửa theo góp ý, lượt ${round}`;
  if (agent === "check") return "Kiểm chứng bản sửa";
  if (agent === "editor") return "Rà soát bản sửa";
  return articleAgents[agent].role;
}

export const agentByNode: Record<string, ArticleAgent> = {
  "article-categories": "research",
  "web-search": "research",
  "research-query": "research",
  research: "research",
  "source-moderation": "curator",
  "source-curation": "curator",
  "kb-search": "curator",
  "research-relevance": "curator",
  "research-answer": "curator",
  outline: "outline",
  writer: "writer",
  "writer-revision": "writer",
  "editorial-result": "writer",
  "claim-extraction": "check",
  "fact-check": "check",
  recheck: "check",
  editor: "editor",
  validation: "editor",
  similarity: "editor",
  supervisor: "supervisor",
};

// Keep concurrent starts open until their own completion, rather than advancing
// through a sequential list. Live activity covers non-LLM work such as fetching.
export function activeArticleAgents(article: Article | undefined, running: boolean) {
  const active = new Set<ArticleAgent>();
  if (!article || !running) return active;
  // Legacy traces have no task IDs. Repeated starts of one node can be retries,
  // so its latest terminal event closes that node without leaving a ghost task.
  const pending = new Set<string>();
  for (const event of article.trace) {
    if (article.activityId && event.activityId !== article.activityId) continue;
    if (!event.node || !agentByNode[event.node]) continue;
    if (event.kind === "started") pending.add(event.node);
    if (["completed", "error", "failed", "warning"].includes(event.kind))
      pending.delete(event.node);
  }
  for (const node of pending) active.add(agentByNode[node]);
  const live = article.activeActivity;
  if (live?.runningNodes?.length) {
    for (const node of live.runningNodes) if (agentByNode[node]) active.add(agentByNode[node]);
  } else if (live && agentByNode[live.node]) active.add(agentByNode[live.node]);
  if (!active.size) {
    if (article.status === "researching") active.add("research");
    else if (article.status === "writing") active.add("writer");
    else if (article.status === "checking") active.add(article.stageIndex === 2 ? "editor" : "check");
  }
  return active;
}
