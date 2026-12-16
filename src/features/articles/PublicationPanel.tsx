import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ArrowRight,
  CircleAlert,
  ExternalLink,
  Globe2,
  Settings2,
} from "lucide-react";
import { api, post } from "../../api";
import type { Article } from "../../types";
import type { Role } from "../../auth";
import { Modal } from "../../components";
import "./publication.css";

type Submission = {
  revisionId: string;
  submissionId?: string;
  approvalId?: string;
  contentApproved: boolean;
  internalApprovalId?: string | null;
  canApproveInternally?: boolean;
  canSendDraftOnApproval: boolean;
  approvedDraftSite: Config["site"];
  draftError: string | null;
  contentGateReasons: string[];
  contentWarnings: string[];
  gateReasons: string[];
  decisions: { id: string; decision: string; reason: string; actor: string; blockers?: string[] }[];
};
type Config = {
  site: { id: string; url: string } | null;
  ready: boolean;
  embedJsonld?: boolean;
};
type Connection = {
  configured: boolean;
  connected: boolean;
  publishSiteUrl?: string;
  publishSiteId?: string;
};
type SchemaResult = {
  valid: boolean;
  errors: string[];
  jsonld?: unknown;
  revisionId?: string;
};
type Job = {
  id: string;
  state: string;
  payloadHash: string;
  error?: string;
  reconcileReason?: string;
  payload: {
    action: string;
    revisionId: string;
    contentApprovalId?: string;
    jsonldEmbedded?: boolean;
    targetUrl: string;
    remoteId?: string;
    site: { id: string; url: string };
    body: { status?: string };
  };
  result?: { url?: string; remoteId?: string; status?: string };
};
type Profile = {
  author?: { "@type": string; name: string };
  publisher?: { "@type": string; name: string };
};
const jsonldOmitted = "Nội dung gửi không kèm JSON-LD. Kết quả kiểm tra vẫn lưu trong Folia.";

const states: Record<string, string> = {
  awaiting_approval: "Chờ xác nhận đích",
  queued: "Đã xác nhận, chờ gửi",
  running: "Đang gửi",
  succeeded: "Hoàn tất",
  uncertain: "Chưa rõ kết quả, cần đối soát",
  failed: "Thất bại",
  cancelled: "Đã hủy",
};

function PublicationStatus({
  tone,
  children,
}: {
  tone: "waiting" | "ready" | "neutral" | "error";
  children: ReactNode;
}) {
  return (
    <span className={`status-tag publication-status is-${tone}`}>
      <span className="status-dot" aria-hidden="true" />
      {children}
    </span>
  );
}

const actions = {
  draft: "Tạo/cập nhật nháp WordPress",
  publish: "Xuất bản",
  update: "Cập nhật bài đã đăng",
  slug: "Đổi slug bài đã đăng",
  delete: "Chuyển bài vào thùng rác",
};

function actionLabel(action: string) {
  return Object.hasOwn(actions, action)
    ? actions[action as keyof typeof actions]
    : action;
}

function jobTone(state: string) {
  if (state === "succeeded") return "ready";
  if (state === "failed") return "error";
  return state === "cancelled" ? "neutral" : "waiting";
}

export default function PublicationPanel({
  article,
  role,
  canPublish,
  connected,
  refresh,
  onOpenSettings,
  onOpenReview,
}: {
  article: Article;
  role: Role;
  canPublish?: boolean;
  onOpenSettings: () => void;
  onOpenReview: () => void;
  connected: boolean;
  refresh: () => Promise<void>;
}) {
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [config, setConfig] = useState<Config | null>(null);
  const [connection, setConnection] = useState<Connection | null>(null);
  const mayConfirm = canPublish ?? role === "reviewer";
  const mayExecute = canPublish ?? (role === "writer" || role === "reviewer");
  const mayPrepare =
    role === "writer" || role === "owner" || canPublish === true;
  const [schema, setSchema] = useState<SchemaResult | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [profile, setProfile] = useState<Profile>({});
  const [author, setAuthor] = useState("");
  const [publisher, setPublisher] = useState("");
  const [reason, setReason] = useState("");
  const [approvalConfirm, setApprovalConfirm] = useState<{
    revisionId: string;
    submissionId: string;
    site: Config["site"];
    reason: string;
    warnings: string[];
    blockers: string[];
  } | null>(null);
  const approveButton = useRef<HTMLButtonElement>(null);
  const approvalHeading = useRef<HTMLHeadingElement>(null);
  const [action, setAction] = useState("draft");
  const [remoteIdInput, setRemoteId] = useState<string>();

  const [slug, setSlug] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [reconciliation, setReconciliation] = useState<{ id: string; reason: string } | null>(null);
  const [confirm, setConfirm] = useState<{ job: Job; action: string } | null>(
    null,
  );
  const gate = useRef(false);
  const requestKey = useRef<string | null>(null);
  const generation = useRef(0);
  const base = `/articles/${encodeURIComponent(article.id)}`;
  const load = useCallback(async () => {
    const ticket = ++generation.current;
    const [s, c, m, j, p, w] = await Promise.all([
      api<Submission>(`${base}/submission`),
      api<Config>("/wordpress/publication-config"),
      api<SchemaResult>(`${base}/schema`),
      api<{ items: Job[] }>(`${base}/publication`),
      api<Profile>("/brand/schema-profile"),
      api<Connection>("/wordpress"),
    ]);
    if (ticket !== generation.current) return;
    if (!Array.isArray(s.contentGateReasons))
      throw new Error(
        "Backend đang dùng phiên bản cũ. Khởi động lại backend để nạp luồng duyệt mới.",
      );
    setSubmission(s);
    setConfig(c);
    setConnection(w);
    setSchema(m);
    setJobs(j.items);
    setProfile(p);
    setLoadError("");
  }, [base]);
  useEffect(() => {
    requestKey.current = null;
    void load().catch((e) => setLoadError(e.message));
    const timer = setInterval(() => {
      if (!document.hidden) void load().catch((e) => setLoadError(e.message));
    }, 3000);
    return () => {
      clearInterval(timer);
      generation.current++;
    };
  }, [load, article.contentVersion]);
  async function mutate(path: string, body: unknown, method = "POST") {
    if (gate.current || !connected || loadError) return;
    gate.current = true;
    setBusy(true);
    setError("");
    try {
      if (method === "PUT")
        await api(path, { method, body: JSON.stringify(body) });
      else if (path.endsWith("/reconcile")) {
        const job = await post<Job>(path, body);
        setReconciliation(job.reconcileReason ? { id: job.id, reason: job.reconcileReason } : null);
      } else await post(path, body);
      requestKey.current = null;
      await load();
      setApprovalConfirm(null);
      setConfirm(null);
      await refresh();
    } catch (e) {
      setError((e as Error).message);
      // Reload authoritative state after an ambiguous HTTP response. Never auto-execute.
      try {
        await load();
      } catch {
        /* keep the original error visible */
      }
    } finally {
      gate.current = false;
      setBusy(false);
    }
  }
  const disabled = busy || !connected || !!loadError || !submission;
  const reasonValid = reason.trim().length >= 5;
  const reject = () => {
    if (!submission) return;
    return mutate(`${base}/decide`, {
      revisionId: submission.revisionId,
      submissionId: submission.submissionId,
      decision: "reject",
      reason,
    });
  };
  const approve = () => {
    if (!approvalConfirm) return;
    return mutate(`${base}/decide`, {
      revisionId: approvalConfirm.revisionId,
      submissionId: approvalConfirm.submissionId,
      decision: approvalConfirm.blockers.length ? "approve_internal" : "approve",
      reason: approvalConfirm.reason,
      ...(approvalConfirm.blockers.length
        ? { blockers: approvalConfirm.blockers }
        : approvalConfirm.site ? { draftSite: approvalConfirm.site } : {}),
    });
  };
  const draftJobs = jobs.filter((job) => job.payload.action === "draft").reverse();
  const currentSiteDrafts = draftJobs.filter((job) =>
    job.payload.site.id === config?.site?.id && job.payload.site.url === config?.site?.url,
  );
  const shownDraft = submission?.approvedDraftSite
    ? draftJobs.find((job) => job.payload.contentApprovalId === submission.approvalId)
    : currentSiteDrafts.find((job) => job.payload.revisionId === submission?.revisionId);
  const unresolvedDraft = currentSiteDrafts.some((job) => ["running", "uncertain"].includes(job.state));
  const sentDraft = currentSiteDrafts.find((job) => job.result?.status === "draft");
  const remoteId = remoteIdInput ?? sentDraft?.result?.remoteId ?? "";
  const propose = async () => {
    if (!submission || !config?.site) return;
    requestKey.current ||= crypto.randomUUID();
    await mutate(`${base}/publication`, {
      revisionId: submission.revisionId,
      site: config.site,
      action,
      requestId: requestKey.current,
      ...(remoteId ? { remoteId } : {}),
      ...(action === "slug" ? { slug } : {}),
    });
  };
  const currentSchema =
    schema?.valid && schema.revisionId === submission?.revisionId;
  const contentIssues = (submission?.contentGateReasons ?? []).filter(Boolean);
  const draftSite = !contentIssues.length && submission?.canSendDraftOnApproval && config?.ready ? config.site : null;
  const mayApproveInternally = submission?.canApproveInternally && !submission.internalApprovalId;
  const internalConfirm = !!approvalConfirm?.blockers.length;
  const approvalChanged = !!approvalConfirm && (
    approvalConfirm.revisionId !== submission?.revisionId ||
    approvalConfirm.submissionId !== submission?.submissionId ||
    JSON.stringify(approvalConfirm.blockers) !== JSON.stringify(contentIssues) ||
    (internalConfirm ? !mayApproveInternally : (
      approvalConfirm.site?.id !== draftSite?.id ||
      approvalConfirm.site?.url !== draftSite?.url ||
      JSON.stringify(approvalConfirm.warnings) !== JSON.stringify(submission?.contentWarnings ?? [])
    ))
  );
  const draftOutcome = !submission?.contentApproved ? null
    : shownDraft?.state === "uncertain" ? "Chưa rõ kết quả gửi bản nháp. Đối soát trong lịch sử trước khi thử lại."
    : shownDraft?.state === "running" ? "Đang gửi bản nháp WordPress…"
    : shownDraft?.state === "succeeded" ? "Đã gửi bản nháp WordPress."
    : submission.draftError ? `Chưa gửi bản nháp WordPress: ${submission.draftError}`
    : shownDraft?.state === "queued" ? "Bản nháp chưa gửi. Xem yêu cầu trong lịch sử."
    : submission.approvedDraftSite ? "Bản nháp chưa được xác nhận. Kiểm tra lịch sử trước khi gửi."
    : null;
  const otherIssues = (submission?.gateReasons ?? []).filter(
    (issue) =>
      issue &&
      !contentIssues.includes(issue) &&
      !issue.startsWith("Thiếu JSON-LD"),
  );
  const needsRemoteId = ["update", "delete", "slug"].includes(action);
  const mayRequest =
    mayPrepare &&
    config?.ready &&
    !unresolvedDraft &&
    currentSchema &&
    !submission?.gateReasons.length &&
    submission?.contentApproved;
  const destination = config?.ready
    ? config.site?.url
    : connection?.publishSiteUrl;
  const destinationStatus = config?.ready
    ? "Sẵn sàng"
    : loadError
      ? "Chưa rõ"
      : !connection
        ? "Đang kiểm tra…"
        : connection.connected
          ? "Chưa thể xuất bản"
          : connection.configured
            ? "Chưa cấp quyền"
            : "Chưa cấu hình";
  const destinationHint =
    !config?.ready &&
    connection &&
    (connection.connected
      ? "Kiểm tra lại cấu hình website được phép xuất bản với quản trị viên."
      : connection.configured
        ? "Chủ tòa soạn cần cấp quyền WordPress trong cài đặt."
        : "Quản trị viên cần thiết lập tích hợp WordPress cho Folia.");
  const contentStatus = submission?.contentApproved
    ? "Đã duyệt"
    : !submission
      ? "Chưa rõ"
      : submission.internalApprovalId
        ? "Đã duyệt nội bộ, còn mục cần xử lý"
        : contentIssues.length
          ? "Cần xử lý"
          : submission.submissionId
            ? "Chờ duyệt"
            : "Chưa gửi";
  const requestHint = loadError
    ? "Tải lại trạng thái trước khi lập yêu cầu."
    : !connected
      ? "Mất kết nối máy chủ. Hãy thử lại khi có kết nối."
      : unresolvedDraft
        ? "Kiểm tra kết quả gửi bản nháp trong lịch sử trước khi lập yêu cầu mới."
        : !submission
        ? "Đang kiểm tra điều kiện xuất bản…"
        : !config?.ready
          ? "Thiết lập website đích trước khi lập yêu cầu."
          : contentIssues.length
            ? "Xử lý các mục còn thiếu trong phần Duyệt nội dung."
            : !submission.contentApproved
              ? "Nội dung cần được duyệt trước khi lập yêu cầu này."
              : !currentSchema
                ? "Cần JSON-LD hợp lệ cho phiên bản hiện tại."
                : !mayRequest
                  ? "Xử lý các điều kiện xuất bản còn thiếu."
                  : needsRemoteId && !remoteId.trim()
                    ? "Nhập ID bài WordPress để tiếp tục."
                    : action === "slug" && !slug.trim()
                      ? "Nhập slug mới để tiếp tục."
                      : "Lập yêu cầu không gửi bài lên WordPress.";
  return (
    <section
      id="article-decision"
      className="publication-panel"
      aria-label="Duyệt và xuất bản"
    >
      {loadError && (
        <div className="publication-alert" role="alert">
          <CircleAlert size={16} aria-hidden="true" />
          <span>Không tải được trạng thái: {loadError}</span>
          <button
            type="button"
            className="text-link"
            onClick={() => void load().catch((e) => setLoadError(e.message))}
          >
            Tải lại
          </button>
        </div>
      )}
      {error && (
        <p className="error-inline" role="alert">
          {error}
        </p>
      )}
      <section
        className="publication-destination"
        aria-labelledby="publication-destination-heading"
      >
        <span className="publication-site-icon">
          <Globe2 size={20} aria-hidden="true" />
        </span>
        <div className="publication-site-copy">
          <div className="publication-section-heading">
            <h2 id="publication-destination-heading">Website đích</h2>
            <PublicationStatus
              tone={
                loadError || !connection
                  ? "neutral"
                  : config?.ready
                    ? "ready"
                    : "waiting"
              }
            >
              {destinationStatus}
            </PublicationStatus>
          </div>
          {destination && (
            <a
              className="publication-link"
              href={destination}
              target="_blank"
              rel="noreferrer"
            >
              <span>{destination}</span>
              <ExternalLink size={13} aria-hidden="true" />
            </a>
          )}
          {destinationHint && <p>{destinationHint}</p>}
          {config?.ready && config.embedJsonld === false && <p>{jsonldOmitted}</p>}
        </div>
        <button
          type="button"
          className="button button-secondary"
          onClick={onOpenSettings}
        >
          <Settings2 size={15} aria-hidden="true" /> Cài đặt tòa soạn
        </button>
      </section>
      <div className="publication-columns">
        <section
          className="publication-group"
          aria-labelledby="publication-conditions-heading"
        >
          <h2 id="publication-conditions-heading">Điều kiện xuất bản</h2>
          <div className="publication-condition">
            <div className="publication-section-heading">
              <h3 ref={approvalHeading} tabIndex={-1}>Duyệt nội dung</h3>
              <PublicationStatus
                tone={
                  submission?.contentApproved
                    ? "ready"
                    : submission
                      ? "waiting"
                      : "neutral"
                }
              >
                {contentStatus}
              </PublicationStatus>
            </div>
            {submission && (
              <p>
                {submission.contentApproved
                  ? "Nội dung đã được duyệt cho bản hiện tại."
                  : submission.internalApprovalId
                    ? "Cần xử lý các mục chặn và duyệt lại trước khi gửi lên WordPress."
                    : submission.submissionId
                      ? "Bản hiện tại đã gửi người duyệt."
                      : "Chưa gửi duyệt bản hiện tại."}
              </p>
            )}
            {draftOutcome && <p className="publication-note" role="status">{draftOutcome}</p>}
            {!!contentIssues.length && (
              <>
                <details className="publication-issue-details">
                  <summary>
                    {contentIssues.length} mục cần xử lý trước khi duyệt
                  </summary>
                  <ul className="publication-issue-list" role="list">
                    {contentIssues.map((issue) => (
                      <li key={issue}>{issue}</li>
                    ))}
                  </ul>
                </details>
                <button
                  type="button"
                  className="text-link publication-link"
                  onClick={onOpenReview}
                >
                  Mở kiểm tra bài <ArrowRight size={14} aria-hidden="true" />
                </button>
              </>
            )}
            {submission?.decisions.length ? (
              <details>
                <summary>Lịch sử quyết định</summary>
                <ul>
                  {submission.decisions.map((d) => (
                    <li key={d.id}>
                      {d.actor} ({d.decision === "approve_internal" ? "Duyệt nội bộ" : d.decision}): {d.reason}
                      {!!d.blockers?.length && (
                        <ul className="publication-issue-list" role="list">
                          {d.blockers.map((blocker) => <li key={blocker}>{blocker}</li>)}
                        </ul>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
            {(role === "writer" || role === "owner") && (
              <div className="publication-actions">
                <button
                  className="button button-primary"
                  disabled={disabled || !!submission?.submissionId}
                  onClick={() =>
                    void mutate(`${base}/submit`, {
                      revisionId: submission?.revisionId,
                    })
                  }
                >
                  Gửi duyệt nội dung
                </button>
                {submission?.submissionId && (
                  <button
                    className="button button-secondary"
                    disabled={disabled}
                    onClick={() =>
                      void mutate(`${base}/withdraw`, {
                        revisionId: submission.revisionId,
                        submissionId: submission.submissionId,
                      })
                    }
                  >
                    Rút bản gửi duyệt
                  </button>
                )}
              </div>
            )}
            {(role === "reviewer" || role === "owner") &&
              submission?.submissionId &&
              !submission.approvalId &&
              !submission.contentApproved && (
                <>
                  <label>
                    Nhận xét quyết định
                    <textarea
                      value={reason}
                      maxLength={1000}
                      onChange={(e) => setReason(e.target.value)}
                    />
                  </label>
                  <div className="publication-actions">
                    <button
                      ref={approveButton}
                      className="button button-primary"
                      disabled={disabled || !reasonValid || (!!contentIssues.length && !mayApproveInternally)}
                      onClick={() => {
                        if (!submission.submissionId) return;
                        setError("");
                        setApprovalConfirm({
                          revisionId: submission.revisionId,
                          submissionId: submission.submissionId,
                          site: draftSite,
                          reason: reason.trim(),
                          warnings: submission.contentWarnings ?? [],
                          blockers: contentIssues,
                        });
                      }}
                    >
                      Duyệt nội dung
                    </button>
                    <button
                      className="button button-secondary"
                      disabled={disabled || !reasonValid}
                      onClick={() => void reject()}
                    >
                      Trả về sửa
                    </button>
                  </div>
                </>
              )}
          </div>
          <div className="publication-condition">
            <div className="publication-section-heading">
              <h3>JSON-LD</h3>
              <PublicationStatus
                tone={currentSchema ? "ready" : schema ? "waiting" : "neutral"}
              >
                {currentSchema
                  ? "Hợp lệ"
                  : schema
                    ? "Chưa sẵn sàng"
                    : "Chưa rõ"}
              </PublicationStatus>
            </div>
            {currentSchema && <p>JSON-LD hợp lệ cho bản hiện tại.</p>}
            {!currentSchema && schema?.errors.length ? (
              <details className="publication-issue-details">
                <summary>
                  {schema.errors.length} mục cần kiểm tra trong JSON-LD
                </summary>
                <ul className="publication-issue-list" role="list">
                  {schema.errors.map((issue, index) => (
                    <li key={index}>{issue}</li>
                  ))}
                </ul>
              </details>
            ) : null}
            {submission && !currentSchema && (
              <p>
                {!profile.author || !profile.publisher
                  ? "Nhờ quản trị viên hoặc chủ tòa soạn thiết lập tác giả và đơn vị xuất bản."
                  : !submission.contentApproved
                    ? "Duyệt nội dung trước khi tạo JSON-LD."
                    : "Tạo JSON-LD cho phiên bản hiện tại."}
              </p>
            )}
            {(role === "admin" || role === "owner") && (
              <details>
                <summary>Thiết lập tác giả và đơn vị xuất bản</summary>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void mutate(
                      "/brand/schema-profile",
                      {
                        author: { "@type": "Person", name: author },
                        publisher: { "@type": "Organization", name: publisher },
                      },
                      "PUT",
                    );
                  }}
                >
                  <label>
                    Tác giả
                    <input
                      value={author}
                      placeholder={profile.author?.name}
                      onChange={(e) => setAuthor(e.target.value)}
                      required
                    />
                  </label>
                  <label>
                    Đơn vị xuất bản (đúng tên thương hiệu)
                    <input
                      value={publisher}
                      placeholder={profile.publisher?.name}
                      onChange={(e) => setPublisher(e.target.value)}
                      required
                    />
                  </label>
                  <p>
                    Thay cấu hình sẽ yêu cầu kiểm tra và duyệt lại các bài liên
                    quan.
                  </p>
                  <button
                    className="button button-secondary"
                    disabled={disabled}
                  >
                    Lưu tác giả và đơn vị xuất bản
                  </button>
                </form>
              </details>
            )}
            {mayPrepare && (
              <button
                className="button button-secondary"
                disabled={
                  disabled ||
                  !submission?.contentApproved ||
                  !profile.author ||
                  !profile.publisher
                }
                onClick={() =>
                  void mutate(`${base}/schema`, {
                    revisionId: submission?.revisionId,
                    mode: "deterministic",
                  })
                }
              >
                Sinh và kiểm tra JSON-LD
              </button>
            )}
            {schema?.jsonld != null && (
              <details>
                <summary>Xem JSON-LD</summary>
                <pre>{JSON.stringify(schema.jsonld, null, 2)}</pre>
              </details>
            )}
          </div>
          {!!otherIssues.length && (
            <div className="publication-condition">
              <details className="publication-issue-details">
                <summary>{otherIssues.length} điều kiện khác cần xử lý</summary>
                <ul className="publication-issue-list" role="list">
                  {otherIssues.map((issue) => (
                    <li key={issue}>{issue}</li>
                  ))}
                </ul>
              </details>
            </div>
          )}
        </section>
        <section
          className="publication-group"
          aria-labelledby="publication-request-heading"
        >
          <h2 id="publication-request-heading">Yêu cầu WordPress</h2>
          {mayPrepare ? (
            <div className="publication-request-fields">
              <div className="publication-field">
                <label htmlFor="publication-action">Thao tác</label>
                <select
                  id="publication-action"
                  value={action}
                  onChange={(e) => {
                    setAction(e.target.value);
                    requestKey.current = null;
                  }}
                >
                  {Object.entries(actions).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <label>
                {needsRemoteId
                  ? "ID bài WordPress (bắt buộc)"
                  : "ID bài WordPress (nếu dùng lại bài đã có)"}
                <input
                  value={remoteId}
                  inputMode="numeric"
                  onChange={(e) => {
                    setRemoteId(e.target.value);
                    requestKey.current = null;
                  }}
                />
              </label>
              {action === "slug" && (
                <label>
                  Slug mới
                  <input
                    value={slug}
                    onChange={(e) => {
                      setSlug(e.target.value);
                      requestKey.current = null;
                    }}
                  />
                </label>
              )}
              <div className="publication-request-footer">
                <p id="publication-request-hint">{requestHint}</p>
                <button
                  className="button button-primary"
                  aria-describedby="publication-request-hint"
                  disabled={
                    disabled ||
                    !mayRequest ||
                    (needsRemoteId && !remoteId.trim()) ||
                    (action === "slug" && !slug.trim())
                  }
                  onClick={() => void propose()}
                >
                  Lập yêu cầu WordPress
                </button>
              </div>
            </div>
          ) : (
            <p className="publication-note">
              Người có quyền chuẩn bị bài đăng sẽ lập yêu cầu WordPress.
            </p>
          )}
        </section>
      </div>
      <section
        className="publication-group"
        aria-labelledby="publication-history-heading"
      >
        <h2 id="publication-history-heading">Lịch sử yêu cầu</h2>
        {submission && !jobs.length && (
          <p className="publication-note">
            Chưa có yêu cầu WordPress cho bài này.
          </p>
        )}
        {jobs.map((job) => (
          <div className="publication-job publication-condition" key={job.id}>
            <div className="publication-section-heading">
              <h3>{actionLabel(job.payload.action)}</h3>
              <PublicationStatus tone={jobTone(job.state)}>
                {states[job.state] || job.state}
              </PublicationStatus>
            </div>
            <p>Đích: {job.payload.targetUrl}</p>
            {job.error && <p role="alert">{job.error}</p>}
            {job.state === "uncertain" && reconciliation?.id === job.id && <p role="status">{reconciliation.reason}</p>}
            {job.result?.remoteId && (
              <p>
                ID bài WordPress: {job.result.remoteId}, {job.result.status}
              </p>
            )}
            {job.result?.url && (
              <a
                className="publication-link"
                href={job.result.url}
                target="_blank"
                rel="noreferrer"
              >
                Xem kết quả WordPress{" "}
                <ExternalLink size={13} aria-hidden="true" />
              </a>
            )}
            <div className="publication-actions">
              {mayConfirm && job.state === "awaiting_approval" && (
                <button
                  className="button button-secondary"
                  disabled={disabled}
                  onClick={() => {
                    setReason("");
                    setConfirm({ job, action: "confirm" });
                  }}
                >
                  Xem và xác nhận đích
                </button>
              )}
              {(role === "owner" ||
                (role === "reviewer" && canPublish !== false) ||
                mayConfirm) &&
                ["awaiting_approval", "queued"].includes(job.state) && (
                  <button
                    className="button button-secondary"
                    disabled={disabled}
                    onClick={() => {
                      setReason("");
                      setConfirm({ job, action: "cancel" });
                    }}
                  >
                    Hủy yêu cầu
                  </button>
                )}
              {mayExecute && job.state === "queued" && (
                <button
                  className="button button-primary"
                  disabled={disabled}
                  onClick={() => {
                    setReason("");
                    setConfirm({ job, action: "execute" });
                  }}
                >
                  Gửi thao tác đã xác nhận
                </button>
              )}
              {mayConfirm && job.state === "uncertain" && (
                <button
                  className="button button-secondary"
                  disabled={disabled}
                  onClick={() =>
                    void mutate(`/publication-jobs/${job.id}/reconcile`, {})
                  }
                >
                  Đối soát kết quả (chỉ đọc)
                </button>
              )}
            </div>
          </div>
        ))}
      </section>
      <Modal
        open={!!approvalConfirm}
        onOpenChange={(open) => {
          if (!busy && !open) setApprovalConfirm(null);
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          (approveButton.current ?? approvalHeading.current)?.focus();
        }}
        title={internalConfirm ? "Xác nhận duyệt nội bộ" : "Xác nhận duyệt nội dung"}
        description={internalConfirm
          ? "Chỉ lưu quyết định nội bộ. Không gửi WordPress. Cần xử lý các mục chặn và duyệt lại trước khi gửi nháp hoặc đăng."
          : approvalConfirm?.site
            ? "Folia sẽ kiểm tra JSON-LD và gửi bản nháp nếu hợp lệ. Bài không được đăng công khai."
            : submission?.canSendDraftOnApproval
              ? "Website đích chưa sẵn sàng. Chỉ lưu quyết định duyệt."
              : "Tài khoản này không có quyền gửi bản nháp WordPress ở đây. Chỉ lưu quyết định duyệt."}
      >
        {approvalConfirm && (
          <div className="form-stack publication-approval-confirm">
            <p><strong>{article.title}</strong></p>
            {approvalConfirm.site && <p>Website đích: {approvalConfirm.site.url}</p>}
            {approvalConfirm.site && config?.embedJsonld === false && <p>{jsonldOmitted}</p>}
            <p>Nhận xét: {approvalConfirm.reason}</p>
            {!!approvalConfirm.warnings.length && (
              <div>
                <p><strong>Góp ý không chặn duyệt</strong></p>
                <ul className="publication-issue-list" role="list">
                  {approvalConfirm.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                </ul>
              </div>
            )}
            {internalConfirm && (
              <div>
                <p><strong>Mục chặn còn lại</strong></p>
                <ul className="publication-issue-list" role="list">
                  {approvalConfirm.blockers.map((blocker) => <li key={blocker}>{blocker}</li>)}
                </ul>
              </div>
            )}
            {error && <p role="alert">{error}</p>}
            {!busy && !error && approvalChanged && (
              <p role="alert">Điều kiện duyệt đã đổi. Đóng hộp thoại và kiểm tra lại.</p>
            )}
            <div className="publication-actions">
              <button type="button" className="button button-secondary" disabled={busy}
                onClick={() => setApprovalConfirm(null)}>
                Quay lại
              </button>
              <button type="button" className="button button-primary"
                disabled={disabled || approvalChanged || !!submission?.approvalId}
                onClick={() => void approve()}>
                {busy ? "Đang xử lý…" : internalConfirm ? "Vẫn duyệt nội bộ"
                  : approvalConfirm.site ? "Xác nhận duyệt và gửi nháp" : "Xác nhận duyệt"}
              </button>
            </div>
          </div>
        )}
      </Modal>
      <Modal
        open={!!confirm}
        onOpenChange={(open) => {
          if (!busy && !open) setConfirm(null);
        }}
        title={
          confirm?.action === "execute"
            ? "Gửi thao tác tới WordPress"
            : "Xác nhận yêu cầu WordPress"
        }
      >
        {confirm && (
          <div className="form-stack">
            <p>
              Thao tác:{" "}
              <strong>{actionLabel(confirm.job.payload.action)}</strong>, trạng
              thái đích: {confirm.job.payload.body.status || "trash"}
            </p>
            <p>Website: {confirm.job.payload.site.url}</p>
            <p>URL bài: {confirm.job.payload.targetUrl}</p>
            {confirm.action !== "cancel" && confirm.job.payload.action !== "delete" &&
              confirm.job.payload.jsonldEmbedded === false && <p>{jsonldOmitted}</p>}
            {confirm.action !== "execute" && (
              <label>
                Lý do xác nhận
                <textarea
                  value={reason}
                  maxLength={1000}
                  onChange={(e) => setReason(e.target.value)}
                />
              </label>
            )}
            {error && <p role="alert">{error}</p>}
            <button
              className="button button-primary"
              disabled={
                disabled || (confirm.action !== "execute" && !reasonValid)
              }
              onClick={() =>
                void mutate(
                  `/publication-jobs/${confirm.job.id}/${confirm.action}`,
                  { payloadHash: confirm.job.payloadHash, reason },
                )
              }
            >
              Xác nhận{" "}
              {confirm.action === "cancel"
                ? "hủy"
                : confirm.action === "execute"
                  ? "gửi"
                  : "đích và nội dung"}
            </button>
          </div>
        )}
      </Modal>
    </section>
  );
}
