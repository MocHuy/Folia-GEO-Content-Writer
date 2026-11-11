import { useCallback, useEffect, useRef, useState } from "react";
import { api, post } from "../../api";
import type { Article } from "../../types";
import type { Role } from "../../auth";
import { Modal } from "../../components";
import "./publication.css";

type Submission = {
  revisionId: string;
  submissionId?: string;
  contentApproved: boolean;
  contentGateReasons: string[];
  gateReasons: string[];
  decisions: { id: string; decision: string; reason: string; actor: string }[];
};
type Config = {
  site: { id: string; url: string } | null;
  ready: boolean;
  error?: string;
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
const states: Record<string, string> = {
  awaiting_approval: "Chờ xác nhận đích",
  queued: "Đã xác nhận, chờ gửi",
  running: "Đang gửi",
  succeeded: "Hoàn tất",
  uncertain: "Chưa rõ kết quả — cần đối soát",
  failed: "Thất bại",
  cancelled: "Đã hủy",
};

export default function PublicationPanel({
  article,
  role,
  connected,
  refresh,
}: {
  article: Article;
  role: Role;
  connected: boolean;
  refresh: () => Promise<void>;
}) {
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [config, setConfig] = useState<Config | null>(null);
  const [schema, setSchema] = useState<SchemaResult | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [profile, setProfile] = useState<Profile>({});
  const [author, setAuthor] = useState("");
  const [publisher, setPublisher] = useState("");
  const [reason, setReason] = useState("");
  const [action, setAction] = useState("draft");
  const [remoteId, setRemoteId] = useState("");
  const [slug, setSlug] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [confirm, setConfirm] = useState<{ job: Job; action: string } | null>(
    null,
  );
  const gate = useRef(false);
  const requestKey = useRef<string | null>(null);
  const generation = useRef(0);
  const base = `/articles/${encodeURIComponent(article.id)}`;
  const load = useCallback(async () => {
    const ticket = ++generation.current;
    const [s, c, m, j, p] = await Promise.all([
      api<Submission>(`${base}/submission`),
      api<Config>("/wordpress/publication-config"),
      api<SchemaResult>(`${base}/schema`),
      api<{ items: Job[] }>(`${base}/publication`),
      api<Profile>("/brand/schema-profile"),
    ]);
    if (ticket !== generation.current) return;
    if (!Array.isArray(s.contentGateReasons))
      throw new Error(
        "Backend đang dùng phiên bản cũ. Khởi động lại backend để nạp luồng duyệt mới.",
      );
    setSubmission(s);
    setConfig(c);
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
      else await post(path, body);
      setConfirm(null);
      requestKey.current = null;
      await load();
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
  const decision = async (value: string) => {
    if (!submission) return;
    await mutate(`${base}/decide`, {
      revisionId: submission.revisionId,
      submissionId: submission.submissionId,
      decision: value,
      reason,
    });
  };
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
  return (
    <section
      id="article-decision"
      className="publication-panel"
      aria-label="Duyệt và xuất bản"
    >
      <h2>Duyệt và xuất bản</h2>
      <p className="text-muted">
        Duyệt nội dung → kiểm tra JSON-LD → xác nhận đích WordPress.
      </p>
      {loadError && (
        <p role="alert">
          Không tải được trạng thái: {loadError}{" "}
          <button
            onClick={() => void load().catch((e) => setLoadError(e.message))}
          >
            Tải lại
          </button>
        </p>
      )}
      {error && (
        <p className="error-inline" role="alert">
          {error}
        </p>
      )}
      <div className="publication-step">
        <h3>1. Duyệt nội dung</h3>
        <p>
          {submission?.contentApproved
            ? "Nội dung đã được duyệt cho bản hiện tại."
            : submission?.submissionId
              ? "Bản hiện tại đã gửi người duyệt."
              : "Chưa gửi duyệt bản hiện tại."}
        </p>
        <details>
          <summary>Báo cáo và điều kiện duyệt</summary>
          <p>
            Fact-check:{" "}
            {article.verification?.complete ? "Đã hoàn tất" : "Chưa hoàn tất"}.
            Editor:{" "}
            {article.editorReview
              ? `${article.editorReview.score}/100 · ${article.editorReview.verdict}`
              : "Chưa có báo cáo"}
            .
          </p>
          <ul>
            {submission?.contentGateReasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
          <p>
            Đọc bản xem trước, tab Kiểm tra, Biên tập và Nguồn đã dùng phía trên
            trước khi quyết định.
          </p>
        </details>
        {submission?.decisions.length ? (
          <details>
            <summary>Lịch sử quyết định</summary>
            <ul>
              {submission.decisions.map((d) => (
                <li key={d.id}>
                  {d.actor} · {d.decision}: {d.reason}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
        <div className="publication-actions">
          {role === "writer" && (
            <>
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
            </>
          )}
        </div>
        {role === "reviewer" &&
          submission?.submissionId &&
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
                  className="button button-primary"
                  disabled={
                    disabled ||
                    !reasonValid ||
                    !!submission.contentGateReasons.length
                  }
                  onClick={() => void decision("approve")}
                >
                  Duyệt nội dung
                </button>
                <button
                  className="button button-secondary"
                  disabled={disabled || !reasonValid}
                  onClick={() => void decision("reject")}
                >
                  Trả về sửa
                </button>
              </div>
            </>
          )}
      </div>
      <div className="publication-step">
        <h3>2. JSON-LD</h3>
        <p>
          {currentSchema
            ? "JSON-LD hợp lệ cho bản hiện tại."
            : "Chưa có JSON-LD hợp lệ cho bản hiện tại."}
        </p>
        {schema?.errors?.length ? (
          <ul>
            {schema.errors.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        ) : null}
        {!profile.author && (
          <p>Cần admin cấu hình tác giả và đơn vị xuất bản trong brand kit.</p>
        )}
        {role === "admin" && (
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
              Thay cấu hình sẽ yêu cầu kiểm tra và duyệt lại các bài liên quan.
            </p>
            <button className="button button-secondary" disabled={disabled}>
              Lưu tác giả và đơn vị xuất bản
            </button>
          </form>
        )}
        {role === "writer" && (
          <button
            className="button button-secondary"
            disabled={disabled || !submission?.contentApproved}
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
      <div className="publication-step">
        <h3>3. WordPress</h3>
        <p>
          {config?.site ? (
            <>
              Site được phép:{" "}
              <a href={config.site.url} target="_blank" rel="noreferrer">
                {config.site.url}
              </a>
            </>
          ) : (
            config?.error || "Chưa có site WordPress sẵn sàng."
          )}
        </p>
        <details>
          <summary>Điều kiện xuất bản</summary>
          <ul>
            {submission?.gateReasons.map((r, i) => (
              <li key={i}>{r}</li>
            ))}
          </ul>
        </details>
        {role === "writer" && (
          <>
            <label htmlFor="publication-action">Thao tác</label>
            <select
              id="publication-action"
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                requestKey.current = null;
              }}
            >
              <option value="draft">Tạo/cập nhật nháp WordPress</option>
              <option value="publish">Xuất bản</option>
              <option value="update">Cập nhật bài đã đăng</option>
              <option value="slug">Đổi slug bài đã đăng</option>
              <option value="delete">Chuyển bài vào thùng rác</option>
            </select>
            <label>
              ID bài WordPress (bắt buộc khi cập nhật/đổi slug/xóa)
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
            <button
              className="button button-primary"
              disabled={
                disabled ||
                !config?.ready ||
                !currentSchema ||
                !!submission?.gateReasons.length ||
                (action !== "draft" && !submission?.contentApproved) ||
                (["update", "delete", "slug"].includes(action) && !remoteId)
              }
              onClick={() => void propose()}
            >
              Lập yêu cầu WordPress
            </button>
          </>
        )}
        {jobs.map((job) => (
          <div className="publication-job" key={job.id}>
            <strong>
              {job.payload.action} · {states[job.state] || job.state}
            </strong>
            <p>Đích: {job.payload.targetUrl}</p>
            <p className="publication-revision">
              Bản: {job.payload.revisionId}
            </p>
            {job.error && <p role="alert">{job.error}</p>}
            {job.result?.remoteId && (
              <p>
                ID bài WordPress: {job.result.remoteId} · {job.result.status}
              </p>
            )}
            {job.result?.url && (
              <a href={job.result.url} target="_blank" rel="noreferrer">
                Xem kết quả WordPress
              </a>
            )}
            {role === "reviewer" && job.state === "awaiting_approval" && (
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
            {role === "reviewer" &&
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
            {role !== "admin" && job.state === "queued" && (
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
            {role === "reviewer" && job.state === "uncertain" && (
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
        ))}
      </div>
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
              Thao tác: <strong>{confirm.job.payload.action}</strong> · trạng
              thái đích: {confirm.job.payload.body.status || "trash"}
            </p>
            <p>Site: {confirm.job.payload.site.url}</p>
            <p>URL bài: {confirm.job.payload.targetUrl}</p>
            <p className="publication-revision">
              Revision: {confirm.job.payload.revisionId}
            </p>
            <p className="publication-revision">
              Payload hash: {confirm.job.payloadHash}
            </p>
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
