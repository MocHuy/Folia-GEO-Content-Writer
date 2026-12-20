import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { EditorItem } from "../../types";
import { articleAgents, type ArticleAgent } from "./articleAgents";
import { AgentMascot } from "./AgentMascot";

export function AgentDocumentMark({
  text,
  children,
  agent,
  track,
  revising = false,
}: {
  text: string;
  children: ReactNode;
  agent?: ArticleAgent;
  track: boolean;
  revising?: boolean;
}) {
  const element = useRef<HTMLSpanElement>(null);
  const previous = useRef(text);
  useLayoutEffect(() => {
    const changed = previous.current !== text && !!previous.current;
    previous.current = text;
    if (
      !track ||
      !changed ||
      matchMedia("(prefers-reduced-motion: reduce)").matches
    )
      return;
    if (!element.current) return;
    const tint = getComputedStyle(element.current)
      .getPropertyValue("--agent-tint")
      .trim();
    const animation = element.current.animate(
      [{ backgroundColor: tint }, { backgroundColor: "transparent" }],
      { duration: 1050, easing: "ease-out" },
    );
    return () => animation?.cancel();
  }, [text, track]);

  return (
    <span className="agent-mark" data-agent={agent ?? "writer"} ref={element}>
      {agent ? <mark className="agent-selection">{children}</mark> : children}
      {agent && (
        <span className="agent-cursor" data-decoration>
          <AgentMascot agent={agent} size={16} className="agent-cursor-avatar" still />
          {articleAgents[agent].name}:{" "}
          {agent === "writer"
            ? revising
              ? "Đang sửa"
              : "Đang viết"
            : agent === "editor"
              ? "Đang rà soát toàn bài"
              : agent === "supervisor"
                ? "Đang giám sát"
                : "Đang kiểm tra"}
        </span>
      )}
    </span>
  );
}

export function AgentReviewNotes({ notes }: { notes: EditorItem[] }) {
  const [open, setOpen] = useState(false);
  if (!notes.length) return null;
  return (
    <span className="agent-note" data-agent="editor" data-decoration>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        <AgentMascot agent="editor" size={16} className="agent-note-avatar" still />
        Bé Cám: {notes.length} nhận xét
      </button>
      {open && (
        <span className="agent-note-body">
          {notes.map((note) => (
            <span key={note.rule_id}>
              <strong>{note.message}</strong>
              {note.suggestion && <span>{note.suggestion}</span>}
            </span>
          ))}
        </span>
      )}
    </span>
  );
}
