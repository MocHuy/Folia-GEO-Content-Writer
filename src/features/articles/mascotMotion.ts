import type { ArticleAgent } from "./articleAgents";

type Mascot = {
  element: HTMLElement; agent: ArticleAgent; visible: boolean; near: boolean;
  reactionTimer?: number; cooldown: number; lastPetX: number;
  direction: number; strokes: number; strokeAt: number;
};
const personalities: Record<ArticleAgent, { reach: number; tilt: number; beat: number }> = {
  research: { reach: 115, tilt: 1.1, beat: 0.9 }, // Curious, quick double take.
  curator: { reach: 100, tilt: 0.8, beat: 1.05 }, // Friendly, nods with its glasses.
  outline: { reach: 90, tilt: 0.85, beat: 1.2 }, // Thoughtful, slow head tilt.
  writer: { reach: 100, tilt: 0.75, beat: 1.1 }, // Shy, a small delighted bounce.
  check: { reach: 85, tilt: 0.6, beat: 1.25 }, // Serious, measured reaction.
  editor: { reach: 110, tilt: 1, beat: 0.85 }, // Jolly, giggles with closed eyes.
  supervisor: { reach: 105, tilt: 0.9, beat: 1.0 }, // Attentive coordinator, brisk scan and nod.
};

// One observer, pointer listener and sparse idle timer for the entire page.
// No React state updates, canvas, WebGL or permanent animation frame loop.
const mascots = new Set<Mascot>();
let observer: IntersectionObserver | undefined;
let preference: MediaQueryList | undefined;
let idleTimer: number | undefined;
let settleTimer: number | undefined;
let frame: number | undefined;
let pointerTimer: number | undefined;
let pointer: { x: number; y: number } | undefined;
let lastPointerFrame = 0;
let turn = 0;

function enabled() {
  return !document.hidden && !preference?.matches;
}

function look(mascot: Mascot, x = 0, y = 0) {
  const { element, agent } = mascot;
  if (x === 0 && y === 0) {
    for (const key of ["yaw", "pitch", "roll", "eye-x", "eye-y"])
      element.style.removeProperty(`--mascot-${key}`);
    return;
  }
  const tilt = personalities[agent].tilt;
  element.style.setProperty("--mascot-yaw", `${x * 16 * tilt}deg`);
  element.style.setProperty("--mascot-pitch", `${-y * 10 * tilt}deg`);
  element.style.setProperty("--mascot-roll", `${x * 5 * tilt}deg`);
  element.style.setProperty("--mascot-eye-x", `${x * 3}px`);
  element.style.setProperty("--mascot-eye-y", `${y * 2}px`);
}

function reset(mascot: Mascot) {
  window.clearTimeout(mascot.reactionTimer);
  mascot.reactionTimer = undefined;
  mascot.near = false;
  mascot.cooldown = 0;
  mascot.strokes = 0;
  mascot.direction = 0;
  mascot.strokeAt = 0;
  delete mascot.element.dataset.expression;
  delete mascot.element.dataset.motion;
  look(mascot);
}

function interact(mascot: Mascot, action: "tap" | "pet") {
  if (!enabled() || !mascot.visible || performance.now() < mascot.cooldown) return;
  window.clearTimeout(mascot.reactionTimer);
  mascot.cooldown = performance.now() + 900;
  mascot.element.dataset.motion = action;
  mascot.element.dataset.expression = action === "tap" && mascot.agent === "research" ? "surprised" : "giggle";
  mascot.strokes = 0;
  mascot.reactionTimer = window.setTimeout(() => {
    mascot.reactionTimer = undefined;
    delete mascot.element.dataset.motion;
    if (mascot.near) mascot.element.dataset.expression = "surprised";
    else { delete mascot.element.dataset.expression; look(mascot); }
  }, 1100);
}

function pet(mascot: Mascot, x: number, dx: number, dy: number, size: number) {
  if (Math.abs(dx) > size || Math.abs(dy) > size) { mascot.strokes = 0; return; }
  const now = performance.now();
  if (now - mascot.strokeAt > 850) { mascot.strokes = 0; mascot.direction = 0; }
  const delta = x - mascot.lastPetX;
  if (Math.abs(delta) < 3) return;
  const direction = Math.sign(delta);
  if (mascot.direction && direction !== mascot.direction) mascot.strokes += 1;
  mascot.lastPetX = x;
  mascot.direction = direction;
  mascot.strokeAt = now;
  if (mascot.strokes >= 3) interact(mascot, "pet");
}

function visibleMascots() {
  return [...mascots].filter((mascot) => mascot.visible && mascot.element.isConnected);
}

function reactToPointer() {
  frame = undefined;
  if (!enabled() || !pointer) return;
  lastPointerFrame = performance.now();
  for (const mascot of visibleMascots()) {
    const box = mascot.element.getBoundingClientRect();
    const dx = pointer.x - (box.x + box.width / 2);
    const dy = pointer.y - (box.y + box.height / 2);
    const reach = personalities[mascot.agent].reach;
    const near = Math.hypot(dx, dy) < reach;
    if (near) {
      mascot.near = true;
      if (mascot.reactionTimer === undefined) {
        delete mascot.element.dataset.motion;
        mascot.element.dataset.expression = "surprised";
      }
      look(mascot, Math.max(-1, Math.min(1, dx / reach)), Math.max(-1, Math.min(1, dy / reach)));
      pet(mascot, pointer.x, dx, dy, box.width * 0.85);
    } else if (mascot.near) {
      mascot.near = false;
      if (mascot.reactionTimer === undefined) reset(mascot);
    }
  }
}

function onPointer(event: PointerEvent) {
  if (event.pointerType === "touch" || !enabled()) return;
  pointer = { x: event.clientX, y: event.clientY };
  if (frame === undefined && pointerTimer === undefined) {
    pointerTimer = window.setTimeout(() => {
      pointerTimer = undefined;
      frame = requestAnimationFrame(reactToPointer);
    }, Math.max(0, 40 - (performance.now() - lastPointerFrame)));
  }
}

function leavePointer() {
  pointer = undefined;
  for (const mascot of mascots) if (mascot.near) reset(mascot);
}

function idleBeat() {
  idleTimer = undefined;
  if (!enabled()) return;
  const available = visibleMascots().filter((mascot) => !mascot.near &&
    mascot.reactionTimer === undefined && !["waiting", "working"].includes(mascot.element.dataset.status ?? ""));
  // Prefer the workflow cast. Long chat histories do not all animate at once.
  const cast = available.filter(({ element }) => element.closest(".agent-steps, .agent-supervisor"));
  const candidates = cast.length ? cast : available;
  if (candidates.length) {
    const actor = candidates[turn % candidates.length];
    const group = actor.element.closest(".agent-workflow, .agent-steps, ol, tbody");
    const partner = candidates.find((other) => other !== actor &&
      other.element.closest(".agent-workflow, .agent-steps, ol, tbody") === group && group !== null);
    const pair = partner ? [actor, partner] : [actor];
    for (const [index, mascot] of pair.entries()) {
      const box = mascot.element.getBoundingClientRect();
      const otherBox = pair[1 - index]?.element.getBoundingClientRect();
      look(mascot, otherBox ? Math.sign(otherBox.x - box.x) * 0.7 : turn % 2 ? -0.6 : 0.6,
        otherBox ? Math.sign(otherBox.y - box.y) * 0.65 : 0);
      mascot.element.dataset.motion = "play";
      mascot.element.dataset.expression = turn % 3 === 0 ? "blink" : "giggle";
    }
    settleTimer = window.setTimeout(() => {
      settleTimer = undefined;
      for (const mascot of pair) if (!mascot.near && mascot.reactionTimer === undefined) reset(mascot);
    }, 1600);
    turn += 1;
  }
  idleTimer = window.setTimeout(idleBeat, 6200 + (turn % 3) * 900);
}

function pause() {
  window.clearTimeout(idleTimer);
  window.clearTimeout(settleTimer);
  window.clearTimeout(pointerTimer);
  if (frame !== undefined) cancelAnimationFrame(frame);
  idleTimer = settleTimer = frame = undefined;
  pointerTimer = undefined;
  pointer = undefined;
  for (const mascot of mascots) {
    reset(mascot);
    mascot.element.dataset.visible = "false";
  }
}

function resume() {
  pause();
  for (const mascot of mascots) mascot.element.dataset.visible = String(enabled() && mascot.visible);
  if (enabled() && visibleMascots().length) idleTimer = window.setTimeout(idleBeat, 2400);
}

function start() {
  preference = matchMedia("(prefers-reduced-motion: reduce)");
  observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      const mascot = [...mascots].find(({ element }) => element === entry.target);
      if (mascot) {
        mascot.visible = entry.isIntersecting;
        mascot.element.dataset.visible = String(entry.isIntersecting && enabled());
        if (!mascot.visible) reset(mascot);
      }
    }
    if (!visibleMascots().length) pause();
    else if (enabled() && idleTimer === undefined) idleTimer = window.setTimeout(idleBeat, 2400);
  }, { threshold: 0.3 });
  document.addEventListener("pointermove", onPointer, { passive: true });
  document.addEventListener("pointerleave", leavePointer);
  document.addEventListener("pointercancel", leavePointer);
  // Scroll invalidates proximity, including inside either article side panel.
  document.addEventListener("scroll", leavePointer, { passive: true, capture: true });
  document.addEventListener("visibilitychange", resume);
  window.addEventListener("blur", pause);
  window.addEventListener("focus", resume);
  preference.addEventListener("change", resume);
}

export function registerMascot(element: HTMLElement, agent: ArticleAgent) {
  if (!mascots.size) start();
  const mascot: Mascot = { element, agent, visible: false, near: false,
    cooldown: 0, lastPetX: 0, direction: 0, strokes: 0, strokeAt: 0 };
  const onClick = () => interact(mascot, "tap");
  element.addEventListener("click", onClick);
  mascots.add(mascot);
  element.style.setProperty("--mascot-beat", `${personalities[agent].beat}s`);
  observer?.observe(element);
  return () => {
    observer?.unobserve(element);
    element.removeEventListener("click", onClick);
    reset(mascot);
    mascots.delete(mascot);
    if (!mascots.size) {
      pause();
      observer?.disconnect();
      observer = undefined;
      document.removeEventListener("pointermove", onPointer);
      document.removeEventListener("pointerleave", leavePointer);
      document.removeEventListener("pointercancel", leavePointer);
      document.removeEventListener("scroll", leavePointer, true);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("blur", pause);
      window.removeEventListener("focus", resume);
      preference?.removeEventListener("change", resume);
      preference = undefined;
    }
  };
}
