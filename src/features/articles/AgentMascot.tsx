import { memo, useEffect, useRef } from "react";
import { articleAgents, type ArticleAgent } from "./articleAgents";
import { registerMascot } from "./mascotMotion";
import "./agent-mascot.css";

// Face coordinates belong to the existing 192px artwork. Keep its texture,
// glasses and accessories; only the expression is drawn on a separate plane.
const faces: Record<ArticleAgent, { eyes: [number, number, number]; mouth: [number, number] }> = {
  research: { eyes: [64, 127, 88], mouth: [96, 103] },
  curator: { eyes: [71, 122, 105], mouth: [96, 122] },
  outline: { eyes: [70, 122, 106], mouth: [96, 118] },
  writer: { eyes: [71, 120, 90], mouth: [96, 102] },
  check: { eyes: [69, 123, 88], mouth: [96, 104] },
  editor: { eyes: [68, 124, 96], mouth: [96, 113] },
  supervisor: { eyes: [76, 115, 93], mouth: [95, 106] },
};

export const AgentMascot = memo(function AgentMascot({
  agent,
  size = 28,
  className = "",
  still = false,
  working = false,
  state,
  descriptionId,
}: {
  agent: ArticleAgent;
  size?: number;
  className?: string;
  still?: boolean;
  working?: boolean;
  state?: "waiting" | "working" | "done";
  descriptionId?: string;
}) {
  const root = useRef<HTMLButtonElement>(null);
  const status = state ?? (working ? "working" : undefined);
  const hasArtwork = Boolean(articleAgents[agent].avatar);
  useEffect(() => {
    if (still || !hasArtwork || !root.current) return;
    return registerMascot(root.current, agent);
  }, [agent, still, hasArtwork]);
  const previousStatus = useRef(status);
  useEffect(() => {
    if (previousStatus.current !== "done" && status === "done" && root.current && !document.hidden &&
      !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const animation = root.current.animate([
        { transform: "translateY(0)" }, { transform: "translateY(-3px) rotate(-5deg)" },
        { transform: "translateY(0) rotate(3deg)" }, { transform: "translateY(0)" },
      ], { duration: 650, easing: "ease-out" });
      previousStatus.current = status;
      return () => animation.cancel();
    }
    previousStatus.current = status;
  }, [status]);
  if (!hasArtwork) {
    const Icon = articleAgents[agent].icon;
    const iconSize = Math.max(12, Math.round(size * 0.56));
    if (still) {
      return (
        <span className={`agent-mascot-badge ${className}`} data-character={agent} aria-hidden="true"
          style={{ width: size, height: size }}>
          <Icon size={iconSize} aria-hidden="true" />
        </span>
      );
    }
    return (
      <span className={`agent-mascot-badge ${className}`} data-character={agent} data-status={status}
        aria-label={articleAgents[agent].name} aria-describedby={descriptionId}
        style={{ width: size, height: size }}>
        <Icon size={iconSize} aria-hidden="true" />
      </span>
    );
  }
  const { eyes: [left, right, eyeY], mouth: [mouthX, mouthY] } = faces[agent];
  if (still) return <span className={`agent-mascot ${className}`} data-still aria-hidden="true"
    style={{ width: size, height: size }}><img src={articleAgents[agent].avatar} alt=""
      width={size} height={size} draggable={false} /></span>;
  return (
    <button type="button" ref={root} className={`agent-mascot ${className}`} data-character={agent}
      data-status={status} aria-label={`${articleAgents[agent].name}, nhấn để trêu`}
      aria-describedby={descriptionId}
      title={descriptionId ? undefined : `${articleAgents[agent].name}: bấm để trêu, rê chuột qua lại để xoa đầu`}
      onClick={(event) => event.stopPropagation()} style={{ width: size, height: size }}>
      <span className="agent-mascot-ground" />
      <span className="agent-mascot-hop">
        <span className="agent-mascot-head">
          <img src={articleAgents[agent].avatar} alt="" width={192} height={192}
            draggable={false} decoding="async" />
          <svg className="agent-mascot-face" viewBox="0 0 192 192" focusable="false" aria-hidden="true">
            <g className="agent-mascot-gaze">
              {[left, right].map((x) => <ellipse key={x} className="agent-mascot-glint"
                cx={x - 1} cy={eyeY - 3} rx="1.8" ry="2.3" />)}
            </g>
            <g className="agent-mascot-lids">
              {[left, right].map((x) => <g key={x}>
                <ellipse className="agent-mascot-skin" cx={x} cy={eyeY} rx="7" ry="9" />
                <path className="agent-mascot-smile" d={`M ${x - 5} ${eyeY + 1} Q ${x} ${eyeY - 5} ${x + 5} ${eyeY + 1}`} />
              </g>)}
            </g>
            <g className="agent-mascot-expression" transform={`translate(${mouthX} ${mouthY})`}>
              <ellipse className="agent-mascot-skin" rx="14" ry="9" />
              <g className="agent-mascot-mouth">
                <ellipse className="agent-mascot-mouth-inside" cy="1" rx="7" ry="9" />
                <ellipse className="agent-mascot-tongue" cy="6" rx="4" ry="2" />
              </g>
            </g>
          </svg>
        </span>
      </span>
    </button>
  );
});
