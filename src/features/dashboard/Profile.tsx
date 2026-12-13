import {
  LogOut,
  HelpCircle,
  ShieldCheck,
  Building2,
  Keyboard,
} from "lucide-react";
import type { Brand as BrandType } from "../../types";
import { roleLabels, type User } from "../../auth";
import { PageHeading } from "../../components";
import type { NewsroomRole } from "../newsrooms/types";
import { AccountSecuritySettings } from '../public/PasswordSecurity';

export interface ProfileProps {
  user: User;
  newsroomRole?: NewsroomRole;
  brand?: BrandType;
  onLogout: () => void;
  onOpenHelp: () => void;
}

export default function Profile({
  user,
  newsroomRole,
  brand,
  onLogout,
  onOpenHelp,
}: ProfileProps) {
  const displayName = user.displayName || user.username.charAt(0).toUpperCase() + user.username.slice(1);
  const role = newsroomRole ?? user.role;
  const roleDescription = {
    member: "Bạn có thể tạo tòa soạn hoặc chia sẻ tên tài khoản để nhận lời mời.",
    owner: "Bạn quản lý thành viên, hồ sơ và quy trình duyệt của tòa soạn.",
    editor_in_chief: "Bạn có thể viết, duyệt và đăng bài trong tòa soạn.",
    reviewer: "Bạn đọc, đối chiếu bằng chứng và quyết định duyệt hoặc yêu cầu sửa bài.",
    writer: "Bạn soạn bản thảo, xem kết quả kiểm tra và gửi bài để duyệt.",
    admin: "Bạn quản lý các tài khoản trong không gian làm việc.",
  }[role];

  return (
    <div className="profile-page-container">
      <PageHeading title="Hồ sơ và tài khoản" />

      <div className="profile-grid">
        {/* User Account Card */}
        <div className="profile-card profile-user-card">
          <div className="profile-user-header">
            <div className="profile-avatar" aria-hidden="true">
              {displayName.charAt(0).toUpperCase()}
            </div>
            <div className="profile-user-titles">
              <h2>{displayName}</h2>
              <span className="profile-username">@{user.username}</span>
              <span className={`profile-role-badge role-${role}`}>
                <ShieldCheck size={14} />
                {roleLabels[role]}
              </span>
            </div>
          </div>
          <p className="profile-role-desc">{roleDescription}</p>

          <div className="profile-actions-row">
            <button
              type="button"
              className="button button-secondary"
              onClick={onOpenHelp}
            >
              <HelpCircle size={15} />
              <span>Hướng dẫn sử dụng</span>
            </button>
            <button
              type="button"
              className="button button-secondary profile-logout-button"
              onClick={onLogout}
            >
              <LogOut size={15} />
              <span>Đăng xuất</span>
            </button>
          </div>
        </div>

        {/* Workspace Card */}
        <div className="profile-security-panel"><AccountSecuritySettings /></div>
        {brand && <div className="profile-card profile-workspace-card">
          <div className="profile-card-header">
            <div className="profile-card-icon" aria-hidden="true">
              <Building2 size={18} />
            </div>
            <div>
              <h3>Không gian làm việc</h3>
              <p className="profile-card-subtitle">Thương hiệu và ngữ cảnh nội dung</p>
            </div>
          </div>

          <div className="profile-workspace-details">
            <div className="workspace-stat-item">
              <span className="workspace-stat-label">Tên thương hiệu</span>
              <strong className="workspace-stat-value">{brand.name}</strong>
            </div>
            {brand.tagline && (
              <div className="workspace-stat-item">
                <span className="workspace-stat-label">Định vị/Khẩu hiệu</span>
                <span className="workspace-stat-value">{brand.tagline}</span>
              </div>
            )}
            {brand.voice && (
              <div className="workspace-stat-item">
                <span className="workspace-stat-label">Giọng văn thương hiệu</span>
                <span className="workspace-stat-value">{brand.voice}</span>
              </div>
            )}
          </div>

        </div>}

        {/* Keyboard shortcuts & navigation reference */}
        {user.role !== "member" && <div className="profile-card profile-shortcuts-card">
          <div className="profile-card-header">
            <div className="profile-card-icon" aria-hidden="true">
              <Keyboard size={18} />
            </div>
            <div>
              <h3>Phím tắt và điều hướng</h3>
              <p className="profile-card-subtitle">Thao tác nhanh trên hệ thống</p>
            </div>
          </div>

          <ul className="profile-shortcut-list">
            <li>
              <span>Tìm bài viết trong workspace</span>
              <kbd>Ctrl K</kbd>
            </li>
            {(user.role === "writer" || user.role === "owner") && brand && (
              <li>
                <span>Tạo bài viết mới</span>
                <kbd>N</kbd>
              </li>
            )}
            <li>
              <span>Đóng hộp thoại trợ giúp</span>
              <kbd>Esc</kbd>
            </li>
          </ul>
        </div>}
      </div>
    </div>
  );
}
