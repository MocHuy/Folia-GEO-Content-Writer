import { BookOpen, ClipboardCheck, ListTree, PenLine, Search, ShieldCheck } from "lucide-react";
import type { Trace } from "../../types";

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
  if (agent === "writer") return `Sửa theo góp ý · Lượt ${round}`;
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
};
