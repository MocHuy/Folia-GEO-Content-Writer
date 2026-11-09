import {
  LogOut,
  HelpCircle,
  Sparkles,
  ShieldCheck,
  Building2,
  ExternalLink,
  Keyboard,
} from "lucide-react";
import type { Brand as BrandType } from "../types";
import { roleLabels, type User } from "../auth";
import { PageHeading } from "../components";

export interface ProfileProps {
  user: User;
  brand: BrandType;
  onLogout: () => void;
  onOpenHelp: () => void;
  onNavigate: (page: string) => void;
}

export default function Profile({
  user,
  brand,
  onLogout,
  onOpenHelp,
  onNavigate,
}: ProfileProps) {
  const displayName = user.username.charAt(0).toUpperCase() + user.username.slice(1);
  const roleDescription =
    user.role === "reviewer"
      ? "Người duyệt bài: đọc và đối chiếu bằng chứng, duyệt hoặc trả sửa bài viết lên trang thử nghiệm local."
      : user.role === "writer"
        ? "Biên tập viên: soạn thảo bài viết mới, gắn thẻ dữ liệu mẫu/AI và gửi yêu cầu kiểm tra nội dung."
        : "Quản trị viên: quản trị danh sách tài khoản, điều chỉnh hồ sơ thương hiệu và kiểm soát tích hợp.";

  return (
    <div className="profile-page-container">
      <PageHeading title="Hồ sơ & Tài khoản" />

      <div className="profile-grid">
        {/* User Account Card */}
        <div className="profile-card profile-user-card">
          <div className="profile-user-header">
            <div className="profile-avatar" aria-hidden="true">
              {user.username.charAt(0).toUpperCase()}
            </div>
            <div className="profile-user-titles">
              <h2>{displayName}</h2>
              <span className="profile-username">@{user.username}</span>
              <span className={`profile-role-badge role-${user.role}`}>
                <ShieldCheck size={14} />
                {roleLabels[user.role] || user.role}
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
        <div className="profile-card profile-workspace-card">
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
              <strong className="workspace-stat-value">{brand.name || "Hiên Trà"}</strong>
            </div>
            {brand.tagline && (
              <div className="workspace-stat-item">
                <span className="workspace-stat-label">Định vị / Khẩu hiệu</span>
                <span className="workspace-stat-value">{brand.tagline}</span>
              </div>
            )}
            {brand.voice && (
              <div className="workspace-stat-item">
                <span className="workspace-stat-label">Giọng văn thương hiệu</span>
                <span className="workspace-stat-value">{brand.voice}</span>
              </div>
            )}
            <div className="workspace-stat-item">
              <span className="workspace-stat-label">Trạng thái lưu trữ</span>
              <span className="workspace-stat-value">Cơ sở dữ liệu máy cục bộ (SQLite)</span>
            </div>
          </div>

          <div className="profile-card-footer">
            <button
              type="button"
              className="button button-secondary"
              onClick={() => onNavigate("brand")}
            >
              <Sparkles size={14} />
              <span>Cấu hình thương hiệu</span>
              <ExternalLink size={13} />
            </button>
          </div>
        </div>

        {/* Keyboard shortcuts & navigation reference */}
        <div className="profile-card profile-shortcuts-card">
          <div className="profile-card-header">
            <div className="profile-card-icon" aria-hidden="true">
              <Keyboard size={18} />
            </div>
            <div>
              <h3>Phím tắt & Điều hướng</h3>
              <p className="profile-card-subtitle">Thao tác nhanh trên hệ thống</p>
            </div>
          </div>

          <ul className="profile-shortcut-list">
            <li>
              <span>Tìm bài viết trong workspace</span>
              <kbd>Ctrl K</kbd>
            </li>
            {user.role === "writer" && (
              <li>
                <span>Tạo bài viết mới</span>
                <kbd>N</kbd>
              </li>
            )}
            <li>
              <span>Chuyển đổi giữa các tab điều hướng</span>
              <div className="shortcut-keys">
                <kbd>←</kbd>
                <kbd>→</kbd>
              </div>
            </li>
            <li>
              <span>Về tab đầu tiên / tab cuối cùng</span>
              <div className="shortcut-keys">
                <kbd>Home</kbd>
                <kbd>End</kbd>
              </div>
            </li>
            <li>
              <span>Đóng hộp thoại trợ giúp / popup</span>
              <kbd>Esc</kbd>
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
}
