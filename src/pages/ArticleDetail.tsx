import { useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  CircleAlert,
  ExternalLink,
  FileText,
  Flag,
  Loader2,
  PencilLine,
  Play,
  RotateCcw,
  ShieldCheck,
  X,
} from "lucide-react";
import ArticleEditor from "../ArticleEditor";
import ArticleDocument from "../features/articles/ArticleDocument";
import OutlinePanel from "../features/articles/OutlinePanel";
import EditorPanel from "../features/articles/EditorPanel";
import PublicationPanel from "../features/articles/PublicationPanel";
import "../features/articles/writer.css";
import { readyToReview } from "../features/articles/state";
import EvidenceInspector, { claimLabel, actionLabel } from "../EvidenceInspector";
import SourceDetails from "../SourceDetails";
import {
  DownloadButton,
  Empty,
  Modal,
  StatusTag,
  dateLabel,
  isRunning,
  timeLabel,
} from "../components";
import type { Article, Source } from "../types";
import type { Role } from "../auth";
import { post } from "../api";

const tabs = [
  { id: "document", name: "Nội dung", icon: FileText },
  { id: "outline", name: "Dàn ý", icon: BookOpen },
  { id: "editor", name: "Biên tập", icon: PencilLine },
  { id: "claims", name: "Kiểm tra", icon: ShieldCheck },
  { id: "sources", name: "Nguồn đã dùng", icon: BookOpen },
  { id: "trace", name: "Lịch sử", icon: Flag },
];
export default function ArticleDetail({
  article,
  sources,
  back,
  refresh,
  notify,
  connected,
  aiConfigured,
  onDirtyChange,
  role,
}: {
  article: Article;
  sources: Source[];
  back: () => void;
  refresh: () => Promise<void>;
  notify: (message: string) => void;
  connected: boolean;
  aiConfigured: boolean;
  onDirtyChange: (dirty: boolean) => void;
  role: Role;
}) {
  const [tab, setTab] = useState("document");
  const [onlyIssues, setOnlyIssues] = useState(true);
  const [pending, setPending] = useState("");
  const [reason, setReason] = useState("");
  const [rejectOpen, setRejectOpen] = useState(false);
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [sourceOpen, setSourceOpen] = useState<Source | null>(null);
  const [error, setError] = useState("");
  const [editorOpen, setEditorOpen] = useState(false);
  const [evidenceSource, setEvidenceSource] = useState<Source | null>(null);
  const [evidenceOpen, setEvidenceOpen] = useState(false);
  const [selectedClaimId, setSelectedClaimId] = useState<string | null>(null);
  const [locationMessage, setLocationMessage] = useState("");
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const readScroll = useRef(0);
  const live = article.engine === "ai";
  const hasWebSources = sources.some((source) => source.origin === "web");
  const running = isRunning(article.status);
  const ready = readyToReview(article);
  const canEdit =
    role === "writer" &&
    live &&
    aiConfigured &&
    !running &&
    article.status !== "published" &&
    !!article.content.length &&
    connected;
  const canRun =
    role === "writer" &&
    !running &&
    article.status !== "published" &&
    (!live || aiConfigured) &&
    connected;
  const unresolved = article.claims.filter(
    (claim) => !claim.checked || claim.verdict !== "supported",
  );
  const activeClaim =
    article.claims.find((claim) => claim.id === selectedClaimId) ||
    unresolved[0] ||
    article.claims[0];
  const totalTokens =
    article.llmCalls?.reduce((sum, call) => sum + call.totalTokens, 0) || 0;
  const blockers = article.approvalReasons?.length
    ? article.approvalReasons
    : ["Chưa có báo cáo hiện hành đủ điều kiện duyệt."];
  function switchTab(next: string) {
    if (editorOpen) {
      notify(
        "Bạn đang biên tập. Chọn Về bản thảo hoặc Lưu và kiểm tra lại trước khi đổi chế độ.",
      );
      return;
    }
    setTab(next);
    setEvidenceOpen(false);
  }
  function showSource(source: Source | null) {
    setEvidenceSource(source);
    if (source) {
      readScroll.current = window.scrollY;
      setEvidenceOpen(true);
      requestAnimationFrame(() =>
        document
          .getElementById("article-evidence-panel")
          ?.scrollIntoView({ block: "start" }),
      );
    }
  }
  function closeEvidence() {
    setEvidenceOpen(false);
    requestAnimationFrame(() => {
      window.scrollTo({ top: readScroll.current });
      triggerRef.current?.focus({ preventScroll: true });
    });
  }
  function selectClaim(id: string) {
    setSelectedClaimId(id);
    setEvidenceSource(null);
    setEvidenceOpen(true);
  }
  function locateClaim(id = activeClaim?.id) {
    if (!id) return;
    readScroll.current = window.scrollY;
    selectClaim(id);
    if (!editorOpen) setTab("document");
    requestAnimationFrame(() => {
      const target = document.querySelector<HTMLElement>("[data-active-claim]");
      setLocationMessage(
        target
          ? ""
          : "Không tìm thấy nguyên văn câu trong bản thảo hiện tại. Hãy đối chiếu nội dung câu và nguồn; vị trí có thể đã thay đổi.",
      );
      if (window.innerWidth > 1180) {
        target?.scrollIntoView({ block: "center" });
        target?.focus({ preventScroll: true });
      } else
        document
          .getElementById("article-evidence-panel")
          ?.scrollIntoView({ block: "start" });
    });
  }
  function editClaim(id = activeClaim?.id) {
    if (canEdit) {
      if (id) setSelectedClaimId(id);
      setTab("document");
      setEditorOpen(true);
      setEvidenceOpen(true);
    }
  }
  function locateIssue(location: string) {
    setTab("document");
    setEvidenceOpen(false);
    requestAnimationFrame(() => {
      const target =
        location === "article" || location === "title"
          ? document.querySelector<HTMLElement>(".article-heading h1")
          : Array.from(
              document.querySelectorAll<HTMLElement>("[data-location]"),
            ).find((element) => element.dataset.location === location);
      if (target) {
        const details = target.closest("details");
        if (details) details.open = true;
        target.tabIndex = -1;
        target.scrollIntoView({ block: "center" });
        target.focus({ preventScroll: true });
      } else notify("Vị trí đã thay đổi. Hãy chạy kiểm tra lại bản hiện tại.");
    });
  }
  async function action(name: string) {
    if (!connected || pending) return;
    setPending(name);
    setError("");
    try {
      await post(
        `/articles/${article.id}/${name}`,
        name === "reject" ? { reason } : {},
      );
      if (name === "approve") {
        setApprovalOpen(false);
        notify("Đã duyệt và đăng bản hiện tại lên trang thử nghiệm local.");
      }
      if (name === "reject") {
        setRejectOpen(false);
        setReason("");
        notify("Đã lưu yêu cầu sửa. Hệ thống chưa tự chạy lại.");
      }
      if (name === "recheck")
        notify("Đang kiểm tra lại bản hiện tại; nội dung được giữ nguyên.");
      if (name === "run")
        notify("Đang chạy workflow. Bạn có thể rời trang rồi quay lại.");
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending("");
    }
  }
  return (
    <>
      <button className="back-link" onClick={back}>
        <ArrowLeft size={15} />
        Về bài viết
      </button>
      <header className="article-heading">
        <h1>{article.title}</h1>
        <div className="article-meta">
          <StatusTag status={article.status} article={article} />
          <span>Bản {article.contentVersion ?? 0}</span>
          <span>{dateLabel(article.updatedAt)}</span>
          <span>{article.wordCount || "—"} từ</span>
          <span className="engine-label">
            {live ? `${article.model} · AI` : "Dữ liệu mẫu"} ·{" "}
            {hasWebSources ? "Nguồn web đã lưu" : "Nguồn mẫu"}
          </span>
        </div>
      </header>
      {article.lastError && (
        <div className="warning-banner" role="alert">
          <CircleAlert size={17} />
          {article.lastError}
        </div>
      )}
      {running ? (
        <div className="workflow-progress" role="status">
          <div>
            <Loader2 size={18} className="spin" />
            <strong>
              {article.status === "researching"
                ? "Đang tìm nguồn"
                : article.status === "writing"
                  ? "Đang viết bản thảo"
                  : "Đang kiểm tra bản thảo"}
            </strong>
          </div>
          <ol className="article-progress-steps">
            <li
              className={article.status === "researching" ? "current" : "done"}
            >
              Tìm nguồn
            </li>
            <li
              className={
                article.status === "writing"
                  ? "current"
                  : article.status === "checking"
                    ? "done"
                    : ""
              }
            >
              Viết bài
            </li>
            <li className={article.status === "checking" ? "current" : ""}>
              Kiểm tra
            </li>
            <li>Bạn duyệt</li>
          </ol>
          <p>
            Công việc lưu sau mỗi bước. Bạn có thể chuyển trang rồi quay lại;
            không cần chạy lại.
          </p>
        </div>
      ) : (
        article.status !== "published" &&
        article.content.length > 0 && (
          <div className="article-next-step">
            <div>
              <strong>
                {ready
                  ? role === "reviewer"
                    ? "Bản thảo sẵn sàng để bạn duyệt"
                    : "Bản thảo đủ điều kiện để reviewer duyệt"
                  : unresolved.length
                    ? `${unresolved.length} câu cần xử lý`
                    : "Cần xem điều kiện duyệt"}
              </strong>
              <p>
                {ready
                  ? role === "reviewer"
                    ? "Đọc bản cuối và xem đích đăng trước khi quyết định."
                    : "Chờ người duyệt đọc bản cuối và quyết định."
                  : live
                    ? role === "writer"
                      ? "Xem câu cần xử lý, đối chiếu nguồn rồi sửa và kiểm tra lại."
                      : "Đối chiếu nguồn và ghi lý do trả bài nếu nội dung cần sửa."
                    : "Báo cáo mẫu minh họa quy trình. Chỉnh sửa và kiểm lại hiện dành cho bài AI."}
              </p>
            </div>
            <button
              className="button button-secondary"
              onClick={() => {
                if (ready)
                  document
                    .getElementById("article-decision")
                    ?.scrollIntoView({ block: "center" });
                else if (unresolved[0]) locateClaim(unresolved[0].id);
                else switchTab("claims");
              }}
            >
              {ready
                ? role === "reviewer"
                  ? "Xem điều kiện và duyệt"
                  : "Xem điều kiện duyệt"
                : "Xem vấn đề đầu tiên"}
              <ArrowRight size={15} />
            </button>
          </div>
        )
      )}
      <div className="article-toolbar">
        <div
          className="document-tabs"
          role="tablist"
          aria-label="Nội dung bài viết"
        >
          {tabs.map((item, index) => (
            <button
              key={item.id}
              id={`tab-${item.id}`}
              role="tab"
              aria-selected={tab === item.id}
              aria-controls="article-tab-panel"
              tabIndex={tab === item.id ? 0 : -1}
              className={tab === item.id ? "active" : ""}
              onClick={() => switchTab(item.id)}
              onKeyDown={(event) => {
                const target =
                  event.key === "ArrowRight"
                    ? tabs[(index + 1) % tabs.length]
                    : event.key === "ArrowLeft"
                      ? tabs[(index + tabs.length - 1) % tabs.length]
                      : event.key === "Home"
                        ? tabs[0]
                        : event.key === "End"
                          ? tabs[tabs.length - 1]
                          : null;
                if (target && !editorOpen) {
                  event.preventDefault();
                  switchTab(target.id);
                  document.getElementById(`tab-${target.id}`)?.focus();
                }
              }}
            >
              <item.icon size={15} />
              {item.name}
              {item.id === "claims" && unresolved.length > 0 && (
                <span className="tab-alert">{unresolved.length}</span>
              )}
            </button>
          ))}
        </div>
        <div className="article-toolbar-actions">
          <button
            ref={triggerRef}
            className="button button-secondary evidence-toggle"
            aria-controls="article-evidence-panel"
            aria-expanded={evidenceOpen}
            onClick={() => {
              if (evidenceOpen) closeEvidence();
              else {
                readScroll.current = window.scrollY;
                setEvidenceOpen(true);
              }
            }}
          >
            <BookOpen size={15} />
            {evidenceOpen ? "Đóng đối chiếu" : "Đối chiếu"}
          </button>
          {role === "writer" && live && article.status !== "published" && (
            <>
              <button
                className="button button-secondary"
                disabled={!canEdit || !!pending || editorOpen}
                onClick={() => {
                  setTab("document");
                  setEditorOpen(true);
                }}
              >
                <PencilLine size={15} />
                Sửa bài
              </button>
              <button
                className="button button-secondary"
                disabled={!canEdit || !!pending || editorOpen}
                onClick={() => void action("recheck")}
              >
                <ShieldCheck size={15} />
                Kiểm tra lại
              </button>
            </>
          )}
          <DownloadButton article={article} />
        </div>
      </div>
      {live && !aiConfigured && article.status !== "published" && (
        <p className="capability-note">
          Provider chưa sẵn sàng. Bạn vẫn đọc được bài và nguồn; sửa, kiểm lại
          hoặc chạy AI cần cấu hình backend.
        </p>
      )}
      <div
        className={`article-layout ${evidenceOpen ? "evidence-open" : ""} ${editorOpen ? "editing-layout" : ""}`}
      >
        <section
          id="article-tab-panel"
          role="tabpanel"
          aria-labelledby={`tab-${tab}`}
          className={`document-panel ${tab !== "document" ? "panel-non-document" : ""}`}
        >
          {editorOpen ? (
            <ArticleEditor
              article={article}
              open
              onClose={() => {
                setEditorOpen(false);
                onDirtyChange(false);
              }}
              onSaved={refresh}
              onDirtyChange={onDirtyChange}
              selectedText={activeClaim?.text}
              connected={connected}
            />
          ) : (
            <>
              {tab === "outline" && <OutlinePanel outline={article.outline} />}
              {tab === "editor" && (
                <EditorPanel
                  article={article}
                  onLocate={locateIssue}
                  onRun={() => void action("editor")}
                  onValidate={() => void action("validate")}
                  busy={!!pending || running}
                  canRun={canEdit && !!article.outline}
                  canValidate={
                    role === "writer" &&
                    !running &&
                    article.status !== "published" &&
                    !!article.content.length &&
                    connected
                  }
                />
              )}
              {tab === "document" &&
                (article.content.length ? (
                  <ArticleDocument
                    article={article}
                    sources={sources}
                    activeClaim={activeClaim}
                    highlight={evidenceOpen}
                    onSource={showSource}
                  />
                ) : (
                  <Empty
                    title={
                      running ? "Đang chuẩn bị bản thảo" : "Chưa có bản thảo"
                    }
                  >
                    {running
                      ? "Nội dung xuất hiện sau bước viết bài."
                      : "Dùng nút chạy ở cuối trang để tạo và kiểm tra bản thảo."}
                  </Empty>
                ))}
              {tab === "claims" && (
                <>
                  <div className="panel-section-heading">
                    <h2>Kiểm tra bản thảo</h2>
                    <p>
                      {live
                        ? hasWebSources
                          ? "AI đối chiếu với các đoạn trích và bản lưu của trang nguồn."
                          : "AI đối chiếu với nguồn mẫu của bài cũ; chưa có nguồn web."
                        : "Báo cáo fixture minh họa, không phải fact-check bằng AI."}
                    </p>
                  </div>
                  {article.verification && !article.verification.complete && (
                    <div className="warning-banner">
                      Báo cáo chưa hoàn tất.{" "}
                      {article.verification.uncheckedReason ||
                        "Còn nội dung chưa được kiểm tra."}
                    </div>
                  )}
                  {!!article.validationIssues?.length && (
                    <div className="validation-report">
                      <h3>Cấu trúc và quy tắc nội dung</h3>
                      <ul>
                        {article.validationIssues.map((issue) => (
                          <li key={issue}>{issue}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {!!article.review?.issues.length && (
                    <details className="review-findings">
                      <summary>Nhận xét của batch kiểm chứng gần nhất</summary>
                      <ul>
                        {article.review.issues.map((issue, index) => (
                          <li key={index}>{issue}</li>
                        ))}
                      </ul>
                      <p>Chưa phải Editor độc lập chấm toàn bài.</p>
                    </details>
                  )}
                  {!!article.claims.length && (
                    <div
                      className="claim-filters"
                      role="group"
                      aria-label="Lọc báo cáo kiểm chứng"
                    >
                      <button
                        aria-pressed={onlyIssues}
                        onClick={() => setOnlyIssues(true)}
                      >
                        Cần xử lý ({unresolved.length})
                      </button>
                      <button
                        aria-pressed={!onlyIssues}
                        onClick={() => setOnlyIssues(false)}
                      >
                        Tất cả ({article.claims.length})
                      </button>
                    </div>
                  )}
                  {(onlyIssues ? unresolved : article.claims).map((claim) => (
                    <div
                      className={`claim-item ${!claim.checked || claim.verdict !== "supported" ? "claim-warning" : ""}`}
                      key={claim.id}
                    >
                      <span className="claim-index">
                        {article.claims.indexOf(claim) + 1}
                      </span>
                      <div>
                        <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap", marginBottom: "4px" }}>
                          <span className="claim-verdict">
                            {claim.checked && claim.verdict === "supported" ? (
                              <CheckCircle2 size={14} />
                            ) : (
                              <CircleAlert size={14} />
                            )}{" "}
                            {claimLabel(claim)}
                          </span>
                          {claim.action && (
                            <span
                              style={{
                                display: "inline-flex",
                                alignItems: "center",
                                padding: "1px 6px",
                                borderRadius: "3px",
                                fontSize: "11px",
                                fontWeight: 500,
                                background:
                                  claim.action === "keep"
                                    ? "var(--accent-pale)"
                                    : claim.action === "rewrite"
                                      ? "#fef3c7"
                                      : "#fee2e2",
                                color:
                                  claim.action === "keep"
                                    ? "var(--ink)"
                                    : claim.action === "rewrite"
                                      ? "#92400e"
                                      : "#991b1b",
                                border: `1px solid ${
                                  claim.action === "keep"
                                    ? "var(--line)"
                                    : claim.action === "rewrite"
                                      ? "#fde68a"
                                      : "#fecaca"
                                }`,
                              }}
                            >
                              {actionLabel(claim.action)}
                            </span>
                          )}
                          {claim.statusChange === "resolved" && (
                            <span
                              style={{
                                fontSize: "11px",
                                padding: "1px 5px",
                                borderRadius: "3px",
                                background: "#dcfce7",
                                color: "#166534",
                              }}
                            >
                              Đã sửa vòng 2
                            </span>
                          )}
                        </div>
                        <h3>{claim.text}</h3>
                        {claim.explanation && <p>{claim.explanation}</p>}
                        <button
                          className="text-link"
                          onClick={() => locateClaim(claim.id)}
                        >
                          Đi tới câu và bằng chứng <ArrowRight size={14} />
                        </button>
                      </div>
                    </div>
                  ))}
                  {!(onlyIssues ? unresolved : article.claims).length && (
                    <Empty
                      title={
                        article.claims.length
                          ? "Không có câu cần xử lý trong báo cáo"
                          : "Chưa có báo cáo"
                      }
                    >
                      {article.claims.length
                        ? "Bạn vẫn cần xem đầy đủ điều kiện duyệt và kiểm tra tính hiện hành của báo cáo."
                        : "Báo cáo xuất hiện sau bước kiểm tra."}
                    </Empty>
                  )}
                </>
              )}
              {tab === "sources" && (
                <>
                  <div className="panel-section-heading">
                    <h2>Nguồn đã dùng</h2>
                    <p>
                      Tài liệu của phiên bản bài này, cùng xuất xứ và đoạn nguồn
                      đã lưu.
                    </p>
                  </div>
                  {article.sourceIds.map((id, index) => {
                    const source = sources.find((s) => s.id === id);
                    return source ? (
                      <button
                        key={id}
                        className="article-source-row"
                        onClick={() => setSourceOpen(source)}
                      >
                        <span className="source-index">[{index + 1}]</span>
                        <span>
                          <strong>{source.title}</strong>
                          <small>
                            {source.origin === "self-authored-fixture"
                              ? "Nguồn mẫu tự biên soạn"
                              : source.domain}{" "}
                            · {source.collection}
                          </small>
                        </span>
                        <ArrowRight size={16} />
                      </button>
                    ) : (
                      <p key={id} className="source-security-note">
                        Không tải được nguồn [{index + 1}]. Không coi citation
                        này là đã xác minh.
                      </p>
                    );
                  })}
                  {!article.sourceIds.length && (
                    <Empty title="Chưa có nguồn">
                      Nguồn xuất hiện sau bước nghiên cứu.
                    </Empty>
                  )}
                </>
              )}
              {tab === "trace" && (
                <>
                  <div className="panel-section-heading">
                    <h2>Lịch sử xử lý và quyết định</h2>
                    <p>
                      Các sự kiện đã lưu theo bài. Chưa có run ID và tool/skill
                      I/O đầy đủ ở phiên bản này.
                    </p>
                  </div>
                  <details className="technical-details">
                    <summary>Phiên bản, model và báo cáo</summary>
                    <dl className="source-metadata">
                      <div>
                        <dt>Mã bài</dt>
                        <dd>{article.id}</dd>
                      </div>
                      <div>
                        <dt>Phiên bản</dt>
                        <dd>{article.contentVersion ?? 0}</dd>
                      </div>
                      <div>
                        <dt>Chế độ</dt>
                        <dd>{live ? article.model : "Dữ liệu mẫu"}</dd>
                      </div>
                      <div>
                        <dt>Hash nội dung</dt>
                        <dd>{article.contentHash || "Chưa có"}</dd>
                      </div>
                      <div>
                        <dt>Hash bằng chứng</dt>
                        <dd>
                          {article.verification?.evidenceHash || "Chưa có"}
                        </dd>
                      </div>
                    </dl>
                    {article.verification && (
                      <p>
                        {
                          Object.keys(article.verification.classifications)
                            .length
                        }
                        /{article.verification.units.length} đơn vị đã phân loại
                        ·{" "}
                        {
                          article.verification.claims.filter(
                            (claim) => claim.checked,
                          ).length
                        }
                        /{article.verification.claims.length} khẳng định đã
                        kiểm.{" "}
                        {article.verification.complete
                          ? "Kế hoạch kiểm tra đã hoàn tất."
                          : "Kiểm tra chưa hoàn tất."}
                      </p>
                    )}
                    {live && (
                      <p>
                        {article.llmCalls?.length || 0} lời gọi ·{" "}
                        {totalTokens.toLocaleString("vi-VN")} token.
                      </p>
                    )}
                    {article.score !== null && (
                      <p>
                        Điểm lưu trong báo cáo: {article.score}/100.{" "}
                        {live
                          ? "Nhận xét batch gần nhất, chưa phải điểm Editor toàn bài."
                          : "Giá trị fixture cố định, không phải AI chấm."}
                      </p>
                    )}
                    {article.review && <p>{article.review.summary}</p>}
                  </details>
                  <div className="trace-list">
                    {article.trace.map((event) => (
                      <div
                        key={event.id}
                        className={`trace-event trace-${event.kind}`}
                      >
                        <span className="trace-dot" />
                        <div>
                          <div>
                            <strong>{event.node}</strong>
                            <time>{timeLabel(event.at)}</time>
                          </div>
                          <p>{event.message}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                  {!article.trace.length && (
                    <Empty title="Chưa có sự kiện">
                      Sự kiện được lưu khi chạy bài hoặc đưa ra quyết định.
                    </Empty>
                  )}
                </>
              )}
            </>
          )}
        </section>
        <aside
          id="article-evidence-panel"
          className="article-inspector"
          aria-label="Đối chiếu bằng chứng"
        >
          <button
            className="text-link evidence-back-to-document"
            onClick={closeEvidence}
          >
            <ArrowLeft size={15} />
            Quay lại bài
          </button>
          {locationMessage && (
            <p className="source-security-note">{locationMessage}</p>
          )}
          <EvidenceInspector
            article={article}
            sources={sources}
            source={evidenceSource}
            onSource={showSource}
            selectedId={selectedClaimId}
            onSelect={selectClaim}
            onLocate={(id) => locateClaim(id)}
            onEdit={canEdit ? editClaim : undefined}
          />
        </aside>
      </div>
      {!editorOpen && !running && !!article.content.length && <PublicationPanel article={article} role={role} connected={connected} refresh={refresh} />}
      {!editorOpen && (running || !article.content.length) && (
        <section
          id="article-decision"
          className="article-decision"
          aria-label="Quyết định biên tập"
        >
          <div className="decision-summary">
            <strong>
              {article.status === "published"
                ? article.approvalCurrent
                  ? "Đã đăng thử nghiệm"
                  : "Duyệt cũ không còn hiệu lực"
                : ready
                  ? role === "reviewer"
                    ? "Sẵn sàng để bạn quyết định"
                    : "Đủ điều kiện để reviewer quyết định"
                  : "Điều kiện duyệt"}
            </strong>
            <p>
              Bản {article.contentVersion ?? 0} · Đích: trang local của nhóm ·
              Không gọi WordPress
            </p>
          </div>
          {article.status === "published" ? (
            article.approvalCurrent ? (
              <a
                className="button button-primary"
                href={`/preview/${article.id}`}
                target="_blank"
                rel="noreferrer"
              >
                Xem bản duyệt local <ExternalLink size={15} />
              </a>
            ) : (
              <p>
                Preview bị khóa. Cần kiểm tra phiên bản và bằng chứng hiện hành;
                bản đã đăng chưa hỗ trợ sửa qua giao diện.
              </p>
            )
          ) : role !== "reviewer" && article.status === "review" ? (
            <p>
              {role === "writer"
                ? "Bản thảo đang chờ người duyệt. Tài khoản writer không có quyền phê duyệt hoặc trả bài."
                : "Chế độ chỉ đọc. Quản trị viên không có quyền phê duyệt bài."}
            </p>
          ) : article.status === "review" ? (
            <>
              <button
                className="button button-primary"
                disabled={!ready || !!pending || !connected}
                onClick={() => setApprovalOpen(true)}
              >
                <Check size={15} />
                Duyệt và đăng thử nghiệm
              </button>
              <button
                className="button button-secondary"
                disabled={!!pending || !connected}
                onClick={() => setRejectOpen(true)}
              >
                <RotateCcw size={14} />
                Yêu cầu sửa
              </button>
              {!ready && (
                <div className="approval-reasons">
                  <strong>Chưa thể duyệt vì:</strong>
                  <ul>
                    {blockers.map((item, index) => (
                      <li key={index}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          ) : (
            <>
              <p>
                {running
                  ? "Chờ xử lý hoàn tất trước khi duyệt."
                  : article.status === "rejected"
                    ? "Ghi chú yêu cầu sửa được giữ trong Lịch sử. Sửa bài hoặc chạy lại toàn bộ khi phù hợp."
                    : "Tạo bản thảo và hoàn tất kiểm tra trước khi duyệt."}
              </p>
              {role === "writer" && !running && (
                <button
                  className="button button-primary"
                  disabled={!canRun || !!pending}
                  onClick={() => void action("run")}
                >
                  <Play size={15} />
                  {article.status === "draft"
                    ? "Bắt đầu tạo bài"
                    : live
                      ? "Chạy lại toàn bộ với AI"
                      : "Chạy lại dữ liệu mẫu"}
                </button>
              )}
            </>
          )}
          {error && (
            <p className="error-inline" role="alert">
              {error}
            </p>
          )}
        </section>
      )}
      <Modal
        open={approvalOpen}
        onOpenChange={setApprovalOpen}
        title="Duyệt và đăng thử nghiệm"
        description={`Bạn đang quyết định cho bản ${article.contentVersion ?? 0} của bài này.`}
      >
        <div className="form-stack">
          <h3>{article.title}</h3>
          <p>
            Đích: trang thử nghiệm local của nhóm, có noindex.{" "}
            {live
              ? hasWebSources
                ? "Bài có AI hỗ trợ, đối chiếu với bản lưu nguồn web."
                : "Bài có AI hỗ trợ, đối chiếu trong kho nguồn mẫu."
              : "Đây là bài và báo cáo mẫu, chưa phải kết quả AI."}
          </p>
          <p>
            {ready
              ? "Báo cáo hiện hành đủ điều kiện; server sẽ kiểm tra lại trước khi đăng."
              : "Điều kiện đã thay đổi. Vui lòng đóng và xem lại báo cáo."}
          </p>
          {error && (
            <p className="error-inline" role="alert">
              {error}
            </p>
          )}
          <div className="modal-actions">
            <button
              className="button button-secondary"
              onClick={() => setApprovalOpen(false)}
              disabled={!!pending}
            >
              Quay lại đọc
            </button>
            <button
              className="button button-primary"
              disabled={!ready || !!pending || !connected}
              onClick={() => void action("approve")}
            >
              {pending ? (
                <Loader2 size={15} className="spin" />
              ) : (
                <Check size={15} />
              )}
              Xác nhận duyệt bản này
            </button>
          </div>
        </div>
      </Modal>
      <Modal
        open={rejectOpen}
        onOpenChange={setRejectOpen}
        title="Yêu cầu sửa bài"
        description="Lưu ghi chú và chuyển bài sang Cần sửa; hệ thống chưa tự chạy lại."
      >
        <form
          className="form-stack"
          onSubmit={(event) => {
            event.preventDefault();
            void action("reject");
          }}
        >
          <label>
            Lý do yêu cầu sửa
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              minLength={5}
              maxLength={1000}
              rows={4}
              required
              placeholder="Ví dụ: Gỡ số liệu chưa có nguồn…"
            />
          </label>
          {error && (
            <p className="error-inline" role="alert">
              {error}
            </p>
          )}
          <div className="modal-actions">
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setRejectOpen(false)}
              disabled={!!pending}
            >
              <X size={14} />
              Hủy
            </button>
            <button
              className="button button-primary"
              disabled={!!pending || !connected}
            >
              Lưu yêu cầu sửa <ArrowRight size={15} />
            </button>
          </div>
        </form>
      </Modal>
      <Modal
        open={!!sourceOpen}
        onOpenChange={(open) => {
          if (!open) setSourceOpen(null);
        }}
        title={sourceOpen?.title || "Nguồn tài liệu"}
        description={
          sourceOpen?.originalUrl || "Nguồn mẫu tự biên soạn, chưa có URL gốc."
        }
      >
        {sourceOpen && <SourceDetails source={sourceOpen} />}
      </Modal>
    </>
  );
}
