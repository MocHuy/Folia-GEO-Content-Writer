import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Workspace } from "../types";

export function useWorkspace(enabled: boolean, identity?: string) {
  const [data, setData] = useState<Workspace | null>(null);
  const [error, setError] = useState("");
  const [connected, setConnected] = useState(false);
  const [updatedAt, setUpdatedAt] = useState("");
  const generation = useRef(0);
  const refresh = useCallback(async () => {
    const started = generation.current;
    const workspace = await api<Workspace>("/workspace");
    if (started !== generation.current) return;
    setData(workspace);
    setError("");
    setConnected(true);
    setUpdatedAt(new Date().toISOString());
  }, []);
  useEffect(() => {
    if (!enabled) {
      setData(null);
      setConnected(false);
      setError("");
      return;
    }
    let active = true;
    const load = () =>
      refresh().catch((err: Error) => {
        if (active) {
          setError(err.message);
          setConnected(false);
        }
      });
    void load();
    const timer = setInterval(() => {
      if (!document.hidden) void load();
    }, 1800);
    const onFocus = () => void load();
    window.addEventListener("focus", onFocus);
    return () => {
      active = false;
      generation.current += 1;
      clearInterval(timer);
      window.removeEventListener("focus", onFocus);
    };
  }, [enabled, identity, refresh]);
  return { data, error, connected, updatedAt, refresh };
}
