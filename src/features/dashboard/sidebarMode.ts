export type SidebarMode = "auto" | "pinned" | "collapsed";

export function sidebarIsPinned(mode: SidebarMode, articleOpen: boolean) {
  // Auto opens navigation pages and keeps articles compact; an explicit choice wins.
  return mode === "auto" ? !articleOpen : mode === "pinned";
}

export function sidebarPreferenceKey(username: string) {
  return `folia.sidebar.mode:${username}`;
}

export function readSidebarMode(username: string): SidebarMode {
  try {
    const saved = localStorage.getItem(sidebarPreferenceKey(username));
    return saved === "pinned" || saved === "collapsed" ? saved : "auto";
  } catch {
    return "auto";
  }
}
