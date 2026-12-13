import {
  LogOut,
  Pencil,
  ShieldCheck,
  Building2,
} from "lucide-react";
import { useState } from "react";
import ProfileSettings from "./ProfileSettings";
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
  onAccountUpdated: (account: User) => void;
}

export default function Profile({
  user,
  newsroomRole,
  brand,
  onLogout,
  onAccountUpdated,
}: ProfileProps) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const displayName = user.displayName || user.username.charAt(0).toUpperCase() + user.username.slice(1);
  const role = newsroomRole ?? user.role;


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
              <span className="profile-username">@{user.accountCode || user.username}</span>
              <span className={`profile-role-badge role-${role}`}>
                <ShieldCheck size={14} />
                {roleLabels[role]}
              </span>
            </div>
          </div>

          <div className="profile-actions-row">
            <button type="button" className="button button-secondary" onClick={() => { setNotice(""); setSettingsOpen(true); }}>
              <Pencil size={15} aria-hidden="true" /> Cài đặt tài khoản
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
      </div>
      {notice && <p className="profile-settings-notice" role="status">{notice}</p>}
      {settingsOpen && <ProfileSettings user={user} onClose={() => setSettingsOpen(false)}
        onAccountSaved={updated => { onAccountUpdated(updated); setNotice("Đã lưu thông tin tài khoản."); }}
        onPasswordSaved={() => setNotice("Đã đổi mật khẩu. Các phiên đăng nhập khác đã kết thúc.")} />}
    </div>
  );
}
