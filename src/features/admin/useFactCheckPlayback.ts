import { useEffect, useState } from "react";

type Round = { round: number; complete?: boolean; claims: { checked?: boolean }[] };
type Playback = { phase: "detecting" | "checking" | "editing" | "done"; round: number; revealed: number; focus: boolean };

// Pace presentation independently of polling: a fast response must still show
// extraction, each claim's focus/result, the repair, and the second pass.
export function useFactCheckPlayback(rounds: Round[], running: boolean, settled: boolean) {
  const [playback, setPlayback] = useState<Playback | null>(null);
  const current = rounds.find(item => item.round === playback?.round);
  useEffect(() => {
    if (!playback || playback.phase === "done") return;
    const { phase, round, revealed, focus } = playback;
    let next: Playback | undefined;
    if (phase === "detecting" && current && (current.claims.length || settled)) {
      next = { phase: "checking", round, revealed: 0, focus: true };
    } else if (phase === "checking" && current) {
      const claim = current.claims[revealed];
      if (claim) {
        if (!focus) next = { ...playback, focus: true };
        else if (claim.checked !== false) next = { ...playback, revealed: revealed + 1, focus: false };
        else if (settled) next = { ...playback, phase: "done", focus: false };
      } else if (current.complete || settled || rounds.some(item => item.round > round)) {
        next = round === 1 && (running || rounds.some(item => item.round === 2))
          ? { phase: "editing", round, revealed, focus: false }
          : { ...playback, phase: "done", focus: false };
      }
    } else if (phase === "editing") {
      if (rounds.some(item => item.round === 2)) next = { phase: "detecting", round: 2, revealed: 0, focus: false };
      else if (settled) next = { ...playback, phase: "done" };
    } else if (settled && !current) next = { ...playback, phase: "done" };
    if (!next) return;
    const timer = window.setTimeout(() => setPlayback(next!), phase === "editing" ? 2200 : phase === "detecting" ? 1400 : 800);
    return () => window.clearTimeout(timer);
  }, [playback, current, rounds, running, settled]);
  return { playback, begin: () => setPlayback({ phase: "detecting", round: 1, revealed: 0, focus: false }),
    reset: () => setPlayback(null) };
}
