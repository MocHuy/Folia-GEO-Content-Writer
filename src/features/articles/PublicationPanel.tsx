import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowRight,
  Check,
  CircleAlert,
  ClipboardList,
  ExternalLink,
  ChevronDown,
  UserRound,
  History,
  Globe2,
  Link2,
  Send,
  Settings2,
} from "lucide-react";
import { api, post } from "../../api";
import type { Article } from "../../types";
import type { Role } from "../../auth";
import { Modal } from "../../components";
import { PublicationPreview, PublicationTechnical, type SchemaResult } from "./PublicationPreview";
import { MetadataPreview, PublicationMetadata, type SelectedMetadata } from "./PublicationMetadata";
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
  mode?: "wpcom" | "self_hosted" | null;
  site?: { id?: string; name?: string; url: string; mode?: string } | null;
  publishSiteUrl?: string;
  publishSiteId?: string;
  allowAnySite?: boolean;
  supportsSelfHosted?: boolean;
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
    body: { status?: string; title?: string };
    metadata?: SelectedMetadata;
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

const QUICK_APPROVE_REASONS = [
  "Đã đọc kỹ và đồng ý nội dung bài viết.",
  "Đã kiểm tra dẫn chứng và thông tin thương hiệu.",
];

const QUICK_CONFIRM_REASONS = ["Đã kiểm tra đúng website đích và nội dung bài viết."];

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

function StepBadge({ step, done }: { step: number; done: boolean }) {
  return (
    <span className={`publication-step-badge${done ? " is-done" : ""}`} aria-hidden="true">
      {done ? <Check size={12} strokeWidth={2.5} /> : step}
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
  return Object.hasOwn(actions, action) ? actions[action as keyof typeof actions] : action;
}

function jobTone(state: string) {
  if (state === "succeeded") return "ready";
  if (state === "failed") return "error";
  return state === "cancelled" ? "neutral" : "waiting";
}

type PublicationBundle = {
  previewHtml?: string;
  submission: Submission;
  config: Config;
  schema: SchemaResult;
  jobs: Job[];
  profile: Profile;
  connection: Connection;
};

type NewsroomPubCacheEntry = {
  config: Config;
  connection: Connection;
  profile: Profile;
};

type ArticlePubCacheEntry = {
  submission: Submission;
  schema: SchemaResult;
  jobs: Job[];
};

const newsroomPubCache = new Map<string, NewsroomPubCacheEntry>();
const articlePubCache = new Map<string, ArticlePubCacheEntry>();
const inflightPrefetches = new Map<string, Promise<PublicationBundle>>();

if (typeof window !== "undefined") {
  window.addEventListener("folio:wordpress-updated", () => {
    newsroomPubCache.clear();
    articlePubCache.clear();
  });
}

function pubNewsroomKey(newsroomId?: string) {
  return newsroomId || "__default__";
}

function pubArticleKey(
  article: Pick<Article, "id" | "contentVersion" | "contentHash">,
  newsroomId?: string,
) {
  return `${pubNewsroomKey(newsroomId)}:${article.id}:${article.contentVersion ?? 0}:${article.contentHash ?? ""}`;
}

async function fetchPublicationBundle(articleId: string): Promise<PublicationBundle> {
  const base = `/articles/${encodeURIComponent(articleId)}`;
  try {
    const bundle = await api<PublicationBundle>(`${base}/publication-state`);
    if (bundle && bundle.submission && bundle.config && bundle.connection) {
      return bundle;
    }
  } catch {
    // Fall back to individual endpoints if backend does not serve the combined route.
  }
  const [submission, config, schema, pubJobs, profile, connection] = await Promise.all([
    api<Submission>(`${base}/submission`),
    api<Config>("/wordpress/publication-config"),
    api<SchemaResult>(`${base}/schema`),
    api<{ items: Job[] }>(`${base}/publication`),
    api<Profile>("/brand/schema-profile"),
    api<Connection>("/wordpress"),
  ]);
  return {
    submission,
    config,
    schema,
    jobs: pubJobs.items,
    profile,
    connection,
  };
}

function storePublicationBundle(
  article: Pick<Article, "id" | "contentVersion" | "contentHash">,
  newsroomId: string | undefined,
  bundle: PublicationBundle,
) {
  newsroomPubCache.set(pubNewsroomKey(newsroomId), {
    config: bundle.config,
    connection: bundle.connection,
    profile: bundle.profile,
  });
  articlePubCache.set(pubArticleKey(article, newsroomId), {
    submission: bundle.submission,
    schema: bundle.schema,
    jobs: bundle.jobs,
  });
}

export function prefetchPublicationState(
  article: Pick<Article, "id" | "contentVersion" | "contentHash">,
  newsroomId?: string,
) {
  const key = pubArticleKey(article, newsroomId);
  if (inflightPrefetches.has(key)) return;
  const req = fetchPublicationBundle(article.id)
    .then((bundle) => {
      if (Array.isArray(bundle.submission.contentGateReasons)) {
        storePublicationBundle(article, newsroomId, bundle);
      }
      return bundle;
    })
    .finally(() => {
      inflightPrefetches.delete(key);
    });
  inflightPrefetches.set(key, req);
  void req.catch(() => {});
}

export default function PublicationPanel({
  article,
  newsroomId,
  brandName,
  role,
  canPublish,
  connected,
  refresh,
  notify,
  onOpenSettings,
  onOpenReview,
  onBackToArticle,
  onStartRefresh,
}: {
  article: Article;
  newsroomId?: string;
  brandName?: string;
  role: Role;
  canPublish?: boolean;
  onOpenSettings: () => void;
  onOpenReview: () => void;
  onBackToArticle?: () => void;
  onStartRefresh?: () => void;
  connected: boolean;
  refresh: () => Promise<void>;
  notify?: (message: string) => void;
}) {
  const cachedRoom = newsroomPubCache.get(pubNewsroomKey(newsroomId));
  const cachedArticle = articlePubCache.get(pubArticleKey(article, newsroomId));
  const [submission, setSubmission] = useState<Submission | null>(
    () => cachedArticle?.submission ?? null,
  );
  const [config, setConfig] = useState<Config | null>(() => cachedRoom?.config ?? null);
  const [connection, setConnection] = useState<Connection | null>(
    () => cachedRoom?.connection ?? null,
  );
  const mayConfirm = (role === "owner" || role === "reviewer") && canPublish !== false;
  const mayExecute = mayConfirm;
  const mayPrepare = role === "writer" || role === "owner" || canPublish === true;
  const canConfigureSite = role === "owner" || role === "admin";
  const [schema, setSchema] = useState<SchemaResult | null>(() => cachedArticle?.schema ?? null);
  const [jobs, setJobs] = useState<Job[]>(() => cachedArticle?.jobs ?? []);
  const [preview, setPreview] = useState<{ key: string; html?: string }>();
  const [metadataChoice, setMetadataChoice] = useState<{ key: string; value: SelectedMetadata }>();
  const previewKey = pubArticleKey(article, newsroomId);
  const metadataKey = JSON.stringify([previewKey, submission?.revisionId, config?.site]);
  const selection = metadataChoice?.key === metadataKey ? metadataChoice.value : undefined;
  const [profile, setProfile] = useState<Profile>(() => cachedRoom?.profile ?? {});
  const [author, setAuthor] = useState("");
  const [publisher, setPublisher] = useState("");
  const [profilePrefilled, setProfilePrefilled] = useState(false);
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
  const [action, setAction] = useState("publish");
  const [activePreviewDrawer, setActivePreviewDrawer] = useState<"profile" | "technical" | null>(
    null,
  );
  const [activeRecordDrawer, setActiveRecordDrawer] = useState<"decisions" | "jobs" | null>(null);
  const profilePanelRef = useRef<HTMLDivElement>(null);
  const [remoteIdInput, setRemoteId] = useState<string>();

  const [slug, setSlug] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [reconciliation, setReconciliation] = useState<{ id: string; reason: string } | null>(null);
  const [confirm, setConfirm] = useState<{ job: Job; action: string } | null>(null);
  const gate = useRef(false);
  const requestKey = useRef<{ fingerprint: string; id: string } | null>(null);
  const mountId = useRef(0);
  const inFlight = useRef<Promise<void> | null>(null);
  const loadSequence = useRef(0);
  const hasActiveJobRef = useRef(false);
  const base = `/articles/${encodeURIComponent(article.id)}`;

  const load = useCallback(
    async (force = false) => {
      if (inFlight.current && !force) return inFlight.current;
      const currentMount = mountId.current;
      const sequence = ++loadSequence.current;
      const articleCacheKey = pubArticleKey(article, newsroomId);
      const task = (async () => {
        const pendingPrefetch = !force ? inflightPrefetches.get(articleCacheKey) : undefined;
        const bundle = await (pendingPrefetch ?? fetchPublicationBundle(article.id));
        if (currentMount !== mountId.current || sequence !== loadSequence.current) return;
        const { submission: s, config: c, schema: m, jobs: items, profile: p, connection: w } =
          bundle;
        if (!Array.isArray(s.contentGateReasons))
          throw new Error(
            "Backend đang dùng phiên bản cũ. Khởi động lại backend để nạp luồng duyệt mới.",
          );
        storePublicationBundle(article, newsroomId, bundle);
        setSubmission(s);
        setConfig(c);
        setConnection(w);
        setSchema(m);
        setJobs(items);
        setPreview({ key: articleCacheKey, html: bundle.previewHtml });
        setProfile(p);
        setLoadError("");
        hasActiveJobRef.current =
          (!!s.submissionId && !s.contentApproved) ||
          items.some(
            (item) =>
              item.state === "running" ||
              item.state === "queued" ||
              item.state === "awaiting_approval",
          );
      })();
      inFlight.current = task;
      try {
        await task;
      } finally {
        if (inFlight.current === task) inFlight.current = null;
      }
    },
    [article.id, article.contentVersion, article.contentHash, newsroomId],
  );

  useEffect(() => {
    const activeMount = ++mountId.current;
    requestKey.current = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let stopped = false;

    const scheduleNext = () => {
      if (stopped || activeMount !== mountId.current) return;
      const delay = hasActiveJobRef.current ? 4000 : 12000;
      timer = setTimeout(() => {
        if (stopped || activeMount !== mountId.current) return;
        if (document.hidden) {
          scheduleNext();
          return;
        }
        void load()
          .catch((e) => {
            if (!stopped && activeMount === mountId.current) setLoadError((e as Error).message);
          })
          .finally(scheduleNext);
      }, delay);
    };

    void load(false)
      .catch((e) => {
        if (!stopped && activeMount === mountId.current) setLoadError((e as Error).message);
      })
      .finally(scheduleNext);

    const onUpdated = () => {
      newsroomPubCache.clear();
      articlePubCache.clear();
      void load(true).catch((e) => {
        if (!stopped && activeMount === mountId.current) setLoadError((e as Error).message);
      });
    };
    window.addEventListener("folio:wordpress-updated", onUpdated);
    return () => {
      stopped = true;
      mountId.current++;
      if (timer) clearTimeout(timer);
      window.removeEventListener("folio:wordpress-updated", onUpdated);
    };
  }, [load, article.contentVersion]);

  useEffect(() => {
    if (profilePrefilled || !submission) return;
    const defaultAuthor = profile.author?.name || (brandName ? `Ban biên tập ${brandName}` : "");
    const defaultPublisher = profile.publisher?.name || brandName || "";
    if (defaultAuthor || defaultPublisher) {
      setAuthor((prev) => prev || defaultAuthor);
      setPublisher((prev) => prev || defaultPublisher);
      setProfilePrefilled(true);
    }
  }, [profile.author?.name, profile.publisher?.name, brandName, profilePrefilled, submission]);

  async function mutate<T = unknown>(
    path: string,
    body: unknown,
    method = "POST",
    successToast?: string,
  ): Promise<T | undefined> {
    if (gate.current || !connected || loadError) return undefined;
    gate.current = true;
    setBusy(true);
    setError("");
    try {
      let response: T | undefined;
      if (method === "PUT") {
        response = await api<T>(path, { method, body: JSON.stringify(body) });
      } else if (path.endsWith("/reconcile")) {
        const job = await post<Job>(path, body);
        setReconciliation(job.reconcileReason ? { id: job.id, reason: job.reconcileReason } : null);
        response = job as unknown as T;
      } else {
        response = await post<T>(path, body);
      }
      requestKey.current = null;
      await load(true);
      setApprovalConfirm(null);
      setConfirm(null);
      await refresh();
      if (successToast) notify?.(successToast);
      return (response ?? (true as unknown as T));
    } catch (e) {
      setError((e as Error).message);
      // Reload authoritative state after an ambiguous HTTP response. Never auto-execute.
      try {
        await load(true);
      } catch {
        /* keep the original error visible */
      }
      return undefined;
    } finally {
      gate.current = false;
      setBusy(false);
    }
  }

  const openWordPressSettings = () => {
    try {
      sessionStorage.setItem("folio.wp.returnArticle", article.id);
    } catch {
      /* ignore storage errors */
    }
    onOpenSettings();
  };

  const disabled = busy || !connected || !!loadError || !submission;
  const reasonValid = reason.trim().length >= 5;
  const reject = () => {
    if (!submission) return;
    return mutate(
      `${base}/decide`,
      {
        revisionId: submission.revisionId,
        submissionId: submission.submissionId,
        decision: "reject",
        reason,
      },
      "POST",
      "Đã trả bài viết về để chỉnh sửa.",
    );
  };
  const approve = () => {
    if (!approvalConfirm) return;
    return mutate(
      `${base}/decide`,
      {
        revisionId: approvalConfirm.revisionId,
        submissionId: approvalConfirm.submissionId,
        decision: approvalConfirm.blockers.length ? "approve_internal" : "approve",
        reason: approvalConfirm.reason,
        ...(approvalConfirm.blockers.length
          ? { blockers: approvalConfirm.blockers }
          : approvalConfirm.site
            ? { draftSite: approvalConfirm.site }
            : {}),
      },
      "POST",
      approvalConfirm.blockers.length
        ? "Đã lưu quyết định duyệt nội bộ."
        : approvalConfirm.site
          ? "Đã duyệt nội dung. Xem trạng thái bản nháp bên dưới."
          : "Đã duyệt nội dung bài viết.",
    );
  };

  const draftJobs = jobs.filter((job) => job.payload.action === "draft").reverse();
  const currentSiteDrafts = draftJobs.filter(
    (job) => job.payload.site.id === config?.site?.id && job.payload.site.url === config?.site?.url,
  );
  const shownDraft = submission?.approvedDraftSite
    ? draftJobs.find((job) => job.payload.contentApprovalId === submission.approvalId)
    : currentSiteDrafts.find((job) => job.payload.revisionId === submission?.revisionId);
  const unresolvedDraft = currentSiteDrafts.some((job) =>
    ["running", "uncertain"].includes(job.state),
  );
  const currentSite = (job: Job) =>
    job.payload.site.id === config?.site?.id && job.payload.site.url === config?.site?.url;
  const activeJobs = [...jobs]
    .reverse()
    .filter((job) => ["awaiting_approval", "queued", "uncertain", "running"].includes(job.state));
  const latestResult = [...jobs]
    .reverse()
    .find((job) => currentSite(job) && job.state === "succeeded" && job.result);
  const savedId =
    latestResult?.result?.status === "trash" ? "" : (latestResult?.result?.remoteId ?? "");
  const updating = !!savedId && latestResult?.result?.status === "publish";
  const remoteId = remoteIdInput ?? savedId;

  const propose = async (
    operation: string,
    targetId = savedId,
    options?: { openConfirm?: boolean },
  ) => {
    if (!submission || !config?.site) return;
    const payload = {
      revisionId: submission.revisionId,
      site: config.site,
      action: operation,
      ...(targetId ? { remoteId: targetId } : {}),
      ...(operation === "slug" ? { slug } : {}),
      ...(selection && ["publish", "update"].includes(operation) ? {
        metadata: {
          imageId: selection.image?.id,
          categories: selection.categories?.map((item) => item.id),
          tags: selection.tags?.map((item) => item.id),
          linkIds: selection.links?.map((item) => item.id),
        },
      } : {}),
    };
    const fingerprint = JSON.stringify(payload);
    if (requestKey.current?.fingerprint !== fingerprint) {
      requestKey.current = { fingerprint, id: crypto.randomUUID() };
    }
    const created = await mutate<Job>(
      `${base}/publication`,
      { ...payload, requestId: requestKey.current.id },
      "POST",
      operation === "draft"
        ? "Đã tạo yêu cầu lưu bản nháp."
        : options?.openConfirm
          ? undefined
          : "Hãy kiểm tra website và xác nhận trước khi gửi.",
    );
    if (
      options?.openConfirm &&
      mayConfirm &&
      created &&
      typeof created === "object" &&
      created.state === "awaiting_approval"
    ) {
      setReason("");
      setConfirm({ job: created, action: "confirm" });
    }
  };

  const currentSchema = schema?.valid && schema.revisionId === submission?.revisionId;
  const contentIssues = (submission?.contentGateReasons ?? []).filter(Boolean);
  const draftSite =
    !contentIssues.length && submission?.canSendDraftOnApproval && config?.ready
      ? config.site
      : null;
  const mayApproveInternally = submission?.canApproveInternally && !submission.internalApprovalId;
  const internalConfirm = !!approvalConfirm?.blockers.length;
  const approvalChanged =
    !!approvalConfirm &&
    (approvalConfirm.revisionId !== submission?.revisionId ||
      approvalConfirm.submissionId !== submission?.submissionId ||
      JSON.stringify(approvalConfirm.blockers) !== JSON.stringify(contentIssues) ||
      (internalConfirm
        ? !mayApproveInternally
        : approvalConfirm.site?.id !== draftSite?.id ||
          approvalConfirm.site?.url !== draftSite?.url ||
          JSON.stringify(approvalConfirm.warnings) !==
            JSON.stringify(submission?.contentWarnings ?? [])));
  const missingSchemaProfile = !profile.author || !profile.publisher;
  const draftOutcome = !submission?.contentApproved
    ? null
    : shownDraft?.state === "uncertain"
      ? "Chưa rõ kết quả gửi bản nháp. Hãy đối soát trước khi thử lại."
      : shownDraft?.state === "running"
        ? "Đang gửi bản nháp WordPress…"
        : shownDraft?.state === "succeeded"
          ? "Đã gửi bản nháp WordPress."
          : submission.draftError
            ? missingSchemaProfile && submission.draftError.includes("JSON-LD")
              ? "Chưa gửi bản nháp WordPress vì tòa soạn chưa lưu tên tác giả và đơn vị xuất bản. Hãy mở mục Tác giả và đơn vị xuất bản bên trái để bổ sung."
              : `Chưa gửi bản nháp WordPress: ${submission.draftError}`
            : shownDraft?.state === "queued"
              ? "Bản nháp chưa gửi. Kiểm tra yêu cầu ở bước tiếp theo."
              : shownDraft?.state === "cancelled"
                ? "Bản nháp cũ đã hủy. Bạn có thể gửi lại ở bước 3."
                : submission.approvedDraftSite
                  ? "Bản nháp chưa được xác nhận. Kiểm tra lịch sử trước khi gửi."
                  : null;
  const otherIssues = (submission?.gateReasons ?? []).filter(
    (issue) => issue && !contentIssues.includes(issue) && !issue.startsWith("Thiếu JSON-LD"),
  );
  const needsRemoteId = ["update", "delete", "slug"].includes(action);
  const mayRequest =
    mayConfirm &&
    config?.ready &&
    !unresolvedDraft &&
    currentSchema &&
    !submission?.gateReasons.length &&
    submission?.contentApproved;
  const destination = config?.ready
    ? config.site?.url
    : connection?.site?.url || connection?.publishSiteUrl;
  const destinationName = connection?.connected ? connection.site?.name : undefined;
  const destinationStatus =
    config?.ready && !loadError
      ? "Đã kết nối"
      : loadError
        ? "Chưa rõ"
        : !connection
          ? "Đang kiểm tra…"
          : connection.connected
            ? "Chưa thể xuất bản"
            : connection.allowAnySite
              ? "Chưa kết nối"
              : connection.configured
                ? "Chưa cấp quyền"
                : "Chưa cấu hình";
  const destinationHint =
    !config?.ready &&
    connection &&
    (connection.connected
      ? "Kiểm tra lại website trong cài đặt tòa soạn."
      : connection.allowAnySite
        ? canConfigureSite
          ? "Kết nối blog WordPress.com hoặc website WordPress riêng của bạn để bắt đầu đăng bài."
          : "Chủ tòa soạn cần kết nối website WordPress trong cài đặt tòa soạn."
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

  const contentDone = !!submission?.contentApproved;
  const submitted = !!submission?.submissionId || contentDone;
  const published =
    latestResult?.result?.status === "publish" &&
    latestResult.payload.revisionId === submission?.revisionId;
  const draftSaved =
    latestResult?.result?.status === "draft" &&
    latestResult.payload.revisionId === submission?.revisionId;
  const nextStep = !submitted ? 1 : !contentDone || !currentSchema ? 2 : 3;
  const showProfile = () => {
    setActivePreviewDrawer("profile");
    requestAnimationFrame(() => {
      profilePanelRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      profilePanelRef.current?.querySelector("input")?.focus({ preventScroll: true });
    });
  };
  const contentProblems = !!contentIssues.length && (
    <>
      <details className="publication-issue-details">
        <summary>{contentIssues.length} mục cần xử lý trước khi duyệt</summary>
        <ul className="publication-issue-list" role="list">
          {contentIssues.map((issue) => (
            <li key={issue}>{issue}</li>
          ))}
        </ul>
      </details>
      <button type="button" className="text-link publication-link" onClick={onOpenReview}>
        Mở kiểm tra bài <ArrowRight size={14} aria-hidden="true" />
      </button>
    </>
  );
  const schemaButton = (
    <>
      {mayPrepare && (
        <button
          className={`button ${submission?.contentApproved && !currentSchema && !missingSchemaProfile ? "button-primary" : "button-secondary"}`}
          disabled={disabled || !submission?.contentApproved || missingSchemaProfile}
          onClick={() =>
            void mutate(
              `${base}/schema`,
              {
                revisionId: submission?.revisionId,
                mode: "deterministic",
              },
              "POST",
              "Đã kiểm tra thông tin bài viết.",
            )
          }
        >
          {currentSchema ? "Kiểm tra lại JSON-LD" : "Kiểm tra thông tin bài viết"}
        </button>
      )}
    </>
  );
  const profileHint = submission && missingSchemaProfile && !currentSchema && (
    <div className="publication-tip">
      {canConfigureSite ? (
        <>
          <p>
            Tòa soạn chưa lưu tên tác giả và đơn vị xuất bản nên chưa thể tạo dữ liệu đăng bài.
            Mở mục Tác giả và đơn vị xuất bản ở góc dưới khung xem trước bên trái để bổ sung (chỉ
            cần làm một lần).
          </p>
          <button className="text-link publication-link" onClick={showProfile}>
            Mở mục Tác giả và đơn vị xuất bản <ArrowRight size={14} />
          </button>
        </>
      ) : (
        <p>Nhờ chủ tòa soạn lưu thông tin tác giả và đơn vị xuất bản ở góc dưới khung xem trước bên trái trước khi đăng.</p>
      )}
    </div>
  );

  function jobControls(job: Job) {
    const outdated = !currentSite(job) || job.payload.revisionId !== submission?.revisionId;
    const staleEmbedPolicy =
      job.state === "uncertain" &&
      job.payload.action !== "delete" &&
      config?.embedJsonld != null &&
      (job.payload.jsonldEmbedded ?? true) !== config.embedJsonld;

    return (
      <div key={job.id} className="publication-pending">
        <div className="publication-section-heading">
          <strong>{actionLabel(job.payload.action)}</strong>
          <PublicationStatus tone={jobTone(job.state)}>
            {states[job.state] || job.state}
          </PublicationStatus>
        </div>
        <p>{job.payload.targetUrl}</p>
        {outdated && job.state !== "uncertain" && job.state !== "running" && (
          <p role="alert">
            Website hoặc phiên bản đã thay đổi. Hãy hủy yêu cầu này để tạo yêu cầu mới.
          </p>
        )}
        {job.error && <p role="alert">{job.error}</p>}
        {job.state === "uncertain" && reconciliation?.id === job.id && (
          <p role="status">{reconciliation.reason}</p>
        )}
        {job.state === "awaiting_approval" && !mayConfirm && (
          <p>Đang chờ người có quyền đăng bài xác nhận.</p>
        )}
        {job.state === "queued" && !mayExecute && (
          <p>Người có quyền đăng bài sẽ gửi yêu cầu này.</p>
        )}
        {job.state === "uncertain" && (
          <p>
            {staleEmbedPolicy
              ? "Cấu hình nhúng JSON-LD đã thay đổi nên yêu cầu cũ này không thể đối soát khớp. Hãy hủy yêu cầu cũ (và xóa nháp lỗi trên WordPress nếu có) rồi tạo yêu cầu mới."
              : "Hãy kiểm tra trạng thái trên WordPress trước khi gửi lại để tránh trùng bài."}
          </p>
        )}
        <div className="publication-actions">
          {mayConfirm && !outdated && job.state === "awaiting_approval" && (
            <button
              className="button button-primary"
              disabled={disabled}
              onClick={() => {
                setReason("");
                setConfirm({ job, action: "confirm" });
              }}
            >
              Xem và xác nhận đích
            </button>
          )}
          {mayConfirm &&
            (["awaiting_approval", "queued"].includes(job.state) || staleEmbedPolicy) && (
              <button
                className="button button-secondary"
                disabled={disabled}
                onClick={() => {
                  setReason(staleEmbedPolicy ? "Hủy yêu cầu lỗi nhúng JSON-LD cũ để gửi lại." : "");
                  setConfirm({ job, action: "cancel" });
                }}
              >
                Hủy yêu cầu
              </button>
            )}
          {mayExecute && !outdated && job.state === "queued" && (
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
                void mutate(
                  `/publication-jobs/${job.id}/reconcile`,
                  {},
                  "POST",
                  "Đã kiểm tra lại trạng thái trên WordPress.",
                )
              }
            >
              Đối soát kết quả (chỉ đọc)
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <section id="article-decision" className="publication-panel" aria-label="Duyệt và xuất bản">
      {loadError && (
        <div className="publication-alert" role="alert">
          <CircleAlert size={16} aria-hidden="true" />
          <span>Không tải được trạng thái: {loadError}</span>
          <button
            type="button"
            className="text-link"
            onClick={() => void load(true).catch((e) => setLoadError((e as Error).message))}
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

      <div className="publication-columns">
        <PublicationPreview
          article={article}
          previewHtml={preview?.key === previewKey ? preview.html : undefined}
          extra={selection?.image && <MetadataPreview metadata={{ image: selection.image }} />}
          afterStory={selection && <MetadataPreview metadata={{ ...selection, image: undefined }} />}
          author={profile.author?.name || article.author}
          onBackToArticle={onBackToArticle}
        >
          <div
            className={`publication-drawer${activePreviewDrawer === "profile" ? " is-open" : ""}`}
            ref={profilePanelRef}
          >
            <button
              type="button"
              className="publication-drawer-trigger"
              aria-expanded={activePreviewDrawer === "profile"}
              aria-controls="publication-profile-panel"
              onClick={() =>
                setActivePreviewDrawer((prev) => (prev === "profile" ? null : "profile"))
              }
            >
              <UserRound size={15} aria-hidden="true" />
              <span>Tác giả và đơn vị xuất bản</span>
              <ChevronDown
                size={15}
                className="publication-drawer-chevron"
                aria-hidden="true"
              />
            </button>
            <div
              id="publication-profile-panel"
              className="publication-drawer-collapse"
              aria-hidden={activePreviewDrawer !== "profile"}
            >
              <div className="publication-drawer-clip">
                <div className="publication-drawer-scroll">
                  {canConfigureSite ? (
                    <form
                      className="publication-drawer-form"
                      onSubmit={(e) => {
                        e.preventDefault();
                        void mutate(
                          "/brand/schema-profile",
                          {
                            author: { "@type": "Person", ...profile.author, name: author.trim() },
                            publisher: {
                              "@type": "Organization",
                              ...profile.publisher,
                              name: publisher.trim(),
                            },
                          },
                          "PUT",
                          "Đã lưu thông tin tác giả và đơn vị xuất bản.",
                        ).then((saved) => {
                          if (saved) setActivePreviewDrawer(null);
                        });
                      }}
                    >
                      <label>
                        Tác giả
                        <input
                          value={author}
                          placeholder={
                            profile.author?.name ||
                            (brandName ? `Ban biên tập ${brandName}` : "Tên tác giả")
                          }
                          onChange={(e) => setAuthor(e.target.value)}
                          required
                        />
                      </label>
                      <label>
                        Đơn vị xuất bản (đúng tên thương hiệu)
                        <input
                          value={publisher}
                          placeholder={profile.publisher?.name || brandName || "Tên thương hiệu"}
                          onChange={(e) => setPublisher(e.target.value)}
                          required
                        />
                      </label>
                      <p className="publication-note">
                        Thông tin dùng chung cho cả tòa soạn. Lưu thay đổi sẽ yêu cầu duyệt lại các
                        bài liên quan.
                      </p>
                      <button
                        className="button button-secondary"
                        disabled={
                          disabled ||
                          !author.trim() ||
                          !publisher.trim() ||
                          (author.trim() === profile.author?.name &&
                            publisher.trim() === profile.publisher?.name)
                        }
                      >
                        Lưu tác giả và đơn vị xuất bản
                      </button>
                    </form>
                  ) : (
                    <p className="publication-note">
                      {profile.author?.name || "Chưa có tác giả"},{" "}
                      {profile.publisher?.name || brandName}
                    </p>
                  )}
                </div>
              </div>
            </div>
          </div>
          <PublicationTechnical
            article={article}
            schema={schema}
            revisionId={submission?.revisionId}
            approvalId={submission?.approvalId}
            submissionId={submission?.submissionId}
            embed={config?.embedJsonld}
            siteId={config?.site?.id}
            open={activePreviewDrawer === "technical"}
            onToggle={() =>
              setActivePreviewDrawer((prev) => (prev === "technical" ? null : "technical"))
            }
          >
            {currentSchema && schemaButton}
          </PublicationTechnical>
        </PublicationPreview>
        <div className="publication-side">
          <section className="publication-flow" aria-label="Điều kiện xuất bản">
            <section className="publication-destination" aria-label="Website đích">
              <span className="publication-site-icon">
                <Globe2 size={17} aria-hidden="true" />
              </span>
              <div className="publication-site-copy">
                <div className="publication-section-heading">
                  <h2>{destinationName || "WordPress"}</h2>
                  <PublicationStatus
                    tone={
                      loadError || !connection ? "neutral" : config?.ready ? "ready" : "waiting"
                    }
                  >
                    {destinationStatus}
                  </PublicationStatus>
                </div>
                {destination && (
                  <a
                    className="publication-link"
                    href={destination}
                    aria-label={destination}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {destination.replace(/^https?:\/\//, "")}{" "}
                    <ExternalLink size={12} aria-hidden="true" />
                  </a>
                )}
                {destinationHint && <p>{destinationHint}</p>}
                {!config?.ready && canConfigureSite && submission && (
                  <button
                    type="button"
                    className="button button-secondary"
                    onClick={openWordPressSettings}
                  >
                    <Link2 size={14} aria-hidden="true" /> Kết nối WordPress
                  </button>
                )}
              </div>
              <button
                type="button"
                className="publication-settings"
                aria-label="Cài đặt tòa soạn"
                title="Cài đặt tòa soạn"
                onClick={openWordPressSettings}
              >
                <Settings2 size={16} />
              </button>
            </section>
            <div className="publication-steps">
          <div className="publication-step" aria-current={nextStep === 1 ? "step" : undefined}>
            <StepBadge step={1} done={submitted} />
            <div className="publication-stack">
              <div className="publication-section-heading">
                <h3>{submitted ? "Đã gửi duyệt" : "Kiểm tra bài viết"}</h3>
                {!submitted && !!contentIssues.length && (
                  <PublicationStatus tone="waiting">Cần xử lý</PublicationStatus>
                )}
              </div>
              {!submission && !loadError && <p role="status">Đang tải thông tin bài viết…</p>}
              {!submitted && submission && (
                <p>
                  {role === "owner" || role === "writer"
                    ? "Đọc lại bài và kiểm tra tên tác giả. Gửi duyệt chưa đưa bài lên WordPress."
                    : "Chờ tác giả gửi bài để duyệt."}
                </p>
              )}
              {!submitted && profileHint}
              {!submitted && contentProblems}
              {(role === "writer" || role === "owner") && (
                <div className="publication-actions">
                  {!submitted && (
                    <button
                      className="button button-primary"
                      disabled={disabled}
                      onClick={() =>
                        void mutate(
                          `${base}/submit`,
                          { revisionId: submission?.revisionId },
                          "POST",
                          "Đã gửi bài sang bước duyệt nội dung.",
                        )
                      }
                    >
                      Gửi duyệt nội dung <ArrowRight size={16} aria-hidden="true" />
                    </button>
                  )}
                  {submission?.submissionId && !contentDone && (
                    <button
                      className="button button-secondary"
                      disabled={disabled}
                      onClick={() =>
                        void mutate(
                          `${base}/withdraw`,
                          {
                            revisionId: submission.revisionId,
                            submissionId: submission.submissionId,
                          },
                          "POST",
                          "Đã rút bản gửi duyệt.",
                        )
                      }
                    >
                      Rút bản gửi duyệt
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
          <div className="publication-step" aria-current={nextStep === 2 ? "step" : undefined}>
            <StepBadge step={2} done={contentDone && !!currentSchema} />
            <div className="publication-stack">
              <div className="publication-section-heading">
                <h3 ref={approvalHeading} tabIndex={-1}>
                  Duyệt nội dung
                </h3>
                {submitted && (
                  <PublicationStatus tone={contentDone ? "ready" : "waiting"}>
                    {contentStatus}
                  </PublicationStatus>
                )}
              </div>
              {submitted && !contentDone && (
                <p>
                  {submission?.internalApprovalId
                    ? "Hãy xử lý các mục còn thiếu rồi duyệt lại trước khi gửi lên WordPress."
                    : submission?.approvalId
                      ? "Hãy rút bản đã gửi để chỉnh sửa và gửi duyệt lại."
                      : role === "owner" || role === "reviewer"
                        ? "Chọn nhận xét có sẵn hoặc nhập ý kiến của bạn."
                        : "Bản hiện tại đã gửi người duyệt."}
                </p>
              )}
              {submitted && profileHint}
              {submitted && contentProblems}
              {contentDone && (
                <div className="publication-stack">
                  <p>Nội dung đã được duyệt trong Folia. Đăng WordPress là bước riêng, cần xác nhận xuất bản.</p>
                  {onStartRefresh && (
                    <button type="button" className="button button-secondary" disabled={disabled} onClick={onStartRefresh}>
                      Làm mới bài (UC08)
                    </button>
                  )}
                </div>
              )}
              {(role === "reviewer" || role === "owner") &&
                submission?.submissionId &&
                !submission.approvalId &&
                !submission.contentApproved && (
                  <>
                    <div
                      className="publication-quick-chips"
                      role="group"
                      aria-label="Gợi ý nhận xét nhanh"
                    >
                      {QUICK_APPROVE_REASONS.map((preset) => (
                        <button
                          key={preset}
                          type="button"
                          className="publication-chip"
                          onClick={() => setReason(preset)}
                        >
                          {preset}
                        </button>
                      ))}
                    </div>
                    <label>
                      Nhận xét quyết định
                      <textarea
                        value={reason}
                        maxLength={1000}
                        placeholder="Nhập ngắn gọn lý do duyệt hoặc góp ý cần sửa (tối thiểu 5 ký tự)…"
                        onChange={(e) => setReason(e.target.value)}
                      />
                    </label>
                    <div className="publication-actions">
                      <button
                        ref={approveButton}
                        className="button button-primary"
                        disabled={
                          disabled ||
                          !reasonValid ||
                          (!!contentIssues.length && !mayApproveInternally)
                        }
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

              {contentDone && <p>Nội dung đã được duyệt cho bản hiện tại.</p>}
              {contentDone &&
                submission?.submissionId &&
                !activeJobs.length &&
                (role === "writer" || role === "owner") && (
                  <div className="publication-actions">
                    <button
                      type="button"
                      className="button button-secondary"
                      disabled={disabled}
                      onClick={() =>
                        void mutate(
                          `${base}/withdraw`,
                          {
                            revisionId: submission.revisionId,
                            submissionId: submission.submissionId,
                          },
                          "POST",
                          "Đã hủy duyệt. Bạn có thể kiểm tra và gửi duyệt lại từ bước 1.",
                        )
                      }
                    >
                      Hủy duyệt để làm lại
                    </button>
                  </div>
                )}
              {contentDone && !currentSchema && !missingSchemaProfile && (
                <>
                  <p>
                    {mayPrepare
                      ? "Kiểm tra thông tin bài viết để tiếp tục đăng. Xem kết quả trong Thông tin kỹ thuật."
                      : "Chờ người chuẩn bị bài kiểm tra thông tin xuất bản."}
                  </p>
                  {schemaButton}
                </>
              )}
              {draftOutcome && !published && <p role="status">{draftOutcome}</p>}
              {!!otherIssues.length && contentDone && (
                <ul className="publication-issue-list">
                  {otherIssues.map((issue) => (
                    <li key={issue}>{issue}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
          <section
            className="publication-step"
            aria-label="Yêu cầu WordPress"
            aria-current={nextStep === 3 && !published ? "step" : undefined}
          >
            <StepBadge step={3} done={published} />
            <div className="publication-stack">
              <h3>{published ? "Đã đăng công khai" : "Đăng lên WordPress"}</h3>
              {!mayConfirm && <p>Chỉ reviewer hoặc chủ tòa soạn có quyền xuất bản mới được gửi bài lên WordPress.</p>}
              {activeJobs.map(jobControls)}
              {!activeJobs.length && (
                <>
                  {contentDone && !config?.ready && (
                    <p>Kết nối website để gửi bài lên WordPress.</p>
                  )}
                  {mayRequest && config?.site && submission && (
                    <PublicationMetadata
                      key={metadataKey}
                      base={base}
                      site={config.site}
                      revisionId={submission.revisionId}
                      value={selection ?? {}}
                      onChange={(value) => setMetadataChoice({ key: metadataKey, value })}
                      disabled={disabled}
                    />
                  )}
                  {latestResult?.result?.url && (published || draftSaved) && (
                    <a
                      className="publication-link"
                      target="_blank"
                      rel="noreferrer"
                      href={latestResult.result.url}
                    >
                      {published ? "Xem bài đã đăng" : "Xem bản nháp trên WordPress"}{" "}
                      <ExternalLink size={14} />
                    </a>
                  )}
                  {mayRequest ? (
                    <>
                      {!published && (
                        <>
                          <p>
                            {draftSaved
                              ? "Bài vẫn là bản nháp. Bạn có thể giữ nguyên hoặc xem lại để đăng công khai."
                              : "Bạn sẽ được xem lại website và nội dung trước khi đăng công khai."}
                          </p>
                          <button
                            className="button button-primary"
                            disabled={disabled}
                            onClick={() =>
                              void propose(updating ? "update" : "publish", savedId, {
                                openConfirm: mayConfirm,
                              })
                            }
                          >
                            <Send size={16} aria-hidden="true" />{" "}
                            {updating ? "Xem lại trước khi cập nhật" : "Xem lại trước khi đăng"}
                          </button>
                          {!draftSaved && !savedId && (
                            <button
                              className="button button-secondary"
                              disabled={disabled}
                              onClick={() => void propose("draft")}
                            >
                              Lưu bản nháp trên WordPress
                            </button>
                          )}
                        </>
                      )}
                      <details className="publication-advanced">
                        <summary>Tùy chọn nâng cao</summary>
                        <div className="publication-stack">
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
                          {needsRemoteId ? (
                            <>
                              <label>
                                ID bài WordPress (bắt buộc)
                                <input
                                  value={remoteId}
                                  inputMode="numeric"
                                  placeholder="Ví dụ: 142"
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
                                    placeholder="vi-du-duong-dan-bai-viet"
                                    onChange={(e) => {
                                      setSlug(e.target.value);
                                      requestKey.current = null;
                                    }}
                                  />
                                </label>
                              )}
                            </>
                          ) : (
                            <div>
                              <label>
                                ID bài WordPress (nếu dùng lại bài đã có)
                                <input
                                  value={remoteId}
                                  inputMode="numeric"
                                  placeholder="Để trống để tạo bài mới trên WordPress"
                                  onChange={(e) => {
                                    setRemoteId(e.target.value);
                                    requestKey.current = null;
                                  }}
                                />
                              </label>
                            </div>
                          )}

                          <button
                            className="button button-secondary"
                            disabled={
                              disabled ||
                              (needsRemoteId && !remoteId.trim()) ||
                              (action === "slug" && !slug.trim())
                            }
                            onClick={() => void propose(action, remoteId.trim())}
                          >
                            Lập yêu cầu WordPress
                          </button>
                        </div>
                      </details>
                    </>
                  ) : (
                    contentDone &&
                    currentSchema &&
                    !mayPrepare && <p>Người có quyền đăng bài sẽ chuẩn bị bước tiếp theo.</p>
                  )}
                </>
              )}
            </div>
          </section>
            </div>
          </section>
          <section className="publication-records" aria-label="Lịch sử yêu cầu">
            {submission?.decisions.length ? (
              <div
                className={`publication-drawer${activeRecordDrawer === "decisions" ? " is-open" : ""}`}
              >
                <button
                  type="button"
                  className="publication-drawer-trigger"
                  aria-expanded={activeRecordDrawer === "decisions"}
                  aria-controls="publication-decisions-panel"
                  onClick={() =>
                    setActiveRecordDrawer((prev) => (prev === "decisions" ? null : "decisions"))
                  }
                >
                  <ClipboardList size={15} aria-hidden="true" />
                  <span>Lịch sử quyết định</span>
                  <ChevronDown
                    size={15}
                    className="publication-drawer-chevron"
                    aria-hidden="true"
                  />
                </button>
                <div
                  id="publication-decisions-panel"
                  className="publication-drawer-collapse"
                  aria-hidden={activeRecordDrawer !== "decisions"}
                >
                  <div className="publication-drawer-clip">
                    <div className="publication-drawer-scroll publication-record-scroll">
                      <ul className="publication-decision-list">
                        {submission.decisions.map((d) => (
                          <li key={d.id}>
                            <strong>{d.actor}</strong> (
                            {d.decision === "approve_internal"
                              ? "Duyệt nội bộ"
                              : d.decision === "reject"
                                ? "Trả về sửa"
                                : "Đã duyệt"}
                            ): {d.reason}
                            {!!d.blockers?.length && (
                              <ul className="publication-issue-list" role="list">
                                {d.blockers.map((blocker) => (
                                  <li key={blocker}>{blocker}</li>
                                ))}
                              </ul>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              </div>
            ) : null}

            <div
              className={`publication-drawer${activeRecordDrawer === "jobs" ? " is-open" : ""}`}
            >
              <button
                type="button"
                className="publication-drawer-trigger"
                aria-expanded={activeRecordDrawer === "jobs"}
                aria-controls="publication-jobs-panel"
                onClick={() =>
                  setActiveRecordDrawer((prev) => (prev === "jobs" ? null : "jobs"))
                }
              >
                <History size={15} aria-hidden="true" />
                <span>Lịch sử yêu cầu WordPress ({jobs.length})</span>
                <ChevronDown
                  size={15}
                  className="publication-drawer-chevron"
                  aria-hidden="true"
                />
              </button>
              <div
                id="publication-jobs-panel"
                className="publication-drawer-collapse"
                aria-hidden={activeRecordDrawer !== "jobs"}
              >
                <div className="publication-drawer-clip">
                  <div className="publication-drawer-scroll publication-record-scroll">
                    {!jobs.length && (
                      <p className="publication-note">Chưa có yêu cầu WordPress cho bài này.</p>
                    )}
                    {[...jobs].reverse().map((job) => (
                      <div className="publication-job publication-stack" key={job.id}>
                        <div className="publication-section-heading">
                          <h3>{actionLabel(job.payload.action)}</h3>
                          <PublicationStatus tone={jobTone(job.state)}>
                            {states[job.state] || job.state}
                          </PublicationStatus>
                        </div>
                        <p>Đích: {job.payload.targetUrl}</p>
                        {job.error && <p>{job.error}</p>}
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
                            Xem kết quả WordPress <ExternalLink size={12} aria-hidden="true" />
                          </a>
                        )}
                        <details>
                          <summary>Chi tiết yêu cầu</summary>
                          <dl className="publication-data">
                            <div>
                              <dt>Mã yêu cầu</dt>
                              <dd>{job.id}</dd>
                            </div>
                            <div>
                              <dt>Phiên bản</dt>
                              <dd>{job.payload.revisionId}</dd>
                            </div>
                            <div>
                              <dt>Mã đối chiếu nội dung gửi</dt>
                              <dd>{job.payloadHash}</dd>
                            </div>
                            {job.payload.jsonldEmbedded != null && (
                              <div>
                                <dt>Đính kèm JSON-LD</dt>
                                <dd>{job.payload.jsonldEmbedded ? "Có" : "Không"}</dd>
                              </div>
                            )}
                          </dl>
                        </details>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>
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
        description={
          internalConfirm
            ? "Chỉ lưu quyết định nội bộ. Không gửi WordPress. Cần xử lý các mục chặn và duyệt lại trước khi gửi nháp hoặc đăng."
            : approvalConfirm?.site
              ? "Folia sẽ kiểm tra JSON-LD và gửi bản nháp nếu hợp lệ. Bài không được đăng công khai."
              : submission?.canSendDraftOnApproval
                ? "Website đích chưa sẵn sàng. Chỉ lưu quyết định duyệt."
                : "Tài khoản này không có quyền gửi bản nháp WordPress ở đây. Chỉ lưu quyết định duyệt."
        }
      >
        {approvalConfirm && (
          <div className="form-stack publication-approval-confirm">
            <p>
              <strong>{article.title}</strong>
            </p>
            {approvalConfirm.site && <p>Website đích: {approvalConfirm.site.url}</p>}
            {approvalConfirm.site && config?.embedJsonld === false && <p>{jsonldOmitted}</p>}
            <p>Nhận xét: {approvalConfirm.reason}</p>
            {!!approvalConfirm.warnings.length && (
              <div>
                <p>
                  <strong>Góp ý không chặn duyệt</strong>
                </p>
                <ul className="publication-issue-list" role="list">
                  {approvalConfirm.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              </div>
            )}
            {internalConfirm && (
              <div>
                <p>
                  <strong>Mục chặn còn lại</strong>
                </p>
                <ul className="publication-issue-list" role="list">
                  {approvalConfirm.blockers.map((blocker) => (
                    <li key={blocker}>{blocker}</li>
                  ))}
                </ul>
              </div>
            )}
            {error && <p role="alert">{error}</p>}
            {!busy && !error && approvalChanged && (
              <p role="alert">Điều kiện duyệt đã đổi. Đóng hộp thoại và kiểm tra lại.</p>
            )}
            <div className="publication-actions">
              <button
                type="button"
                className="button button-secondary"
                disabled={busy}
                onClick={() => setApprovalConfirm(null)}
              >
                Quay lại
              </button>
              <button
                type="button"
                className="button button-primary"
                disabled={disabled || approvalChanged || !!submission?.approvalId}
                onClick={() => void approve()}
              >
                {busy
                  ? "Đang xử lý…"
                  : internalConfirm
                    ? "Vẫn duyệt nội bộ"
                    : approvalConfirm.site
                      ? "Xác nhận duyệt và gửi nháp"
                      : "Xác nhận duyệt"}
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
            ? confirm.job.payload.action === "publish"
              ? "Đăng công khai lên WordPress?"
              : "Gửi thao tác tới WordPress"
            : "Xác nhận yêu cầu WordPress"
        }
      >
        {confirm && (
          <div className="form-stack">
            <p>
              <strong>{confirm.job.payload.body.title ?? article.title}</strong>
            </p>
            {confirm.action === "execute" && confirm.job.payload.action === "publish" && (
              <p>Mọi người có thể đọc bài này ngay sau khi đăng.</p>
            )}
            <p>
              Thao tác: <strong>{actionLabel(confirm.job.payload.action)}</strong>, trạng thái đích:{" "}
              {confirm.job.payload.body.status || "trash"}
            </p>
            <p>Website: {confirm.job.payload.site.url}</p>
            <p>URL bài: {confirm.job.payload.targetUrl}</p>
            {confirm.action !== "cancel" && <MetadataPreview metadata={confirm.job.payload.metadata} />}
            {confirm.action !== "cancel" &&
              confirm.job.payload.action !== "delete" &&
              confirm.job.payload.jsonldEmbedded === false && <p>{jsonldOmitted}</p>}
            {confirm.action !== "execute" && (
              <>
                {confirm.action === "confirm" && (
                  <div
                    className="publication-quick-chips"
                    role="group"
                    aria-label="Gợi ý lý do xác nhận"
                  >
                    {QUICK_CONFIRM_REASONS.map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        className="publication-chip"
                        onClick={() => setReason(preset)}
                      >
                        {preset}
                      </button>
                    ))}
                  </div>
                )}
                <label>
                  Lý do xác nhận
                  <textarea
                    value={reason}
                    maxLength={1000}
                    placeholder="Nhập ngắn gọn lý do xác nhận (tối thiểu 5 ký tự)…"
                    onChange={(e) => setReason(e.target.value)}
                  />
                </label>
              </>
            )}
            {error && <p role="alert">{error}</p>}
            <button
              className="button button-primary"
              disabled={disabled || (confirm.action !== "execute" && !reasonValid)}
              onClick={() =>
                void mutate(
                  `/publication-jobs/${confirm.job.id}/${confirm.action}`,
                  { payloadHash: confirm.job.payloadHash, reason },
                  "POST",
                  confirm.action === "cancel"
                    ? "Đã hủy yêu cầu WordPress."
                    : confirm.action === "execute"
                      ? "Đã xử lý yêu cầu. Xem kết quả từ WordPress."
                      : "Đã xác nhận đích đến, sẵn sàng gửi lên WordPress.",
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
