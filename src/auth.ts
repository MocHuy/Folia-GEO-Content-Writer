export type Role = "writer" | "reviewer" | "admin" | "member" | "owner";
export type User = { username: string; role: Role };

export const roleLabels: Record<Role, string> = {
  writer: "Người viết bài",
  reviewer: "Người duyệt bài",
  admin: "Quản trị workspace",
  member: "Thành viên",
  owner: "Chủ tòa soạn",
};
