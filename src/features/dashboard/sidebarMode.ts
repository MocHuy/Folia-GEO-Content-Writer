export type SidebarMode = "auto" | "pinned" | "collapsed";

export function sidebarIsPinned(mode: SidebarMode, articleOpen: boolean) {
  // Other pages always stay open. An article starts compact and may be pinned
  // manually for the current visit only.
  return !articleOpen || mode === "pinned";
}
