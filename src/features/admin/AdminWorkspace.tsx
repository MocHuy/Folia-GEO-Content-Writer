import { Activity, Bot, ChevronRight, ClipboardCheck, FileWarning, LogOut, ScrollText, Users as UsersIcon } from "lucide-react";
import { AiUsage } from "./AiUsage";
import { AiUsageLog } from "./AiUsageLog";
import type { UsageRange } from "./usageFormat";
import { useState } from "react";
import BrandMark, { BrandName } from "../../BrandMark";
import WorkspaceNavigation, { type WorkspaceNavItem } from "../../WorkspaceNavigation";
import Users from "./Users";
import type { AdminPage } from "../../types";
import { ErrorLog, Evaluations } from "./AdminReports";
import { Agents } from "./Agents";
import { EditorialCaseReview, editorialCaseHash } from "./EditorialCaseReview";
import { CalendarModelEvaluation } from "./CalendarModelEvaluation";
import { BrandCaseReview } from "./BrandCaseReview";
import { Uc01Report } from "./Uc01Report";
import { Uc07Report } from "./Uc07Report";
import OperationLog from "../operations/OperationLog";
import { KnowledgeModelEvaluation } from "./KnowledgeModelEvaluation";
import { FactCheckEvaluation } from "./FactCheckEvaluation";
import "./admin.css";
import { Modal } from '../../components';
import { AccountSecuritySettings } from '../public/PasswordSecurity';

const tabs: (WorkspaceNavItem & { id: AdminPage })[] = [
  { id: "users", name: "Người dùng", icon: UsersIcon },
  { id: "agents", name: "Quản lý agent", icon: Bot },
  { id: "usage", name: "Sử dụng AI", icon: Activity },
  { id: "operations", name: "Nhật ký vận hành", icon: ScrollText },
  { id: "errors", name: "Nhật ký lỗi", icon: FileWarning },
  { id: "evaluations", name: "Đánh giá UC", icon: ClipboardCheck },
];

export default function AdminWorkspace({ page, usageLog, evaluationId, editorialCaseId, calendarMemory, factCheckReader, brandReview, brandCaseId, acceptance, username, navigate, onLogout, toast }: {
  page: AdminPage;
  usageLog?: boolean;
  evaluationId?: string;
  editorialCaseId?: string;
  calendarMemory?: boolean;
  factCheckReader?: boolean;
  brandReview?: boolean;
  brandCaseId?: string;
  acceptance?: string;
  username: string;
  navigate: (hash: string) => void;
  onLogout: () => void;
  toast: string;
}) {
  const title = tabs.find((tab) => tab.id === page)?.name;
  const [usageRange, setUsageRange] = useState<UsageRange>("24h");
  const [securityOpen, setSecurityOpen] = useState(false);
  const readingUsageLog = page === "usage" && usageLog;
  return (
    <div className="app-shell full-layout">
      <Modal open={securityOpen} onOpenChange={setSecurityOpen} title="Bảo mật tài khoản">
        <AccountSecuritySettings hideHeading />
      </Modal>
      <a className="skip-link" href="#admin-main" onClick={(event) => {
        event.preventDefault();
        document.getElementById("admin-main")?.focus();
      }}>Đến nội dung chính</a>
      <div className="main-shell">
        <header className="topbar admin-topbar">
          <div className="topbar-left">
            <button type="button" className="topbar-brand" aria-label="Folia, quản trị"
              onClick={() => navigate("admin/users")}>
              <BrandMark />
              <span className="brand-text"><BrandName /></span>
            </button>
          </div>
          <WorkspaceNavigation tabs={tabs} activeId={page} onSelect={(id) => navigate(`admin/${id}`)} />
          <div className="topbar-right">
            <span className="admin-username">{username}</span>
            <button type="button" className="button button-secondary" onClick={() => setSecurityOpen(true)}>Bảo mật tài khoản</button>
            <button type="button" className="icon-button" title="Đăng xuất" aria-label="Đăng xuất" onClick={onLogout}>
              <LogOut size={17} />
            </button>
          </div>
        </header>
        <main id="admin-main" className={`main-content admin-content${editorialCaseId || calendarMemory || brandReview || factCheckReader || acceptance != null ? " admin-editorial-reader" : ""}${page === "usage" ? " admin-usage-content" : ""}`} tabIndex={-1}>
          <nav className="admin-breadcrumb" aria-label="Đường dẫn điều hướng">
            <span>Quản trị</span><ChevronRight size={12} aria-hidden="true" />
            {readingUsageLog ? <><a href="#admin/usage">{title}</a><ChevronRight size={12} aria-hidden="true" />
              <span aria-current="page">Nhật ký lượt gọi</span></> : <span aria-current="page">{title}</span>}
          </nav>
          {page === "users" && <Users username={username} />}
          {page === "agents" && <Agents />}
          {page === "usage" && (readingUsageLog
            ? <AiUsageLog range={usageRange} onRange={setUsageRange} />
            : <AiUsage range={usageRange} onRange={setUsageRange} />)}
          {page === "operations" && <OperationLog />}
          {page === "errors" && <ErrorLog />}
          {page === "evaluations" && (editorialCaseId
            ? <EditorialCaseReview key={editorialCaseId} caseId={editorialCaseId}
                onSelect={(id) => navigate(editorialCaseHash(id))} />
            : acceptance != null && evaluationId === "UC-01" ? <Uc01Report path={acceptance} navigate={navigate} />
            : acceptance != null && evaluationId === "UC-07" ? <Uc07Report path={acceptance} navigate={navigate} />
            : brandReview && (evaluationId === "UC-01" || evaluationId === "UC-07")
              ? <BrandCaseReview uc={evaluationId} caseId={brandCaseId} onSelect={id => navigate(`admin/evaluations/${evaluationId}/doi-chieu/${id}`)} />
            : evaluationId === "UC-02" || evaluationId === "UC-04" ? <section className="admin-knowledge-evaluation">
                <h1 className="sr-only">{evaluationId === "UC-02" ? "Đánh giá tìm nguồn UC2" : "Đánh giá kiểm chứng UC4"}</h1>
                <a className="text-link" href="#admin/evaluations">← Danh sách use case</a>
                {evaluationId === "UC-02" ? <KnowledgeModelEvaluation /> : <FactCheckEvaluation key={factCheckReader ? "reader" : "evaluation"} reader={factCheckReader} />}
              </section>
            : calendarMemory ? <CalendarModelEvaluation />
              : <Evaluations selected={evaluationId} onSelect={(id) => navigate(id ? `admin/evaluations/${id}` : "admin/evaluations")} />)}
          {toast && <p className="error-inline" role="alert">{toast}</p>}
        </main>
      </div>
    </div>
  );
}
