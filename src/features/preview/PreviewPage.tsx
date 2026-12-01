import { useState } from "react";
import "./preview.css";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Code2,
  ExternalLink,
  FileCheck2,
  FileEdit,
  FileText,
  Globe,
  HelpCircle,
  Layers,
  Lock,
  RotateCcw,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Users,
  XCircle,
} from "lucide-react";
import {
  mockBrandProfile,
  mockEditorChecklist,
  mockPreviewArticles,
  mockPromptSet,
  mockUsers,
  mockVisibilityComparison,
  type PreviewArticle,
} from "./mockPreviewData";

import { Modal } from "../../components";
import WriterPreview from "./WriterPreview";

export default function PreviewPage({
  navigate,
  initialRole = "writer",
}: {
  navigate: (hash: string) => void;
  initialRole?: "writer" | "reviewer" | "admin";
}) {
  const [activeTab, setActiveTab] = useState<
    "overview" | "writer" | "reviewer" | "admin" | "uc01" | "uc05_06" | "uc07" | "uc10" | "backend" | "n4"
  >(initialRole);

  // Writer state
  const [writerFilter, setWriterFilter] = useState<string>("all");
  const [writerArticles, setWriterArticles] = useState(mockPreviewArticles);
  const [withdrawnNotice, setWithdrawnNotice] = useState<string>("");

  // Reviewer state
  const [reviewerSelectedArticle, setReviewerSelectedArticle] =
    useState<PreviewArticle>(mockPreviewArticles[1]);
  const [reviewerActionModal, setReviewerActionModal] = useState<
    "approve" | "reject" | "publish" | null
  >(null);
  const [rejectReasonInput, setRejectReasonInput] = useState("");
  const [reviewerDecisionLog, setReviewerDecisionLog] = useState<string[]>([]);

  // Admin state
  const [selfApprovalPolicy, setSelfApprovalPolicy] = useState(false); // false = off for demo, true = strict
  const [usersList, setUsersList] = useState(mockUsers);
  const [newUserModal, setNewUserModal] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newDisplayName, setNewDisplayName] = useState("");
  const [newRole, setNewRole] = useState<"writer" | "reviewer" | "admin">("writer");

  // UC-01 state
  const [promptIntentFilter, setPromptIntentFilter] = useState<string>("all");
  const [promptTopicFilter, setPromptTopicFilter] = useState<string>("all");

  // UC-07 state
  const [jobProgress, setJobProgress] = useState(56);
  const [jobRunning, setJobRunning] = useState(false);

  // Handlers for Writer
  const handleWithdraw = (articleId: string) => {
    setWriterArticles((prev) =>
      prev.map((a) =>
        a.id === articleId ? { ...a, status: "draft" } : a,
      ),
    );
    setWithdrawnNotice(
      `Đã rút bản ${articleId} về bản nháp để sửa. Lần gửi duyệt trước đã đóng, reviewer không thể duyệt bản cũ.`,
    );
    setTimeout(() => setWithdrawnNotice(""), 6000);
  };

  const handleSendToReview = (articleId: string) => {
    setWriterArticles((prev) =>
      prev.map((a) =>
        a.id === articleId ? { ...a, status: "review_pending" } : a,
      ),
    );
    setWithdrawnNotice(
      `Đã bàn giao bản thảo ${articleId} cho reviewer. Bản gửi duyệt đã được snapshot cố định.`,
    );
    setTimeout(() => setWithdrawnNotice(""), 6000);
  };

  // Handlers for Reviewer
  const handleApproveArticle = () => {
    setReviewerDecisionLog((prev) => [
      `[${new Date().toLocaleTimeString("vi-VN")}] Trần Văn Minh (Reviewer) đã DUYỆT bản v${reviewerSelectedArticle.contentVersion} (${reviewerSelectedArticle.id})`,
      ...prev,
    ]);
    setReviewerActionModal(null);
  };

  const handleRejectArticle = () => {
    if (!rejectReasonInput.trim()) return;
    setReviewerDecisionLog((prev) => [
      `[${new Date().toLocaleTimeString("vi-VN")}] Trần Văn Minh (Reviewer) YÊU CẦU SỬA bản v${reviewerSelectedArticle.contentVersion} (${reviewerSelectedArticle.id}). Lý do: "${rejectReasonInput}"`,
      ...prev,
    ]);
    setRejectReasonInput("");
    setReviewerActionModal(null);
  };

  // Filtered prompts for UC-01
  const filteredPrompts = mockPromptSet.filter((p) => {
    const matchIntent = promptIntentFilter === "all" || p.intent === promptIntentFilter;
    const matchTopic = promptTopicFilter === "all" || p.topic === promptTopicFilter;
    return matchIntent && matchTopic;
  });

  return (
    <div className="preview-container">
      {/* Dev Environment Notice Banner */}
      <div className="preview-banner" role="region" aria-label="Thông báo xem trước">
        <div className="preview-banner-content">
          <span className="preview-badge">Xem trước giao diện</span>
          <div>
            <strong>Mô hình 3 Vai trò & 8 Use Case nghiệp vụ</strong>
            <p>
              Bản xem trước dùng dữ liệu mẫu tách biệt để nhóm 5 người thống nhất luồng nghiệp vụ trước khi phân chia backend/agent.
              Không ghi vào database SQLite và không gọi API có tác động.
            </p>
          </div>
        </div>
        <button
          className="button button-secondary button-sm"
          onClick={() => navigate("articles")}
          title="Quay lại danh sách bài viết đang hoạt động"
        >
          Về ứng dụng chính <ArrowRight size={14} />
        </button>
      </div>

      {/* Main Tab Navigation for Preview Modes */}
      <div className="preview-tabs-container">
        <div className="preview-tabs" role="tablist">
          <button role="tab" aria-selected={activeTab === "n4"} className={activeTab === "n4" ? "active" : ""} onClick={() => setActiveTab("n4")}>N4 · Writer/GEO/Editor</button>
          <button
            role="tab"
            aria-selected={activeTab === "overview"}
            className={activeTab === "overview" ? "active" : ""}
            onClick={() => setActiveTab("overview")}
          >
            <Layers size={15} />
            Tổng quan 8 Use Case
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "writer"}
            className={activeTab === "writer" ? "active" : ""}
            onClick={() => setActiveTab("writer")}
          >
            <FileEdit size={15} />
            Vai trò: Writer (Người viết)
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "reviewer"}
            className={activeTab === "reviewer" ? "active" : ""}
            onClick={() => setActiveTab("reviewer")}
          >
            <FileCheck2 size={15} />
            Vai trò: Reviewer (Người duyệt và Xuất bản)
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "admin"}
            className={activeTab === "admin" ? "active" : ""}
            onClick={() => setActiveTab("admin")}
          >
            <Users size={15} />
            Vai trò: Admin (Quản trị workspace)
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "uc01"}
            className={activeTab === "uc01" ? "active" : ""}
            onClick={() => setActiveTab("uc01")}
          >
            <Sparkles size={15} />
            UC-01: Phân tích Brand và PromptSet
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "uc05_06"}
            className={activeTab === "uc05_06" ? "active" : ""}
            onClick={() => setActiveTab("uc05_06")}
          >
            <ShieldCheck size={15} />
            UC-05 và 06: Editor và JSON-LD
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "uc07"}
            className={activeTab === "uc07" ? "active" : ""}
            onClick={() => setActiveTab("uc07")}
          >
            <Globe size={15} />
            UC-07: Đo AI Visibility
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "uc10"}
            className={activeTab === "uc10" ? "active" : ""}
            onClick={() => setActiveTab("uc10")}
          >
            <ExternalLink size={15} />
            UC-10: Cổng xuất bản WordPress
          </button>
          <button
            role="tab"
            aria-selected={activeTab === "backend"}
            className={activeTab === "backend" ? "active" : ""}
            onClick={() => setActiveTab("backend")}
          >
            <Code2 size={15} />
            Phân công Backend 5 người
          </button>
        </div>
      </div>

      {withdrawnNotice && (
        <div className="warning-banner" role="status">
          <AlertCircle size={16} />
          <span>{withdrawnNotice}</span>
        </div>
      )}

      {activeTab === "n4" && <WriterPreview />}

      {/* 1. OVERVIEW OF 8 USE CASES */}
      {activeTab === "overview" && (
        <div className="preview-section">
          <div className="preview-hero">
            <h2>Mô hình kiến trúc 8 Use Case trọng tâm</h2>
            <p>
              Đối chiếu trực tiếp với yêu cầu đề tài môn học và tài liệu <code>09-giao-dien-ba-actor.md</code>.
              Hệ thống được thiết kế theo mô hình luồng khép kín từ Nghiên cứu brief → Viết bài GEO → Fact-checker → Editor chấm điểm → JSON-LD → Đo AI Visibility → Duyệt và Xuất bản CMS.
            </p>
          </div>

          <div className="uc-grid">
            <div className="uc-card" onClick={() => setActiveTab("uc01")}>
              <div className="uc-header">
                <span className="uc-tag">K1 - Model</span>
                <h3>UC-01: Phân tích thương hiệu và PromptSet</h3>
              </div>
              <p>Chuẩn hóa Brief thành BrandProfile có truy nguyên provenance, phát hiện thông tin thiếu, và sinh tập ≥30 prompt đa intent.</p>
              <span className="text-link">Xem bản mô phỏng <ArrowRight size={13} /></span>
            </div>

            <div className="uc-card" onClick={() => navigate("knowledge")}>
              <div className="uc-header">
                <span className="uc-tag">K2, K3 - RAG</span>
                <h3>UC-02: Nghiên cứu nguồn và Kho tri thức</h3>
              </div>
              <p>Thu thập nguồn web qua Tavily, lưu trữ snapshot bất biến, trích xuất text và kiểm tra allowlist/robots.</p>
              <span className="text-link">Xem trang Nguồn đang chạy <ArrowRight size={13} /></span>
            </div>

            <div className="uc-card" onClick={() => navigate("articles/new")}>
              <div className="uc-header">
                <span className="uc-tag">K1, K2 - Writing</span>
                <h3>UC-03: Dàn ý và Viết bài GEO</h3>
              </div>
              <p>Tạo dàn ý answer-first, bảng so sánh và viết bài 800-2.000 từ có trích dẫn nguồn citation chuẩn xác.</p>
              <span className="text-link">Xem trang Tạo bài đang chạy <ArrowRight size={13} /></span>
            </div>

            <div className="uc-card" onClick={() => setActiveTab("reviewer")}>
              <div className="uc-header">
                <span className="uc-tag">K3, K6, K7 - FactCheck</span>
                <h3>UC-04: Fact-checker độc lập</h3>
              </div>
              <p>Tách khẳng định (claims), đối chiếu từng câu với đoạn trích nguồn snapshot và gán nhãn supported/contradicted/unverifiable.</p>
              <span className="text-link">Xem màn kiểm chứng <ArrowRight size={13} /></span>
            </div>

            <div className="uc-card" onClick={() => setActiveTab("uc05_06")}>
              <div className="uc-header">
                <span className="uc-tag">K6, K7 - Verification</span>
                <h3>UC-05: Editor SEO-GEO độc lập</h3>
              </div>
              <p>Checklist ≥15 tiêu chí (SEO nền, GEO, Brand, Tuân thủ), phân biệt luật code tất định vs LLM-as-judge có rubric.</p>
              <span className="text-link">Xem checklist và điểm <ArrowRight size={13} /></span>
            </div>

            <div className="uc-card" onClick={() => setActiveTab("uc05_06")}>
              <div className="uc-header">
                <span className="uc-tag">K1, K7 - Schema</span>
                <h3>UC-06: Sinh schema JSON-LD</h3>
              </div>
              <p>Sinh tự động Article, FAQPage (khớp nguyên văn), HowTo, Organization; kiểm tra cú pháp và schema.org validator.</p>
              <span className="text-link">Xem mã JSON-LD <ArrowRight size={13} /></span>
            </div>

            <div className="uc-card" onClick={() => setActiveTab("uc07")}>
              <div className="uc-header">
                <span className="uc-tag">K2, K4, K7 - Measurement</span>
                <h3>UC-07: Đo AI Visibility trước và sau</h3>
              </div>
              <p>Mô phỏng answer engine trên mini-web snapshot, đo 5 chỉ số (Mentions, Citations, SoV, Sentiment, Prominence) có mean/std.</p>
              <span className="text-link">Xem bảng so sánh 5 chỉ số <ArrowRight size={13} /></span>
            </div>

            <div className="uc-card" onClick={() => setActiveTab("uc10")}>
              <div className="uc-header">
                <span className="uc-tag">K5, K8 - Workflow/CMS</span>
                <h3>UC-10: Duyệt và xuất bản WordPress</h3>
              </div>
              <p>Gate an toàn server, kiểm tra phiên bản revision hash, allowlist website, idempotent retry và lưu audit log đầy đủ.</p>
              <span className="text-link">Xem luồng xuất bản <ArrowRight size={13} /></span>
            </div>
          </div>
        </div>
      )}

      {/* 2. WRITER ROLE VIEW */}
      {activeTab === "writer" && (
        <div className="preview-section">
          <div className="preview-role-header">
            <div>
              <h2>Không gian làm việc của Người viết bài (Writer)</h2>
              <p className="text-muted">
                Tài khoản: <strong>Nguyễn Thị Lan (`writer_lan`)</strong> · Quyền: Tạo bài, sửa bản thảo của mình, xem góp ý trả bài, gửi duyệt và rút bài về sửa.
                (Không có quyền tự duyệt bài).
              </p>
            </div>
            <button className="button button-primary" onClick={() => navigate("articles/new")}>
              + Tạo bài viết mới
            </button>
          </div>

          <div className="writer-table-box">
            <div className="writer-filter-tabs">
              <button
                className={writerFilter === "all" ? "active" : ""}
                onClick={() => setWriterFilter("all")}
              >
                Tất cả ({writerArticles.length})
              </button>
              <button
                className={writerFilter === "changes_requested" ? "active" : ""}
                onClick={() => setWriterFilter("changes_requested")}
              >
                Cần sửa (
                {writerArticles.filter((a) => a.status === "changes_requested").length}
                )
              </button>
              <button
                className={writerFilter === "review_pending" ? "active" : ""}
                onClick={() => setWriterFilter("review_pending")}
              >
                Đang chờ duyệt (
                {writerArticles.filter((a) => a.status === "review_pending").length}
                )
              </button>
              <button
                className={writerFilter === "draft" ? "active" : ""}
                onClick={() => setWriterFilter("draft")}
              >
                Bản nháp ({writerArticles.filter((a) => a.status === "draft").length})
              </button>
            </div>

            <table className="preview-table">
              <thead>
                <tr>
                  <th>Bài viết</th>
                  <th>Phiên bản</th>
                  <th>Trạng thái biên tập</th>
                  <th>Việc cần làm/Góp ý</th>
                  <th>Cập nhật</th>
                  <th>Thao tác Writer</th>
                </tr>
              </thead>
              <tbody>
                {writerArticles
                  .filter((a) => writerFilter === "all" || a.status === writerFilter)
                  .map((art) => (
                    <tr key={art.id}>
                      <td>
                        <strong>{art.title}</strong>
                        <div className="text-small text-muted">
                          Từ khóa: {art.keyword} · {art.wordCount} từ
                        </div>
                      </td>
                      <td>
                        <span className="version-pill">v{art.contentVersion}</span>
                        {art.hasRevisions && (
                          <div className="text-small text-muted">Đang sửa bản mới</div>
                        )}
                      </td>
                      <td>
                        {art.status === "review_pending" && (
                          <span className="status-tag status-review">Chờ Reviewer duyệt</span>
                        )}
                        {art.status === "changes_requested" && (
                          <span className="status-tag status-attention">Reviewer yêu cầu sửa</span>
                        )}
                        {art.status === "draft" && (
                          <span className="status-tag status-draft">Bản nháp</span>
                        )}
                        {art.status === "published" && (
                          <span className="status-tag status-ready">Đã xuất bản</span>
                        )}
                      </td>
                      <td>
                        {art.reviewFeedback ? (
                          <div className="feedback-box">
                            <strong>{art.reviewFeedback.reviewerName}:</strong>
                            <p>"{art.reviewFeedback.reason}"</p>
                          </div>
                        ) : art.status === "review_pending" ? (
                          <span className="text-muted text-small">Đã snapshot gửi reviewer lúc {art.updatedAt}</span>
                        ) : (
                          <span className="text-muted text-small">Tiếp tục hoàn thiện nội dung</span>
                        )}
                      </td>
                      <td className="text-small">{art.updatedAt}</td>
                      <td>
                        <div className="action-buttons-group">
                          {art.status === "review_pending" && (
                            <button
                              className="button button-secondary button-sm"
                              onClick={() => handleWithdraw(art.id)}
                              title="Rút bài về sửa nếu reviewer chưa đưa ra quyết định"
                            >
                              <RotateCcw size={13} /> Rút về sửa
                            </button>
                          )}
                          {(art.status === "draft" || art.status === "changes_requested") && (
                            <button
                              className="button button-primary button-sm"
                              onClick={() => handleSendToReview(art.id)}
                            >
                              <Send size={13} /> Gửi duyệt bản v{art.contentVersion}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>

          <div className="backend-requirements-callout">
            <div className="callout-title">
              <Code2 size={16} /> Backend Contract cần có cho Writer:
            </div>
            <ul>
              <li>
                <code>POST /api/articles/:id/submit-review</code>: Đóng băng revision hiện tại, lưu hash snapshot bất biến, gán tác giả <code>created_by</code> thật, chuyển hàng chờ Reviewer.
              </li>
              <li>
                <code>POST /api/articles/:id/withdraw</code>: Rút bản gửi duyệt nếu chưa có quyết định, loại khỏi hàng chờ reviewer, cho phép writer sửa tạo revision mới.
              </li>
              <li>
                Lưu <code>reviewFeedback</code> có cấu trúc gồm: người trả bài, thời điểm, lý do bắt buộc và vị trí đoạn/khẳng định cần điều chỉnh.
              </li>
            </ul>
          </div>
        </div>
      )}

      {/* 3. REVIEWER ROLE VIEW */}
      {activeTab === "reviewer" && (
        <div className="preview-section">
          <div className="preview-role-header">
            <div>
              <h2>Không gian làm việc của Người duyệt và Xuất bản (Reviewer)</h2>
              <p className="text-muted">
                Tài khoản: <strong>Trần Văn Minh (`reviewer_minh`)</strong> · Quyền: Xem hàng chờ, đọc bản thảo chỉ đọc, đối chiếu bằng chứng, trả bài kèm lý do, duyệt và quyết định xuất bản WordPress.
                (Không sửa trực tiếp nội dung trong lúc duyệt).
              </p>
            </div>
          </div>

          {reviewerDecisionLog.length > 0 && (
            <div className="decision-log-box">
              <strong>Nhật ký quyết định phiên làm việc hiện tại:</strong>
              <ul>
                {reviewerDecisionLog.map((log, idx) => (
                  <li key={idx}>{log}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="reviewer-layout">
            {/* Left: Article selection & Inspection */}
            <div className="reviewer-main">
              <div className="reviewer-selector-bar" style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 12, padding: "8px 12px", background: "var(--color-bg)", borderRadius: 6, border: "1px solid var(--color-border)" }}>
                <label htmlFor="reviewer-art-select" style={{ fontSize: 13, fontWeight: 500, color: "var(--color-text-muted)" }}>
                  Chọn bản trong hàng chờ duyệt:
                </label>
                <select
                  id="reviewer-art-select"
                  className="preview-select"
                  style={{ flex: 1, padding: "4px 8px", borderRadius: 4, border: "1px solid var(--color-border)", fontSize: 13 }}
                  value={reviewerSelectedArticle.id}
                  onChange={(e) => {
                    const found = mockPreviewArticles.find((a) => a.id === e.target.value);
                    if (found) setReviewerSelectedArticle(found);
                  }}
                >
                  {mockPreviewArticles.map((art) => (
                    <option key={art.id} value={art.id}>
                      [{art.id}] {art.title} (v{art.contentVersion} · {art.status})
                    </option>
                  ))}
                </select>
              </div>

              <div className="reviewer-toolbar">

                <div>
                  <h3>{reviewerSelectedArticle.title}</h3>
                  <div className="article-meta">
                    <span>Tác giả: <strong>{reviewerSelectedArticle.author}</strong></span>
                    <span>·</span>
                    <span>Bản gửi duyệt: <strong>v{reviewerSelectedArticle.contentVersion}</strong></span>
                    <span>·</span>
                    <span>Hash snapshot: <code>{reviewerSelectedArticle.revisionHash}</code></span>
                  </div>
                </div>
                <div className="reviewer-actions-bar">
                  <button
                    className="button button-secondary"
                    onClick={() => setReviewerActionModal("reject")}
                  >
                    <RotateCcw size={14} /> Trả bài sửa
                  </button>
                  <button
                    className="button button-primary"
                    onClick={() => setReviewerActionModal("publish")}
                  >
                    <CheckCircle2 size={14} /> Duyệt và Xuất bản WordPress
                  </button>
                </div>
              </div>

              {/* Read-only Draft Preview */}
              <div className="readonly-draft-paper">
                <div className="readonly-badge">
                  <Lock size={13} /> Bản thảo chỉ đọc (Read-only) · Snapshot đã khóa không thể sửa trực tiếp
                </div>
                <h4>Giới thiệu và tác dụng chính</h4>
                <p>
                  Trà thảo mộc từ hoa cúc, tâm sen và hoa nhài chứa hàm lượng flavonoid và hợp chất apigenin tự nhiên, giúp làm dịu hệ thần kinh trung ương và cải thiện chất lượng giấc ngủ mà không gây phụ thuộc.
                  Nhiệt độ nước hãm lý tưởng dao động từ 85°C đến 90°C trong thời gian 3-5 phút.
                </p>

                <h4>Bảng so sánh thời gian và hoạt chất</h4>
                <table className="mini-table">
                  <thead>
                    <tr>
                      <th>Loại hoa thảo mộc</th>
                      <th>Nhiệt độ nước</th>
                      <th>Thời gian hãm</th>
                      <th>Tác dụng nổi bật</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>Hoa cúc vàng hữu cơ</td>
                      <td>90°C</td>
                      <td>4 phút</td>
                      <td>Dịu thần kinh, thanh nhiệt</td>
                    </tr>
                    <tr>
                      <td>Nụ hoa nhài sấy lạnh</td>
                      <td>85°C</td>
                      <td>3 phút</td>
                      <td>Thư giãn, an thần nhẹ</td>
                    </tr>
                  </tbody>
                </table>

                <h4>Câu hỏi thường gặp (FAQ)</h4>
                <p>
                  <strong>Hỏi:</strong> Nên uống trà thảo mộc giảm căng thẳng vào thời điểm nào trong ngày?<br />
                  <strong>Đáp:</strong> Thời điểm tốt nhất là khoảng 30-45 phút sau bữa tối hoặc trước khi đi ngủ 1 tiếng để cơ thể thư giãn sâu mà không ảnh hưởng hệ tiêu hóa.
                </p>
              </div>
            </div>

            {/* Right: Verification gates panel */}
            <aside className="reviewer-sidebar">
              <div className="gate-box">
                <h4>Điều kiện kiểm chứng (Quality Gates)</h4>
                <div className="gate-item pass">
                  <CheckCircle2 size={16} />
                  <div>
                    <strong>1. Fact-checker: Đạt</strong>
                    <p>12/12 khẳng định có bằng chứng nguồn đối chiếu.</p>
                  </div>
                </div>

                <div className="gate-item pass">
                  <CheckCircle2 size={16} />
                  <div>
                    <strong>2. Editor Review: Đạt (84/100)</strong>
                    <p>16/16 quy tắc đạt, 0 lỗi tuân thủ (compliance).</p>
                  </div>
                </div>

                <div className="gate-item pass">
                  <CheckCircle2 size={16} />
                  <div>
                    <strong>3. Schema JSON-LD: Hợp lệ</strong>
                    <p>Đã sinh Article, FAQPage, Organization.</p>
                  </div>
                </div>

                <div className="gate-item pass">
                  <CheckCircle2 size={16} />
                  <div>
                    <strong>4. Website đích WordPress: Cho phép</strong>
                    <p>Site nằm trong allowlist đã kết nối.</p>
                  </div>
                </div>
              </div>

              <div className="destination-preview-card">
                <h4>Đích xuất bản CMS</h4>
                <div className="text-small">
                  <div>Website: <strong>{reviewerSelectedArticle.destination.siteName}</strong></div>
                  <div>URL đích dự kiến: <a href="#url" onClick={(e) => e.preventDefault()}>{reviewerSelectedArticle.destination.expectedUrl}</a></div>
                  <div>Hành động: <span className="action-pill">{reviewerSelectedArticle.destination.targetAction}</span></div>
                </div>
              </div>
            </aside>
          </div>

          {/* Modal for Reject / Request changes */}
          <Modal
            open={reviewerActionModal === "reject"}
            onOpenChange={(open) => !open && setReviewerActionModal(null)}
            title="Trả bài yêu cầu tác giả chỉnh sửa"
            description="Lý do trả bài là bắt buộc và sẽ được gửi trực tiếp vào bảng công việc của Người viết."
          >
            <div className="form-stack">
              <label>
                Lý do yêu cầu sửa (Bắt buộc) <span className="required">*</span>
                <textarea
                  rows={4}
                  value={rejectReasonInput}
                  onChange={(e) => setRejectReasonInput(e.target.value)}
                  placeholder="Nêu cụ thể câu, đoạn trích hoặc quy tắc chưa đạt để tác giả sửa…"
                />
              </label>
              <div className="modal-actions">
                <button className="button button-secondary" onClick={() => setReviewerActionModal(null)}>
                  Hủy
                </button>
                <button
                  className="button button-primary"
                  onClick={handleRejectArticle}
                  disabled={!rejectReasonInput.trim()}
                >
                  Xác nhận trả bài
                </button>
              </div>
            </div>
          </Modal>

          {/* Modal for Publish / Approve */}
          <Modal
            open={reviewerActionModal === "publish"}
            onOpenChange={(open) => !open && setReviewerActionModal(null)}
            title="Xác nhận duyệt và Xuất bản WordPress"
            description={`Bạn đang phê duyệt và quyết định xuất bản bản v${reviewerSelectedArticle.contentVersion}.`}
          >
            <div className="form-stack">
              <div className="publish-confirm-details">
                <div><strong>Tiêu đề:</strong> {reviewerSelectedArticle.title}</div>
                <div><strong>Tác giả:</strong> {reviewerSelectedArticle.author}</div>
                <div><strong>Revision Hash:</strong> <code>{reviewerSelectedArticle.revisionHash}</code></div>
                <div><strong>Website đích:</strong> {reviewerSelectedArticle.destination.siteUrl}</div>
                <div><strong>URL bài viết:</strong> {reviewerSelectedArticle.destination.expectedUrl}</div>
              </div>
              <div className="alert-box-info">
                <UserCheck size={16} />
                <span>
                  Quyết định sẽ được ghi nhận với người duyệt là <strong>Trần Văn Minh</strong>.
                  Bài sẽ được gửi tới WordPress qua REST API với cơ chế chống lặp (idempotent).
                </span>
              </div>
              <div className="modal-actions">
                <button className="button button-secondary" onClick={() => setReviewerActionModal(null)}>
                  Đóng
                </button>
                <button className="button button-primary" onClick={handleApproveArticle}>
                  Xác nhận duyệt và Gửi xuất bản
                </button>
              </div>
            </div>
          </Modal>
        </div>
      )}

      {/* 4. ADMIN ROLE VIEW */}
      {activeTab === "admin" && (
        <div className="preview-section">
          <div className="preview-role-header">
            <div>
              <h2>Quản trị không gian làm việc (Workspace Admin)</h2>
              <p className="text-muted">
                Quản lý người dùng, phân quyền vai trò (Writer, Reviewer, Admin), cấu hình chính sách tự duyệt và tích hợp cổng CMS.
                (Admin không mặc nhiên có quyền duyệt/xuất bản nếu không được cấp vai trò Reviewer).
              </p>
            </div>
            <button className="button button-secondary" onClick={() => setNewUserModal(true)}>
              + Thêm người dùng mới
            </button>
          </div>

          <div className="admin-grid">
            {/* Self-approval Policy Box */}
            <div className="admin-card">
              <h3>Chính sách tự duyệt (Self-approval Policy)</h3>
              <p className="text-small text-muted">
                Yêu cầu môn học quy định: <strong>con người duyệt trước khi xuất bản</strong>. "Không tự duyệt" là chính sách quản trị bổ sung cho doanh nghiệp nhiều người.
              </p>
              <div className="toggle-switch-row">
                <label className="switch-label">
                  <input
                    type="checkbox"
                    checked={selfApprovalPolicy}
                    onChange={(e) => setSelfApprovalPolicy(e.target.checked)}
                  />
                  <span>Bật chính sách "Không tự duyệt" (Chặn tác giả tự duyệt bài của mình)</span>
                </label>
              </div>
              <div className="policy-status-note">
                {selfApprovalPolicy ? (
                  <span className="text-warning">
                    <ShieldAlert size={14} /> ĐANG BẬT: Server sẽ từ chối nếu Người duyệt trùng với Người viết bài, kể cả tài khoản có cả 2 quyền.
                  </span>
                ) : (
                  <span className="text-success">
                    <CheckCircle2 size={14} /> ĐANG TẮT (Chế độ demo): Cho phép một người kiêm nhiệm tự duyệt để kiểm thử luồng nhanh, nhưng vẫn bắt buộc kiểm tra đầy đủ các gate chất lượng.
                  </span>
                )}
              </div>
            </div>

            {/* User & Role Management Table */}
            <div className="admin-card user-table-card">
              <h3>Danh sách người dùng và vai trò</h3>
              <table className="preview-table">
                <thead>
                  <tr>
                    <th>Tài khoản</th>
                    <th>Tên hiển thị</th>
                    <th>Vai trò được cấp</th>
                    <th>Trạng thái</th>
                    <th>Lần đăng nhập cuối</th>
                  </tr>
                </thead>
                <tbody>
                  {usersList.map((u) => (
                    <tr key={u.id}>
                      <td><code>{u.username}</code></td>
                      <td><strong>{u.displayName}</strong></td>
                      <td>
                        <div className="role-tags-list">
                          {u.roles.map((r) => (
                            <span key={r} className={`role-badge role-${r}`}>
                              {r === "writer" ? "Người viết" : r === "reviewer" ? "Người duyệt" : "Quản trị"}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td>
                        <span className="status-tag status-ready">Hoạt động</span>
                      </td>
                      <td className="text-small text-muted">{u.lastLogin}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Integrations & Site Allowlist */}
            <div className="admin-card integrations-card">
              <h3>Tích hợp và Danh sách Website cho phép (Allowlist)</h3>
              <ul className="integration-items-list">
                <li>
                  <div>
                    <strong>WordPress.com REST API</strong>
                    <p className="text-small text-muted">Trang thử nghiệm nhóm: <code>https://test-tea-blog.wordpress.com</code></p>
                  </div>
                  <span className="status-tag status-ready">Đã cấp quyền OAuth</span>
                </li>
                <li>
                  <div>
                    <strong>Tavily Web Search</strong>
                    <p className="text-small text-muted">Giới hạn: Tối đa 5 kết quả mỗi lượt tìm, tôn trọng robots.txt</p>
                  </div>
                  <span className="status-tag status-ready">Hoạt động</span>
                </li>
                <li>
                  <div>
                    <strong>Upstage Solar Mini Provider</strong>
                    <p className="text-small text-muted">Adapter mô hình LLM chính thức của nhóm</p>
                  </div>
                  <span className="status-tag status-ready">Đã cấu hình</span>
                </li>
              </ul>
            </div>
          </div>

          {/* Add User Modal */}
          <Modal
            open={newUserModal}
            onOpenChange={setNewUserModal}
            title="Thêm tài khoản người dùng mới"
            description="Tạo người dùng nội bộ và gán vai trò truy cập."
          >
            <div className="form-stack">
              <label>
                Tên đăng nhập (Username)
                <input
                  value={newUsername}
                  onChange={(e) => setNewUsername(e.target.value)}
                  placeholder="ví dụ: writer_an"
                />
              </label>
              <label>
                Tên hiển thị
                <input
                  value={newDisplayName}
                  onChange={(e) => setNewDisplayName(e.target.value)}
                  placeholder="ví dụ: Nguyễn Văn An"
                />
              </label>
              <label>
                Vai trò chính
                <select value={newRole} onChange={(e) => setNewRole(e.target.value as any)}>
                  <option value="writer">Người viết bài (Writer)</option>
                  <option value="reviewer">Người duyệt/xuất bản (Reviewer)</option>
                  <option value="admin">Quản trị workspace (Admin)</option>
                </select>
              </label>
              <div className="modal-actions">
                <button className="button button-secondary" onClick={() => setNewUserModal(false)}>
                  Hủy
                </button>
                <button
                  className="button button-primary"
                  onClick={() => {
                    if (newUsername && newDisplayName) {
                      setUsersList((prev) => [
                        ...prev,
                        {
                          id: `usr_${Date.now()}`,
                          username: newUsername,
                          displayName: newDisplayName,
                          roles: [newRole],
                          status: "active",
                          lastLogin: "Vừa tạo",
                        },
                      ]);
                      setNewUserModal(false);
                      setNewUsername("");
                      setNewDisplayName("");
                    }
                  }}
                >
                  Tạo tài khoản
                </button>
              </div>
            </div>
          </Modal>
        </div>
      )}

      {/* 5. UC-01: BRAND BRIEF & PROMPTSET GENERATOR */}
      {activeTab === "uc01" && (
        <div className="preview-section">
          <div className="preview-hero">
            <h2>UC-01: Phân tích thương hiệu và Sinh tập prompt mục tiêu (PromptSet)</h2>
            <p>
              Đầu vào là brief tự do → Agent chuẩn hóa thành <code>BrandProfile</code>, phát hiện <code>missing_info</code>,
              và sinh tập ≥30 câu hỏi người dùng hay hỏi AI với 4 intent chuẩn.
            </p>
          </div>

          <div className="uc01-grid">
            {/* Left: Brand Brief & Missing Info */}
            <div className="card">
              <h3>1. Hồ sơ BrandProfile và Thông tin thiếu (Missing Info)</h3>
              <p className="text-small text-muted">
                Thương hiệu: <strong>{mockBrandProfile.name}</strong> · {mockBrandProfile.tagline}
              </p>

              <div className="missing-info-box">
                <h4>
                  <HelpCircle size={15} /> Thông tin còn thiếu cần người dùng làm rõ:
                </h4>
                <ul>
                  {mockBrandProfile.missing_info.map((m, idx) => (
                    <li key={idx}>
                      <strong>[{m.field}]:</strong> {m.question}
                    </li>
                  ))}
                </ul>
              </div>

              <div className="provenance-box">
                <h4>
                  <FileText size={15} /> Truy nguyên câu trích dẫn trong Brief (Provenance):
                </h4>
                {mockBrandProfile.provenance.map((p, idx) => (
                  <div key={idx} className="prov-item">
                    <span className="prov-label">{p.field}:</span>
                    <em>"{p.sourceQuote}"</em>
                  </div>
                ))}
              </div>

              <div className="brand-rules-summary">
                <h4>Ràng buộc thương hiệu:</h4>
                <p><strong>Từ cấm:</strong> {mockBrandProfile.forbidden.join(", ")}</p>
                <p><strong>Giọng văn:</strong> {mockBrandProfile.voice}</p>
              </div>
            </div>

            {/* Right: Generated PromptSet */}
            <div className="card">
              <div className="promptset-header">
                <div>
                  <h3>2. Tập Prompt mục tiêu ({filteredPrompts.length} câu)</h3>
                  <p className="text-small text-muted">
                    Phân bố intent ≥ 15% mỗi loại. Tên thương hiệu chỉ xuất hiện ở navigational (≤ 10%).
                  </p>
                </div>
                <div className="prompt-filters" style={{ display: "flex", gap: 8 }}>
                  <select
                    value={promptIntentFilter}
                    onChange={(e) => setPromptIntentFilter(e.target.value)}
                    aria-label="Lọc theo Intent"
                  >
                    <option value="all">Tất cả Intent</option>
                    <option value="informational">Informational</option>
                    <option value="commercial">Commercial</option>
                    <option value="transactional">Transactional</option>
                    <option value="navigational">Navigational</option>
                  </select>
                  <select
                    value={promptTopicFilter}
                    onChange={(e) => setPromptTopicFilter(e.target.value)}
                    aria-label="Lọc theo Chủ đề"
                  >
                    <option value="all">Tất cả chủ đề</option>
                    <option value="Trà thảo mộc và Sức khỏe">Trà thảo mộc và Sức khỏe</option>
                    <option value="Quy trình và Đóng gói">Quy trình và Đóng gói</option>
                    <option value="Thương hiệu">Thương hiệu</option>
                  </select>
                </div>

              </div>

              <div className="prompts-list">
                {filteredPrompts.map((p) => (
                  <div key={p.id} className="prompt-item-card">
                    <div className="prompt-tags">
                      <span className={`intent-badge intent-${p.intent}`}>{p.intent}</span>
                      <span className="topic-badge">{p.topic}</span>
                      {p.mentions_brand && <span className="brand-mention-badge">Nhắc tên brand</span>}
                    </div>
                    <div className="prompt-text">"{p.text}"</div>
                    <div className="prompt-meta text-small text-muted">
                      Persona: {p.persona} · Từ khóa: {p.keywords.join(", ")}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="backend-requirements-callout">
            <div className="callout-title">
              <Code2 size={16} /> Backend Contract cần hoàn thiện cho UC-01:
            </div>
            <ul>
              <li><code>POST /api/brand/brief/analyze</code>: Nhận văn bản brief thô, tách câu và sinh <code>BrandProfile</code> có mảng <code>missing_info: list[str]</code>.</li>
              <li><code>POST /api/brand/prompts/generate</code>: Sinh tập ≥30 prompt, chạy embedding dedup (cosine similarity &lt; 0.9), kiểm tra phân bố intent ≥ 15%.</li>
              <li>Chặn prompt chứa tên brand ngoại trừ intent navigational (tổng mentions_brand ≤ 10%).</li>
            </ul>
          </div>
        </div>
      )}

      {/* 6. UC-05 & UC-06: EDITOR REVIEW & JSON-LD */}
      {activeTab === "uc05_06" && (
        <div className="preview-section">
          <div className="preview-hero">
            <h2>UC-05 và UC-06: Báo cáo Editor độc lập và Schema Markup JSON-LD</h2>
            <p>
              Editor agent chấm bài độc lập theo checklist ≥15 tiêu chí (phân định Rule vs LLM-as-judge) và sinh mã JSON-LD Article, FAQPage, HowTo.
            </p>
          </div>

          <div className="editor-grid">
            {/* UC-05 Editor Checklist */}
            <div className="card">
              <div className="editor-score-header">
                <div>
                  <h3>Báo cáo Editor SEO-GEO (UC-05)</h3>
                  <p className="text-small text-muted">Đánh giá cho bản thảo v1 · Ngưỡng đạt: ≥80 và không trượt tuân thủ</p>
                </div>
                <div className="score-circle-box">
                  <span className="score-number">84</span>
                  <span className="score-total">/100</span>
                  <span className="score-verdict pass">ĐẠT (PASS)</span>
                </div>
              </div>

              <div className="editor-rules-accordion">
                {mockEditorChecklist.map((rule) => (
                  <div key={rule.rule_id} className={`rule-card ${rule.passed ? "pass" : "fail"}`}>
                    <div className="rule-top">
                      <span className="rule-badge">{rule.group}</span>
                      <span className="rule-method">Phương pháp: {rule.method.toUpperCase()}</span>
                      <span className="rule-id">{rule.rule_id}</span>
                    </div>
                    <div className="rule-title-row">
                      {rule.passed ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
                      <strong>{rule.name}</strong>
                    </div>
                    <p className="rule-message">{rule.message}</p>
                    {rule.location && <div className="rule-loc">Vị trí: <code>{rule.location}</code></div>}
                  </div>
                ))}
              </div>
            </div>

            {/* UC-06 JSON-LD Schema Markup */}
            <div className="card">
              <div className="jsonld-header">
                <div>
                  <h3>Schema Markup JSON-LD (UC-06)</h3>
                  <p className="text-small text-muted">Tự động sinh từ cấu trúc bài và Brand Kit đã lưu</p>
                </div>
                <span className="status-tag status-ready">Validator: 100% Hợp lệ</span>
              </div>

              <div className="jsonld-blocks">
                <div className="jsonld-block">
                  <div className="jsonld-type">
                    <span>1. @type: Article (Bắt buộc)</span>
                  </div>
                  <pre className="code-block">
{JSON.stringify(
  {
    "@context": "https://schema.org",
    "@type": "Article",
    "headline": "Trà thảo mộc giảm căng thẳng: 5 loại hoa thảo dược dịu thần kinh",
    "inLanguage": "vi-VN",
    "datePublished": "2026-10-27T13:45:00+07:00",
    "dateModified": "2026-10-27T13:45:00+07:00",
    "author": { "@type": "Person", "name": "Nguyễn Thị Lan" },
    "publisher": { "@type": "Organization", "name": "Hiên Trà", "url": "https://hientra.vn" }
  },
  null,
  2
)}
                  </pre>
                </div>

                <div className="jsonld-block">
                  <div className="jsonld-type">
                    <span>2. @type: FAQPage (Khớp nguyên văn 100%)</span>
                  </div>
                  <pre className="code-block">
{JSON.stringify(
  {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    "mainEntity": [
      {
        "@type": "Question",
        "name": "Nên uống trà thảo mộc giảm căng thẳng vào thời điểm nào trong ngày?",
        "acceptedAnswer": {
          "@type": "Answer",
          "text": "Thời điểm tốt nhất là khoảng 30-45 phút sau bữa tối hoặc trước khi đi ngủ 1 tiếng…"
        }
      }
    ]
  },
  null,
  2
)}
                  </pre>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 7. UC-07: MEASURE AI VISIBILITY */}
      {activeTab === "uc07" && (
        <div className="preview-section">
          <div className="preview-hero">
            <h2>UC-07: Đo lường AI Visibility trước và sau khi có bài</h2>
            <p>
              Khác với phép thử so từ khóa tất định, UC-07 yêu cầu chạy Answer Engine (LLM + retrieval trên snapshot mini-web)
              chạy ít nhất 3 lần độc lập và đo 5 chỉ số có mean/std.
            </p>
          </div>

          <div className="job-status-card">
            <div className="job-status-header">
              <div>
                <strong>Tiến trình Job đo lường (Batch 32 câu hỏi × 3 lần lặp = 96 lời gọi)</strong>
                <p className="text-small text-muted">
                  Đã hoàn thành {jobProgress}/96 lời gọi · Token budget: 142.500/250.000 tokens · Tránh gọi lặp nhờ SQLite cache
                </p>
              </div>
              <div className="job-controls">
                <button
                  className="button button-secondary button-sm"
                  onClick={() => {
                    const nextRunning = !jobRunning;
                    setJobRunning(nextRunning);
                    if (!jobRunning && jobProgress < 96) {
                      setJobProgress((prev) => Math.min(96, prev + 10));
                    }
                  }}
                >
                  {jobRunning ? "Tạm dừng" : "Tiến hành quét tiếp"}
                </button>
              </div>

            </div>
            <div className="progress-bar-track">
              <div
                className="progress-bar-fill"
                style={{ width: `${(jobProgress / 96) * 100}%` }}
              />
            </div>
          </div>

          <div className="card">
            <h3>Bảng đối chiếu 5 chỉ số GEO (Trước vs Sau khi đăng bài)</h3>
            <table className="preview-table">
              <thead>
                <tr>
                  <th>Chỉ số</th>
                  <th>Công thức và Ý nghĩa</th>
                  <th>Trước khi có bài (Before)</th>
                  <th>Sau khi có bài (After)</th>
                  <th>Chênh lệch (Delta)</th>
                </tr>
              </thead>
              <tbody>
                {mockVisibilityComparison.map((row) => (
                  <tr key={row.metric}>
                    <td><strong>{row.metric}</strong></td>
                    <td>
                      <div>{row.description}</div>
                      <code className="text-small text-muted">{row.formula}</code>
                    </td>
                    <td><span className="metric-pill before">{row.before.formatted}</span></td>
                    <td><span className="metric-pill after">{row.after.formatted}</span></td>
                    <td><strong className="text-success">{row.delta}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 8. UC-10: DUYỆT VÀ XUẤT BẢN WORDPRESS */}
      {activeTab === "uc10" && (
        <div className="preview-section">
          <div className="preview-hero">
            <h2>UC-10: Cổng duyệt an toàn và Xuất bản WordPress REST API</h2>
            <p>
              Minh họa màn hình phê duyệt xuất bản với đầy đủ pre-flight checklist, kiểm tra phiên bản bất biến,
              và cơ chế xử lý khi có bản mới đang soạn trong lúc bản cũ đang xuất bản.
            </p>
          </div>

          <div className="uc10-showcase-grid">
            <div className="card">
              <h3>Màn hình xác nhận xuất bản WordPress (Pre-flight Gate)</h3>
              <div className="preflight-list">
                <div className="preflight-row pass">
                  <CheckCircle2 size={16} />
                  <span>1. Phiên bản nội dung: <code>v1 (sha256:7f9b1c2e4a8d0531)</code></span>
                </div>
                <div className="preflight-row pass">
                  <CheckCircle2 size={16} />
                  <span>2. Website đích: <code>https://test-tea-blog.wordpress.com</code> (Nằm trong allowlist)</span>
                </div>
                <div className="preflight-row pass">
                  <CheckCircle2 size={16} />
                  <span>3. Fact-checker: 12/12 câu được hỗ trợ bởi bằng chứng</span>
                </div>
                <div className="preflight-row pass">
                  <CheckCircle2 size={16} />
                  <span>4. Editor review: Đạt 84/100 (0 vi phạm tuân thủ)</span>
                </div>
                <div className="preflight-row pass">
                  <CheckCircle2 size={16} />
                  <span>5. JSON-LD markup: Article, FAQPage đầy đủ</span>
                </div>
                <div className="preflight-row pass">
                  <CheckCircle2 size={16} />
                  <span>6. Nhãn minh bạch AI và Người duyệt con người đã đính kèm</span>
                </div>
              </div>
            </div>

            <div className="card">
              <h3>Minh họa đa phiên bản (Revisions và Approval Invariant)</h3>
              <div className="revision-scenario-box">
                <div className="scenario-item">
                  <strong>Tình huống: Bản cũ đã xuất bản, bản mới đang soạn:</strong>
                  <p>
                    Bài "Cách pha trà shan tuyết" hiện có <strong>Bản v1 đã xuất bản</strong> trên WordPress. Tác giả đang soạn <strong>Bản v2 nháp</strong>.
                  </p>
                  <ul>
                    <li>Bản v1 tiếp tục hiển thị trên website đích và giữ nguyên approval lịch sử.</li>
                    <li>Bản v2 <strong>KHÔNG</strong> tự động kế thừa quyền duyệt từ bản v1.</li>
                    <li>Khi bản v2 gửi duyệt, Reviewer duyệt bản v2 độc lập. Nếu duyệt, worker gửi cập nhật <code>action=update</code> lên đúng <code>remote_post_id</code> đã lưu.</li>
                  </ul>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 9. BACKEND ASSIGNMENT FOR 5 TEAM MEMBERS */}
      {activeTab === "backend" && (
        <div className="preview-section">
          <div className="preview-hero">
            <h2>Kế hoạch phân chia Backend/Agent cho nhóm 5 người</h2>
            <p>
              Dựa trên ma trận năng lực và danh sách 8 Use Case cần hoàn thiện. Mỗi thành viên sở hữu các module cụ thể,
              bảo đảm không phụ thuộc chéo và tuân thủ các quy tắc trong <code>AGENTS.md</code>.
            </p>
          </div>

          <div className="team-assignment-grid">
            <div className="team-member-card">
              <div className="member-header">
                <span className="member-num">Thành viên 1</span>
                <h3>Phân quyền 3 vai trò và Quản trị Workspace</h3>
              </div>
              <div className="member-scope">
                <strong>Phạm vi phụ trách:</strong>
                <ul>
                  <li>Mở rộng SQLite schema: bảng <code>users</code>, <code>roles</code>, <code>workspace_members</code>, <code>audit_logs</code>.</li>
                  <li>Middleware kiểm quyền từng endpoint (Writer chỉ sửa bài mình, Reviewer duyệt, Admin quản lý).</li>
                  <li>Chính sách "Không tự duyệt" có toggle cấu hình trong DB.</li>
                  <li>Đảm bảo đăng nhập nhiều người dùng không bị race condition.</li>
                </ul>
                <div className="member-endpoints">
                  <strong>APIs cần viết:</strong>
                  <code>POST /api/auth/users</code>, <code>PUT /api/auth/users/:id/roles</code>, <code>GET /api/audit-logs</code>
                </div>
              </div>
            </div>

            <div className="team-member-card">
              <div className="member-header">
                <span className="member-num">Thành viên 2</span>
                <h3>UC-01 (Brand và PromptSet) và UC-02 (RAG)</h3>
              </div>
              <div className="member-scope">
                <strong>Phạm vi phụ trách:</strong>
                <ul>
                  <li>Pipeline phân tích Brand Brief thành <code>BrandProfile</code>, trích xuất <code>missing_info</code>.</li>
                  <li>Generator sinh tập ≥30 prompt đa intent có embedding dedup cosine &lt; 0.9.</li>
                  <li>Hoàn thiện kho nguồn UC-02: vector/hybrid retrieval và nghiệm thu trên mini-web corpus.</li>
                </ul>
                <div className="member-endpoints">
                  <strong>APIs cần viết:</strong>
                  <code>POST /api/brand/brief/analyze</code>, <code>POST /api/brand/prompts/generate</code>, <code>POST /api/research/hybrid-search</code>
                </div>
              </div>
            </div>

            <div className="team-member-card">
              <div className="member-header">
                <span className="member-num">Thành viên 3</span>
                <h3>UC-03 (Writing) & UC-04 (Fact-checker)</h3>
              </div>
              <div className="member-scope">
                <strong>Phạm vi phụ trách:</strong>
                <ul>
                  <li>Contract <code>OutlinePlan</code> và generator bài viết GEO answer-first (800-2000 từ).</li>
                  <li>Fact-checker độc lập: phân loại claim, trích dẫn quote nguyên văn từ snapshot nguồn.</li>
                  <li>Bổ sung trust tier cho nguồn và lưu kết quả claim verification bền vững trong SQLite.</li>
                </ul>
                <div className="member-endpoints">
                  <strong>APIs cần viết:</strong>
                  <code>POST /api/articles/:id/outline</code>, <code>POST /api/articles/:id/write-geo</code>, <code>POST /api/articles/:id/fact-check</code>
                </div>
              </div>
            </div>

            <div className="team-member-card">
              <div className="member-header">
                <span className="member-num">Thành viên 4</span>
                <h3>UC-05 (Editor SEO-GEO) & UC-06 (JSON-LD)</h3>
              </div>
              <div className="member-scope">
                <strong>Phạm vi phụ trách:</strong>
                <ul>
                  <li>Editor Agent độc lập với checklist 16 tiêu chí (chấm code tất định + LLM-as-judge rubric).</li>
                  <li>Tạo output <code>EditorReview</code> toàn bài, tính điểm 0-100 và trả feedback cho Writer.</li>
                  <li>Pipeline sinh schema JSON-LD: Article, FAQPage, HowTo, Organization kèm schema validator.</li>
                </ul>
                <div className="member-endpoints">
                  <strong>APIs cần viết:</strong>
                  <code>POST /api/articles/:id/editor-review</code>, <code>POST /api/articles/:id/schema-markup</code>
                </div>
              </div>
            </div>

            <div className="team-member-card">
              <div className="member-header">
                <span className="member-num">Thành viên 5</span>
                <h3>UC-07 (Đo Visibility) & UC-10 (Xuất bản WordPress)</h3>
              </div>
              <div className="member-scope">
                <strong>Phạm vi phụ trách:</strong>
                <ul>
                  <li>Answer Engine đo AI visibility trên mini-web snapshot: 5 chỉ số (Mentions, Citations, SoV, Sentiment, Prominence) có mean/std.</li>
                  <li>SQLite call-cache và task state cho phép resume 0 call trùng.</li>
                  <li>Cổng xuất bản WordPress REST API: tạo draft, publish, update, allowlist site và chống trùng lặp (idempotency key).</li>
                </ul>
                <div className="member-endpoints">
                  <strong>APIs cần viết:</strong>
                  <code>POST /api/visibility/measure-job</code>, <code>POST /api/wordpress/posts/publish</code>, <code>POST /api/wordpress/posts/update</code>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
