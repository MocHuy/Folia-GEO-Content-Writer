import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Workspace } from "../types";

export function useWorkspace(enabled: boolean, username?: string, newsroomId?: string) {
  const identity = enabled ? `${username}:${newsroomId || "legacy"}` : "";
  const [loadedIdentity, setLoadedIdentity] = useState("");
  const [data, setData] = useState<Workspace | null>(null);
  const [error, setError] = useState("");
  const [connected, setConnected] = useState(false);
  const [updatedAt, setUpdatedAt] = useState("");
  const generation = useRef(0);
  const refreshSequence = useRef(0);
  const refresh = useCallback(async () => {
    const started = generation.current;
    const sequence = ++refreshSequence.current;
    const workspace = await api<Workspace>("/workspace", {
      headers: { "X-Folio-Newsroom": newsroomId || "" },
    });
    if (started !== generation.current || sequence !== refreshSequence.current) return;
    setData(workspace);
    setLoadedIdentity(identity);
    setError("");
    setConnected(true);
    setUpdatedAt(new Date().toISOString());
  }, [identity, newsroomId]);
  useEffect(() => {
    if (!enabled) {
      setData(null);
      setConnected(false);
      setError("");
      return;
    }
    let active = true;
    let loading = false;
    setLoadedIdentity(identity);
    setData(null);
    setConnected(false);
    setError("");
    const load = () => {
      // A slower response must finish before the next poll supersedes it.
      if (!active || loading) return;
      loading = true;
      void refresh().catch((err: Error) => {
        if (active) {
          setError(err.message);
          setConnected(false);
        }
      }).finally(() => {
        loading = false;
      });
    };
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
  const matches = enabled && loadedIdentity === identity;
  return {
    data: matches ? data : null,
    error: matches ? error : "",
    connected: matches && connected,
    updatedAt: matches ? updatedAt : "",
    refresh,
  };
}
