import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import type { Article, RefreshProposal } from "../../types";

function refreshLocationLabel(path: string, article: Article) {
  if (path === 'title') return 'Tiêu đề';
  if (path === 'excerpt') return 'Mở bài';
  const [, sectionIndex, field, index, column] = path.split('.');
  const heading = article.content[Number(sectionIndex)]?.heading || 'Nội dung';
  if (field === 'heading') return `Đề mục ${Number(sectionIndex) + 1}`;
  const item = field === 'table' ? `Ô bảng ${Number(index) + 1}, ${Number(column) + 1}`
    : `${field === 'list' ? 'Ý' : 'Đoạn'} ${Number(index) + 1}`;
  return `${item} · ${heading}`;
}

export default function RefreshProposalPanel({
  proposal,
  article,
  onSubmitRewrite,
  canApprove,
  pending,
  onApprove,
  onReject,
  onDirtyChange,
}: {
  proposal: RefreshProposal;
  article: Article;
  onSubmitRewrite?: (edits: Record<string, string>, reason: string) => void;
  canApprove: boolean;
  pending: string;
  onApprove: () => void;
  onReject: (reason: string) => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const [edits, setEdits] = useState<Record<string, string>>(() =>
    Object.fromEntries(proposal.changes.map(change => [change.location, change.after])),
  );
  const [reason, setReason] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [openChanges, setOpenChanges] = useState(() => new Set(proposal.changes.slice(0, 1).map(change => change.id)));
  const fields: Record<string, string> = { title: article.title, excerpt: article.excerpt };
  article.content.forEach((section, i) => {
    const prefix = `content.${i}`;
    fields[`${prefix}.heading`] = section.heading;
    for (const kind of ["paragraphs", "list"] as const) {
      section[kind]?.forEach((value, j) => { fields[`${prefix}.${kind}.${j}`] = value; });
    }
    section.table?.forEach((row, j) => row.forEach((value, k) => { fields[`${prefix}.table.${j}.${k}`] = value; }));
  });
  const changedFields = Object.entries(edits).filter(([path, value]) => value !== fields[path]);
  const draftChanged = Object.entries(edits).some(([path, value]) => {
    const proposed = proposal.changes.find(change => change.location === path);
    return value !== (proposed?.after ?? fields[path]);
  });
  const dirty = Boolean(reason || rejectReason) || draftChanged;
  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);

  return (
    <section className="article-refresh-panel" aria-label="Đề xuất làm mới bài cũ">
      <div className="article-refresh-heading">
        <h2><RefreshCw size={16} aria-hidden="true" /> {proposal.decision === "keep" ? "Giữ nguyên bài" : proposal.decision === "patch" ? "Đề xuất sửa một phần" : "Đề xuất viết lại bài"}</h2>
        <span className="refresh-pending">Chờ duyệt</span>
      </div>
      <p className="refresh-metadata">
        {[
          proposal.origin === "ai" ? "Bản sửa do AI tạo" : article.engine === "ai" ? "Phân tích làm mới" : "Đề xuất trên bài mẫu",
          proposal.origin === "ai" && proposal.model,
          proposal.origin === "ai" && (proposal.scope === "all" ? "Toàn bài" : "Phần được chọn"),
          `${proposal.findings.length} phát hiện`,
          `${proposal.changes.length} thay đổi`,
        ].filter(Boolean).join(" · ")}
      </p>
      {!!proposal.additionalSources?.length && <details>
        <summary>Nguồn bổ sung chờ duyệt ({proposal.additionalSources.length})</summary>
        <p>{proposal.decision === 'keep'
          ? 'Nguồn bổ sung dùng để đối chiếu; xác nhận giữ nguyên bài không thay nguồn đang dùng.'
          : 'Nguồn này chỉ gắn vào bài cùng bản sửa khi được duyệt.'}</p>
        <ul>{proposal.additionalSources.map(source => <li key={`${source.id}:${source.snapshotId}`}>
          {source.originalUrl && /^https?:\/\//.test(source.originalUrl)
            ? <a href={source.originalUrl} target="_blank" rel="noreferrer">{source.title}</a>
            : source.title}
        </li>)}</ul>
      </details>}
      {proposal.findings.length > 0 && (
        <ul className="refresh-findings">
          {proposal.findings.map((finding) => <li key={finding.id}>{finding.reason}</li>)}
        </ul>
      )}
      {proposal.changes.length > 1 && (
        <button type="button" className="text-link refresh-expand" onClick={() => {
          setOpenChanges(openChanges.size === proposal.changes.length
            ? new Set()
            : new Set(proposal.changes.map(change => change.id)));
        }}>
          {openChanges.size === proposal.changes.length ? "Thu gọn tất cả" : "Mở tất cả"}
        </button>
      )}
      {proposal.changes.map((change, index) => (
        <details key={change.id} open={openChanges.has(change.id)} onToggle={(event) => {
          const open = event.currentTarget.open;
          setOpenChanges(current => {
            if (current.has(change.id) === open) return current;
            const next = new Set(current);
            if (open) next.add(change.id);
            else next.delete(change.id);
            return next;
          });
        }}>
          <summary>{index + 1}. {refreshLocationLabel(change.location, article)}</summary>
          <p className="refresh-change-reason">{change.reason}</p>
          <div className="article-refresh-diff">
            <div><span>Hiện tại</span><del>{change.before}</del></div>
            <div><span>Đề xuất</span><ins>{change.after}</ins></div>
          </div>
          {!!change.evidence?.length && <details className="refresh-evidence"><summary>Nguồn đối chiếu ({change.evidence.length})</summary>
            {change.evidence.map((item, index) => <blockquote key={index}><strong>{item.title || 'Nguồn tham khảo'}</strong><p>{item.quote}</p></blockquote>)}
          </details>}
        </details>
      ))}
      {proposal.requiresWriter && (
        <p>Đang chờ người viết gửi bản sửa để duyệt.</p>
      )}
      {proposal.decision === "rewrite" && onSubmitRewrite && (
        <details>
          <summary>Soạn bản viết lại</summary>
          <form className="form-stack" onSubmit={event => { event.preventDefault(); onSubmitRewrite(Object.fromEntries(changedFields), reason.trim()); }}>
            {Object.entries(edits).map(([path, value]) => (
              <label key={path}>{refreshLocationLabel(path, article)}
                <textarea value={value} onChange={e => setEdits({ ...edits, [path]: e.target.value })} />
              </label>
            ))}
            <label>
              Thêm trường khác
              <select value="" onChange={(event) => {
                const path = event.target.value;
                if (path) setEdits(current => ({ ...current, [path]: fields[path] }));
              }}>
                <option value="">Chọn trường cần sửa</option>
                {Object.keys(fields).filter(path => !(path in edits)).map(path => (
                  <option key={path} value={path}>{refreshLocationLabel(path, article)}</option>
                ))}
              </select>
            </label>
            <label>Lý do sửa<textarea required minLength={3} maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></label>
            <button className="button button-secondary" disabled={!!pending || reason.trim().length < 3 || !changedFields.length || changedFields.some(([, value]) => !value.trim())}>Gửi bản sửa để duyệt</button>
          </form>
        </details>
      )}
      {canApprove && (
        <div className="article-toolbar-actions">
          {!proposal.requiresWriter && (
            <button className="button button-primary" disabled={!!pending} onClick={onApprove}>
              Duyệt áp dụng
            </button>
          )}
          <button type="button" className="button button-secondary" disabled={!!pending} aria-expanded={rejecting} onClick={() => setRejecting(!rejecting)}>
            Từ chối…
          </button>
        </div>
      )}
      {canApprove && rejecting && (
        <form className="form-stack refresh-reject" onSubmit={(event) => {
          event.preventDefault();
          onReject(rejectReason.trim());
        }}>
          <label>
            Lý do từ chối
            <textarea required minLength={3} maxLength={1000} value={rejectReason}
              placeholder="Đề xuất chưa đủ căn cứ để áp dụng."
              onChange={(event) => setRejectReason(event.target.value)} />
          </label>
          <button className="button button-secondary" disabled={!!pending || rejectReason.trim().length < 3}>
            Xác nhận từ chối
          </button>
        </form>
      )}
    </section>
  );
}
