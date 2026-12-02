import { Bot, ClipboardCheck, FileWarning, LogOut, Users as UsersIcon } from "lucide-react";
import BrandMark, { BrandName } from "../../BrandMark";
import WorkspaceNavigation, { type WorkspaceNavItem } from "../../WorkspaceNavigation";
import Users from "./Users";
import type { AdminPage } from "../../types";
import { ErrorLog, Evaluations } from "./AdminReports";
import { Agents } from "./Agents";
import { EditorialCaseReview, editorialCaseHash } from "./EditorialCaseReview";
import { CalendarModelEvaluation } from "./CalendarModelEvaluation";
import { BrandCaseReview } from "./BrandCaseReview";
import "./admin.css";

const tabs: (WorkspaceNavItem & { id: AdminPage })[] = [
  { id: "users", name: "Người dùng", icon: UsersIcon },
  { id: "agents", name: "Quản lý agent", icon: Bot },
  { id: "errors", name: "Nhật ký lỗi", icon: FileWarning },
  { id: "evaluations", name: "Đánh giá UC", icon: ClipboardCheck },
];

export default function AdminWorkspace({ page, evaluationId, editorialCaseId, calendarMemory, brandReview, brandCaseId, username, navigate, onLogout, toast }: {
  page: AdminPage;
  evaluationId?: string;
  editorialCaseId?: string;
  calendarMemory?: boolean;
  brandReview?: boolean;
  brandCaseId?: string;
  username: string;
  navigate: (hash: string) => void;
  onLogout: () => void;
  toast: string;
}) {
  const title = tabs.find((tab) => tab.id === page)?.name;
  return (
    <div className="app-shell full-layout">
      <a className="skip-link" href="#admin-main" onClick={(event) => {
        event.preventDefault();
        document.getElementById("admin-main")?.focus();
      }}>Đến nội dung chính</a>
      <div className="main-shell">
        <header className="topbar admin-topbar">
          <div className="topbar-left">
            <button type="button" className="topbar-brand" aria-label="Folia · Quản trị"
              onClick={() => navigate("admin/users")}>
              <BrandMark />
              <span className="brand-text"><BrandName /></span>
            </button>
          </div>
          <WorkspaceNavigation tabs={tabs} activeId={page} onSelect={(id) => navigate(`admin/${id}`)} />
          <div className="topbar-right">
            <span className="admin-username">{username}</span>
            <button type="button" className="icon-button" title="Đăng xuất" aria-label="Đăng xuất" onClick={onLogout}>
              <LogOut size={17} />
            </button>
          </div>
        </header>
        <main id="admin-main" className={`main-content admin-content${editorialCaseId || calendarMemory || brandReview ? " admin-editorial-reader" : ""}`} tabIndex={-1}>
          <nav className="admin-breadcrumb" aria-label="Đường dẫn điều hướng">
            <span>Quản trị</span><span aria-hidden="true">/</span><span aria-current="page">{title}</span>
          </nav>
          {page === "users" && <Users username={username} />}
          {page === "agents" && <Agents />}
          {page === "errors" && <ErrorLog />}
          {page === "evaluations" && (editorialCaseId
            ? <EditorialCaseReview key={editorialCaseId} caseId={editorialCaseId}
                onSelect={(id) => navigate(editorialCaseHash(id))} />
            : brandReview && (evaluationId === "UC-01" || evaluationId === "UC-07")
              ? <BrandCaseReview uc={evaluationId} caseId={brandCaseId} onSelect={id => navigate(`admin/evaluations/${evaluationId}/doi-chieu/${id}`)} />
            : calendarMemory ? <CalendarModelEvaluation />
              : <Evaluations selected={evaluationId} onSelect={(id) => navigate(id ? `admin/evaluations/${id}` : "admin/evaluations")} />)}
          {toast && <p className="error-inline" role="alert">{toast}</p>}
        </main>
      </div>
    </div>
  );
}
