import { Loader2 } from "lucide-react";
import type { ActiveArticleActivity, Claim, Trace } from "../../types";

export function checkWorkLabel(message: string) {
  if (/nguyên văn|trích đoạn không khớp/.test(message)) return "Đối chiếu lại với câu gốc trong bản thảo.";
  if (/mã nội dung|chia nhỏ|schema/.test(message)) return "Kiểm tra lại theo nhóm nhỏ để tránh bỏ sót khẳng định.";
  if (/Đã đối chiếu \d+ khẳng định, còn/.test(message)) return "Đã hoàn tất đối chiếu các khẳng định với nguồn.";
  return message;
}

export default function CheckDisclosure({ entries, current, claims, onLocate }: {
  entries: Trace[]; current?: ActiveArticleActivity | null; claims: Claim[];
  onLocate: (path: string) => void;
}) {
  const summary = [...entries].reverse().map(e => e.message?.match(/Đã đối chiếu (\d+) khẳng định, còn (\d+) câu cần xử lý/)).find(Boolean);
  const checked = claims.filter(c => c.checked);
  const total = summary ? Number(summary[1]) : checked.length;
  const supported = summary ? total - Number(summary[2]) : checked.filter(c => c.verdict === "supported").length;
  const contradicted = (!summary || checked.length === total) ? checked.filter(c => c.verdict === "contradicted").length : 0;
  const work = [...new Set(entries.map(e => checkWorkLabel(e.message || "")).filter(Boolean))];
  return <section aria-label="Công việc của Bé Đậu">
    {current ? <p><Loader2 size={14} className="spin" aria-hidden="true" /> {current.node === "claim-extraction"
      ? "Đang đọc bản thảo để xác định khẳng định cần kiểm tra."
      : "Đang đối chiếu các khẳng định với nguồn."}</p>
      : total > 0 ? <p><strong>Đã đối chiếu {total} khẳng định.</strong></p>
      : <p>{checkWorkLabel(entries.at(-1)?.message || "Đã xử lý lượt kiểm tra bản thảo.")}</p>}
    {total > 0 && <p><strong>{total - supported - contradicted}</strong>: chưa đủ chứng cứ; <strong>{supported}</strong>: có bằng chứng
      {contradicted > 0 && <>; <strong>{contradicted}</strong>: mâu thuẫn với nguồn</>}</p>}
    <details className="activity-detail">
      <summary>Chi tiết công việc</summary>
      <ul className="activity-chat-points">{work.map((text, i) => <li key={i}>{text}</li>)}</ul>
      {current && <div className="activity-focus"><p>{checkWorkLabel(current.message)}</p>
        {current.subject && <q>{current.subject}</q>}
      </div>}
    </details>
    {checked.length > 0 && <details className="activity-detail">
      <summary>Các khẳng định đã đối chiếu ({checked.length})</summary>
      {checked.map(claim => <details key={claim.id} className="activity-finding" data-agent="check">
        <summary><span className="activity-finding-summary"><span>{claim.text}</span>
          <span className="activity-finding-meta"><span data-passed={claim.verdict === "supported" || Boolean(claim.supervisorAccepted)}>
            {claim.verdict === "supported" ? "Có bằng chứng" : claim.supervisorAccepted ? "Suy luận hợp lệ" : claim.verdict === "contradicted" ? "Mâu thuẫn với nguồn" : "Chưa đủ chứng cứ"}
          </span></span></span></summary>
        <div className="activity-finding-detail"><p>{claim.explanation}</p>
          {claim.supervisorAccepted && claim.supervisorAcceptReason && <p>Bé Đậu (Suy luận hợp lệ): {claim.supervisorAcceptReason}</p>}
          {claim.suggestedCorrection && <p>{claim.suggestedCorrection}</p>}
          {claim.location?.path && <button type="button" className="text-link" onClick={() => onLocate(claim.location!.path.split(".sentence.")[0])}>Tới câu trong bài</button>}
        </div>
      </details>)}
    </details>}
  </section>;
}
