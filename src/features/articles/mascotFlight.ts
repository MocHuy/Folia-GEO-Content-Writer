/**
 * Shared-element FLIP flight animation: launches the 7 mascots from the Home
 * lounge directly into their exact destination slots inside ArticleWorkflow's
 * left progress rail when a new draft is created.
 */
import { articleAgents, type ArticleAgent } from "./articleAgents";

const FLIGHT_ORDER: ArticleAgent[] = [
  "supervisor",
  "research",
  "curator",
  "outline",
  "writer",
  "check",
  "editor",
];

interface FlyerState {
  agent: ArticleAgent;
  from: DOMRect;
  el: HTMLImageElement;
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function buildArcKeyframes(from: DOMRect, to: DOMRect): Keyframe[] {
  const startCx = from.left + from.width / 2;
  const startCy = from.top + from.height / 2;
  const endCx = to.left + to.width / 2;
  const endCy = to.top + to.height / 2;
  const dx = endCx - startCx;
  const dy = endCy - startCy;
  const endScale = to.width / Math.max(1, from.width);
  const dist = Math.hypot(dx, dy);
  const arcLift = Math.min(130, Math.max(48, dist * 0.2));
  const leanDeg = dx < -10 ? -13 : dx > 10 ? 13 : 0;

  // Quadratic Bezier starting smoothly from takeoff hop peak (y = -14px)
  const startOffsetY = -14;
  const ctrlX = dx * 0.45;
  const ctrlY = Math.min(startOffsetY, dy) * 0.55 - arcLift;

  const frames: Keyframe[] = [];
  const steps = 6;
  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps;
    const inv = 1 - t;
    const x = 2 * inv * t * ctrlX + t * t * dx;
    const y = inv * inv * startOffsetY + 2 * inv * t * ctrlY + t * t * dy;
    const midLift = Math.sin(t * Math.PI);
    const scale = 1 + (endScale - 1) * t + midLift * 0.14;
    const rot = leanDeg * midLift;
    frames.push({
      transform: `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) scale(${scale.toFixed(3)}) rotate(${rot.toFixed(1)}deg)`,
      opacity: 1,
    });
  }
  return frames;
}

function collectDestinationRects(): Map<ArticleAgent, { el: HTMLElement; rect: DOMRect }> {
  const map = new Map<ArticleAgent, { el: HTMLElement; rect: DOMRect }>();
  const nodes = document.querySelectorAll<HTMLElement>(
    ".article-desk-rail .agent-mascot[data-character]",
  );
  nodes.forEach((node) => {
    const agent = node.dataset.character as ArticleAgent | undefined;
    if (!agent || !(agent in articleAgents)) return;
    const rect = node.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0 && rect.right > 0 && rect.left < window.innerWidth) {
      map.set(agent, { el: node, rect });
    }
  });
  return map;
}

export function launchMascotsToArticle(): void {
  if (typeof window === "undefined" || prefersReducedMotion()) return;

  const sourceNodes = Array.from(
    document.querySelectorAll<HTMLElement>(".mascot-lounge-avatar[data-character]"),
  );
  if (!sourceNodes.length) return;

  // Clean up any previous flight overlay still active
  document.querySelector(".mascot-flight-overlay")?.remove();
  document.documentElement.removeAttribute("data-mascot-flight");

  const overlay = document.createElement("div");
  overlay.className = "mascot-flight-overlay";
  overlay.setAttribute("aria-hidden", "true");

  const flyers: FlyerState[] = [];
  for (const node of sourceNodes) {
    const agent = node.dataset.character as ArticleAgent | undefined;
    if (!agent || !(agent in articleAgents)) continue;
    const rect = node.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) continue;

    const img = document.createElement("img");
    img.src = articleAgents[agent].avatar;
    img.alt = "";
    img.className = "mascot-flight-item";
    img.style.left = `${rect.left}px`;
    img.style.top = `${rect.top}px`;
    img.style.width = `${rect.width}px`;
    img.style.height = `${rect.height}px`;
    overlay.appendChild(img);
    flyers.push({ agent, from: rect, el: img });
  }

  if (!flyers.length) return;

  // Order flyers so Bé Lứt and Bé Tiêu lead the swoop wave
  flyers.sort(
    (a, b) => FLIGHT_ORDER.indexOf(a.agent) - FLIGHT_ORDER.indexOf(b.agent),
  );

  document.documentElement.setAttribute("data-mascot-flight", "active");
  document.body.appendChild(overlay);

  // Play a quick synchronized takeoff crouch-and-hop while ArticleDetail mounts
  const takeoffAnims = new Map<ArticleAgent, Animation>();
  flyers.forEach((flyer, idx) => {
    const anim = flyer.el.animate(
      [
        { transform: "translate3d(0, 0, 0) scale(1, 1)" },
        { transform: "translate3d(0, 4px, 0) scale(1.12, 0.86)", offset: 0.35 },
        { transform: "translate3d(0, -14px, 0) scale(0.94, 1.08)" },
      ],
      {
        duration: 180,
        delay: idx * 14,
        easing: "cubic-bezier(0.3, 0.9, 0.4, 1)",
        fill: "forwards",
      },
    );
    takeoffAnims.set(flyer.agent, anim);
  });

  let finished = false;
  let rafId = 0;
  let stableFrames = 0;
  let prevAnchor = "";
  const startedAt = performance.now();

  const cleanup = () => {
    if (finished) return;
    finished = true;
    if (rafId) window.cancelAnimationFrame(rafId);
    document.querySelectorAll<HTMLElement>("[data-flight-landed]").forEach((el) => {
      el.removeAttribute("data-flight-landed");
    });
    document.documentElement.removeAttribute("data-mascot-flight");
    overlay.remove();
  };

  const hardTimeout = window.setTimeout(cleanup, 2600);

  const flyAwayFallback = () => {
    let remaining = flyers.length;
    flyers.forEach((flyer, idx) => {
      const anim = flyer.el.animate(
        [
          { transform: "translate3d(0, -14px, 0) scale(1)", opacity: 1 },
          { transform: "translate3d(-40px, -110px, 0) scale(0.6) rotate(-14deg)", opacity: 0 },
        ],
        {
          duration: 360,
          delay: idx * 30,
          easing: "cubic-bezier(0.4, 0, 0.2, 1)",
          fill: "forwards",
        },
      );
      anim.onfinish = () => {
        remaining -= 1;
        if (remaining <= 0) {
          window.clearTimeout(hardTimeout);
          cleanup();
        }
      };
    });
  };

  const startArcs = (targets: Map<ArticleAgent, { el: HTMLElement; rect: DOMRect }>) => {
    let remaining = flyers.length;
    const onOneDone = () => {
      remaining -= 1;
      if (remaining <= 0) {
        window.clearTimeout(hardTimeout);
        cleanup();
      }
    };

    flyers.forEach((flyer, idx) => {
      const dest = targets.get(flyer.agent);
      if (!dest) {
        flyer.el.remove();
        onOneDone();
        return;
      }

      const frames = buildArcKeyframes(flyer.from, dest.rect);
      takeoffAnims.get(flyer.agent)?.cancel();
      const anim = flyer.el.animate(frames, {
        duration: 620,
        delay: idx * 45,
        easing: "cubic-bezier(0.22, 1, 0.36, 1)",
        fill: "forwards",
      });

      anim.onfinish = () => {
        flyer.el.remove();
        dest.el.setAttribute("data-flight-landed", "true");
        dest.el.animate(
          [
            { transform: "scale(1.18, 0.86)" },
            { transform: "scale(0.94, 1.06)", offset: 0.52 },
            { transform: "scale(1, 1)" },
          ],
          { duration: 280, easing: "cubic-bezier(0.34, 1.56, 0.64, 1)" },
        );
        onOneDone();
      };
    });
  };

  const waitForDestinations = () => {
    if (finished) return;
    const elapsed = performance.now() - startedAt;
    const targets = collectDestinationRects();

    if (targets.size >= Math.min(flyers.length, 6) && elapsed >= 140) {
      const sample = targets.get("research") ?? targets.values().next().value;
      const anchor = sample
        ? `${Math.round(sample.rect.left)}:${Math.round(sample.rect.top)}`
        : "";
      if (anchor && anchor === prevAnchor) {
        stableFrames += 1;
      } else {
        prevAnchor = anchor;
        stableFrames = 0;
      }
      if (stableFrames >= 2 || elapsed >= 420) {
        startArcs(targets);
        return;
      }
    }

    if (elapsed >= 950) {
      if (targets.size > 0) startArcs(targets);
      else flyAwayFallback();
      return;
    }

    rafId = window.requestAnimationFrame(waitForDestinations);
  };

  rafId = window.requestAnimationFrame(waitForDestinations);
}
