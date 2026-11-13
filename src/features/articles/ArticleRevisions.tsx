import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Article } from "../../types";
import ArticleDocument from "./ArticleDocument";

type Revision = Pick<Article, "title" | "excerpt" | "content" | "contentVersion" | "engine" | "createdAt" | "metaDescription"> & {
  revisionId: string;
  contentHash?: string;
  contentModifiedAt?: string;
};
type RevisionList = { currentRevisionId: string; items: Revision[] };

const revisionDate = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });

export default function ArticleRevisions({ articleId }: { articleId: string }) {
  const [result, setResult] = useState<RevisionList | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [selectedId, setSelectedId] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void api<RevisionList>(`/articles/${encodeURIComponent(articleId)}/revisions`, { signal: controller.signal })
      .then((revisions) => { if (!controller.signal.aborted) setResult(revisions); })
      .catch((cause: Error) => { if (!controller.signal.aborted) setError(cause.message); });
    return () => controller.abort();
  }, [articleId, attempt]);

  const selected = result?.items.find((item) => item.revisionId === selectedId);
  const snapshots = new Map<string, Revision>();
  for (const item of result?.items ?? []) {
    const key = item.contentHash ? `${item.contentVersion}:${item.contentHash}` : item.revisionId;
    if (snapshots.get(key)?.revisionId !== result?.currentRevisionId) snapshots.set(key, item);
  }
  const revisions = [...snapshots.values()].reverse();
  return (
    <section className="article-revisions" aria-label="Phiên bản đã lưu">
      {error ? (
        <>
          <p role="alert">{error}</p>
          <button className="button button-secondary" onClick={() => { setError(""); setAttempt(attempt + 1); }}>Tải lại phiên bản</button>
        </>
      ) : !result ? <p role="status">Đang tải phiên bản…</p> : result.items.length === 0 ? <p>Chưa có phiên bản đã lưu.</p> : (
        <label className="article-revision-picker">
          Xem bản đã lưu
          <select value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>
            <option value="">Chọn phiên bản</option>
            {revisions.map((item) => {
              const date = new Date(item.contentModifiedAt || item.createdAt);
              const when = Number.isNaN(date.valueOf()) ? "" : ` · ${revisionDate.format(date)}`;
              const current = item.revisionId === result.currentRevisionId ? " · Hiện tại" : "";
              return <option key={item.revisionId} value={item.revisionId}>
                Phiên bản {item.contentVersion ?? 0}{when}{current}
              </option>;
            })}
          </select>
        </label>
      )}
      {selected && (
        <div className="article-revision-content">
          {selected.title && <h3>{selected.title}</h3>}
          {selected.content?.length || selected.excerpt ? (
            <ArticleDocument
              article={{ ...selected, content: selected.content || [], excerpt: selected.excerpt || "", sourceIds: [] }}
              highlight={false}
              saved
            />
          ) : <p>Bản này chưa có nội dung.</p>}
        </div>
      )}
    </section>
  );
}
