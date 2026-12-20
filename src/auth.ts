export type Role = "writer" | "reviewer" | "admin" | "member" | "owner";
export type User = { username: string; displayName?: string; accountCode?: string; role: Role };

export const roleLabels: Record<Role | "editor_in_chief", string> = {
  writer: "Người viết bài",
  reviewer: "Người duyệt bài",
  admin: "Quản trị workspace",
  member: "Thành viên",
  owner: "Chủ tòa soạn",
  editor_in_chief: "Biên tập trưởng",
};
