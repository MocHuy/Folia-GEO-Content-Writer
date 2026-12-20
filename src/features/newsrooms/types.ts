export type NewsroomRole = "owner" | "writer" | "reviewer" | "editor_in_chief";

export interface Newsroom {
  id: string;
  name: string;
  owner: string;
  role: NewsroomRole;
  canPublish: boolean;
}

export function articleRole(role: NewsroomRole) {
  return role === "editor_in_chief" ? "owner" : role;
}
