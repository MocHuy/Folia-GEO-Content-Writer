import { useEffect, useState } from "react";
import { Check, FileClock } from "lucide-react";
import { api, post } from "../../api";
import { Modal } from "../../components";
import type { Article } from "../../types";
import ArticleDocument from "./ArticleDocument";

type Revision = Pick<Article, "title" | "excerpt" | "content" | "contentVersion" | "engine" | "createdAt" | "metaDescription"> & {
  revisionId: string;
  versionNumber: number;
  contentHash?: string;
  contentModifiedAt?: string;
};
type RevisionList = { currentRevisionId: string; items: Revision[] };

const revisionDate = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });

export default function ArticleRevisions({ articleId, revisionKey, canRestore, onRestored }: {
  articleId: string;
  revisionKey?: string;
  canRestore?: boolean;
  onRestored?: () => Promise<void>;
}) {
  const [result, setResult] = useState<RevisionList | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [selectedId, setSelectedId] = useState("");
  const [restoring, setRestoring] = useState(false);
  const [restoreError, setRestoreError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    void api<RevisionList>(`/articles/${encodeURIComponent(articleId)}/revisions`, { signal: controller.signal })
      .then((revisions) => { if (!controller.signal.aborted) setResult(revisions); })
      .catch((cause: Error) => { if (!controller.signal.aborted) setError(cause.message); });
    return () => controller.abort();
  }, [articleId, revisionKey, attempt]);

  const snapshots = new Map<string, Revision>();
  for (const item of result?.items ?? []) {
    if (!Number.isInteger(item.versionNumber) || item.versionNumber < 1) continue;
    const key = item.contentHash ? `${item.contentVersion}:${item.contentHash}` : item.revisionId;
    if (snapshots.get(key)?.revisionId !== result?.currentRevisionId) snapshots.set(key, item);
  }
  const revisions = [...snapshots.values()].reverse();
  const selected = revisions.find((item) => item.revisionId === selectedId);
  return (
    <section className="ws-article-revisions" aria-label="Các phiên bản đã viết">
      <span className="ws-nav-label">Các phiên bản đã viết</span>
      {error ? (
        <>
          <p role="alert">{error}</p>
          <button type="button" className="ws-nav-item" onClick={() => setAttempt(attempt + 1)}>Tải lại phiên bản</button>
        </>
      ) : !result ? <p role="status">Đang tải phiên bản…</p> : revisions.length === 0 ? <p>Chưa có phiên bản hoàn thiện.</p> : (
        <div className="ws-revision-list">
          {revisions.map((item) => {
            const date = new Date(item.contentModifiedAt || item.createdAt);
            const when = Number.isNaN(date.valueOf()) ? "" : revisionDate.format(date);
            const current = item.revisionId === result.currentRevisionId;
            return (
              <button key={item.revisionId} type="button" className="ws-nav-item ws-revision-item"
                aria-haspopup="dialog" onClick={() => { setRestoreError(""); setSelectedId(item.revisionId); }}>
                <FileClock size={15} aria-hidden="true" />
                <span className="ws-revision-copy">
                  <strong>Phiên bản {item.versionNumber}{current && <span className="sr-only">, hiện tại</span>}</strong>
                  {when && <small>{when}</small>}
                </span>
                {current && <Check size={14} aria-label="Hiện tại" />}
              </button>
            );
          })}
        </div>
      )}
      {selected && (
        <Modal open onOpenChange={(open) => { if (!open && !restoring) setSelectedId(""); }}
          title={`Phiên bản ${selected.versionNumber}`} description="" className="article-revision-dialog">
          <div className="article-revision-content">
            {selected.title && <h3>{selected.title}</h3>}
            {selected.engine !== "ai" && <span className="engine-label">Dữ liệu mẫu</span>}
            {selected.content?.length || selected.excerpt ? (
              <ArticleDocument
                article={{ ...selected, content: selected.content || [], excerpt: selected.excerpt || "", sourceIds: [] }}
                highlight={false}
                saved
              />
            ) : <p>Bản này chưa có nội dung.</p>}
            {restoreError && <p role="alert">{restoreError}</p>}
            {canRestore && selected.revisionId !== result?.currentRevisionId && (
              <button type="button" className="button button-secondary" disabled={restoring}
                onClick={() => {
                  setRestoring(true);
                  setRestoreError("");
                  void post(`/articles/${encodeURIComponent(articleId)}/refresh-restore`, { revisionId: selected.revisionId })
                    .then(async () => {
                      await onRestored?.();
                      setSelectedId("");
                      setAttempt(value => value + 1);
                    })
                    .catch((cause: Error) => setRestoreError(cause.message))
                    .finally(() => setRestoring(false));
                }}>
                {restoring ? "Đang khôi phục…" : "Khôi phục bản này"}
              </button>
            )}
          </div>
        </Modal>
      )}
    </section>
  );
}
