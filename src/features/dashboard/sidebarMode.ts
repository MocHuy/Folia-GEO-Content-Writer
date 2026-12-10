export type SidebarMode = "auto" | "pinned" | "collapsed";

export function readSidebarMode(saved: string | null, legacy: string | null): SidebarMode {
  if (saved === "auto" || saved === "pinned" || saved === "collapsed") return saved;
  if (legacy === "true") return "pinned";
  if (legacy === "false") return "collapsed";
  return "auto";
}

export function sidebarIsPinned(mode: SidebarMode, articleOpen: boolean) {
  // Start expanded on Home, but give the article workspace its icon rail even
  // when a draft is paused or finished. An explicit pin always takes priority.
  return mode === "pinned" || (mode === "auto" && !articleOpen);
}
