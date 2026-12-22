import { useEffect, useId, useRef, useState } from "react";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  CheckCircle2,
  CircleAlert,
} from "lucide-react";
import "./features/articles/evidence.css";
import ClaimRepair, { type RepairDraft } from "./features/articles/ClaimRepair";
import SourceDetails from "./SourceDetails";
import { isClaimResolved } from "./features/articles/state";
import type { Article, Claim, Source } from "./types";

export function claimLabel(claim: Claim) {
  if (claim.checked !== true) return "Chưa kiểm tra";
  if (claim.verdict === "supported") return "Có bằng chứng hỗ trợ";
  if (claim.supervisorAccepted) return "Chấp nhận (hiển nhiên)";
  if (claim.verdict === "contradicted") return "Nguồn mâu thuẫn";
  if (claim.abstainReason === "citation_mismatch") return "Chưa gắn đúng trích dẫn";
  if (claim.abstainReason === "tier_insufficient") return "Thiếu nguồn Tier A/B";
  return "Chưa đủ bằng chứng";
}

export function actionLabel(action?: string) {
  switch (action) {
    case "keep":
      return "Giữ lại";
    case "rewrite":
      return "Đề xuất viết lại";
    case "remove":
      return "Đề xuất xóa câu";
    default:
      return null;
  }
}
function ClampText({ children, as: Tag = "p", className }: { children: string; as?: "p" | "blockquote"; className?: string }) {
  const [open, setOpen] = useState(false);
  const long = children.length > 140;
  return (
    <>
      <Tag className={(className ? className + " " : "") + "evidence-clamp"} data-open={open || !long}>{children}</Tag>
      {long && (
        <button type="button" className="text-link evidence-more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Thu gọn" : "Xem thêm"}
        </button>
      )}
    </>
  );
}

const evidenceCriteria: Record<string, string> = {
  directSupport: "Hỗ trợ trực tiếp", scope: "Đúng mẫu và điều kiện", independence: "Đủ nguồn độc lập",
  currency: "Phù hợp thời điểm", consistency: "Nhất quán giữa nguồn", citationBinding: "Trích dẫn tại câu",
  tierSufficiency: "Đủ nguồn theo quy tắc Tier",
};
const evidenceStatus = { pass: "Đạt", partial: "Đạt một phần", fail: "Chưa đạt", unknown: "Chưa rõ" };
const evidenceStatusRank: Record<string, number> = { fail: 0, partial: 1, unknown: 2, pass: 3 };

function assessmentSummary(metrics: Record<string, string>) {
  const values = Object.values(metrics);
  const parts = [
    [values.filter((status) => status === "fail").length, "chưa đạt"],
    [values.filter((status) => status === "partial").length, "đạt một phần"],
    [values.filter((status) => status === "unknown").length, "chưa rõ"],
  ].filter(([count]) => count).map(([count, label]) => `${count} ${label}`);
  return parts.length ? parts.join(", ") : "Đạt mọi tiêu chí";
}

export default function EvidenceInspector({
  article,
  sources,
  source,
  onSource,
  selectedId,
  onSelect,
  onLocate,
  onSave,
  onRepair,
}: {
  article: Article;
  sources: Source[];
  source: Source | null;
  onSource: (source: Source | null) => void;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onLocate: (id: string) => void;
  onSave?: (id: string, text: string, citations: RepairDraft['citations']) => Promise<void>;
  onRepair?: (id: string, mode: string) => Promise<RepairDraft>;
}) {
  const [listOpen, setListOpen] = useState(false);
  const listId = useId();
  const listToggle = useRef<HTMLButtonElement>(null);
  const [filter, setFilter] = useState<"issues" | "all">("issues");
  const supportedCount = article.claims.filter(
    (item) => item.checked === true && item.verdict === "supported",
  ).length;
  const acceptedCount = article.claims.filter(
    (item) => item.checked === true && item.verdict !== "supported" && Boolean(item.supervisorAccepted),
  ).length;
  const unresolved = article.claims.filter((item) => !isClaimResolved(item));
  useEffect(() => {
    if (
      filter === "issues" &&
      selectedId &&
      article.claims.some(item => item.id === selectedId) &&
      !unresolved.some((item) => item.id === selectedId)
    ) {
      setFilter("all");
    }
  }, [filter, selectedId, article.claims]);
  const contradicted = unresolved.filter(item => item.checked === true && item.verdict === "contradicted").length;
  const showAll =
    !unresolved.length || filter === "all" ||
    (!!selectedId && article.claims.some(item => item.id === selectedId) && !unresolved.some((item) => item.id === selectedId));
  const visibleClaims = showAll ? article.claims : unresolved;
  const claim =
    visibleClaims.find((item) => item.id === selectedId) || visibleClaims[0];
  const claimIndex = claim
    ? visibleClaims.findIndex((item) => item.id === claim.id)
    : -1;
  const pageSize = 5;
  const pageStart = Math.max(0, Math.floor(claimIndex / pageSize) * pageSize);
  const moveClaim = (offset: number) => {
    if (!visibleClaims.length) return;
    const next =
      (claimIndex + offset + visibleClaims.length) % visibleClaims.length;
    onSelect(visibleClaims[next].id);
  };
  const evidenceSource = sources.find((item) => item.id === claim?.sourceId);
  const claimVerdict =
    claim?.checked === true && claim.verdict === "supported"
      ? "supported"
      : claim?.checked === true && claim.supervisorAccepted
        ? "accepted"
        : "unresolved";
  const claimTone = claim?.checked === true && claim.verdict === "contradicted" ? "contradicted" : claimVerdict;
  return (
    <section
      className="inspector-block evidence-inspector"
      aria-label="Đối chiếu bằng chứng"
    >
      <h2 className="sr-only">Đối chiếu bằng chứng</h2>
      <p className="inspector-context">
        {article.engine === "ai"
          ? "AI đối chiếu với các tài liệu đã lưu."
          : "Báo cáo mẫu, chưa kiểm chứng bằng AI."}
      </p>
      {source ? (
        <>
          <button
            className="text-link evidence-back"
            onClick={() => onSource(null)}
          >
            <ArrowLeft size={14} />
            Về khẳng định
          </button>
          <SourceDetails source={source} />
        </>
      ) : claim ? (
        <>
          <div
            className="evidence-summary-bar"
            role="img"
            aria-label={`${supportedCount} có bằng chứng, ${acceptedCount} chấp nhận hiển nhiên, ${unresolved.length - contradicted} chưa đủ căn cứ, ${contradicted} mâu thuẫn, trên tổng ${article.claims.length} khẳng định`}
          >
            <span className="supported" style={{ flexGrow: supportedCount }} />
            <span className="accepted" style={{ flexGrow: acceptedCount }} />
            <span className="unresolved" style={{ flexGrow: unresolved.length - contradicted }} />
            <span className="contradicted" style={{ flexGrow: contradicted }} />
          </div>
          <ul className="evidence-summary" aria-label="Kết quả đối chiếu">
            <li className="supported"><span>Có bằng chứng</span><strong>{supportedCount}</strong></li>
            <li className="accepted"><span>Chấp nhận (hiển nhiên)</span><strong>{acceptedCount}</strong></li>
            <li className="unresolved"><span>Chưa đủ căn cứ</span><strong>{unresolved.length - contradicted}</strong></li>
            <li className="contradicted"><span>Mâu thuẫn</span><strong>{contradicted}</strong></li>
          </ul>
          {!unresolved.length && <p className="evidence-all-supported">
            {acceptedCount > 0
              ? `Mọi khẳng định cần đối chiếu đều có bằng chứng; ${acceptedCount} ý hiển nhiên đã được Bé Lứt chấp nhận không cần trích nguồn.`
              : "Mọi khẳng định trong báo cáo đều có bằng chứng hỗ trợ."}
          </p>}
          <div
            className="claim-filters"
            role="group"
            aria-label="Lọc khẳng định"
          >
            <button
              aria-pressed={!showAll}
              disabled={!unresolved.length}
              onClick={() => {
                setFilter("issues");
                if (unresolved.length) onSelect(unresolved[0].id);
              }}
            >
              Cần xử lý ({unresolved.length})
            </button>
            <button aria-pressed={showAll} onClick={() => setFilter("all")}>
              Tất cả ({article.claims.length})
            </button>
          </div>
          <div className="evidence-claim-toolbar">
            <button
              className="text-link evidence-list-toggle"
              type="button"
              aria-expanded={listOpen}
              aria-controls={listId}
              aria-label={`Danh sách khẳng định, đang xem ${claimIndex + 1} trên ${visibleClaims.length}`}
              ref={listToggle}
              onClick={() => setListOpen(!listOpen)}
            >
              <ChevronRight size={14} aria-hidden="true" /> Khẳng định {claimIndex + 1}/{visibleClaims.length}
            </button>
            <span className="sr-only" aria-live="polite">Khẳng định {claimIndex + 1} trên {visibleClaims.length}</span>
            <div className="evidence-claim-pager" role="group" aria-label="Điều hướng khẳng định">
              <button type="button" aria-label="Khẳng định trước" onClick={() => moveClaim(-1)} disabled={visibleClaims.length < 2}>
                <ChevronLeft size={16} aria-hidden="true" />
              </button>
              <button type="button" aria-label="Khẳng định tiếp theo" onClick={() => moveClaim(1)} disabled={visibleClaims.length < 2}>
                <ChevronRight size={16} aria-hidden="true" />
              </button>
            </div>
          </div>
          <div id={listId} hidden={!listOpen}>
            <div className="evidence-claim-options" role="group" aria-label="Chọn khẳng định">
              {visibleClaims.slice(pageStart, pageStart + pageSize).map((item, index) => (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={claim.id === item.id}
                  onClick={() => {
                    onSelect(item.id);
                    setListOpen(false);
                    listToggle.current?.focus({ preventScroll: true });
                  }}
                >
                  <span className="evidence-claim-number">{pageStart + index + 1}</span>
                  <span className="evidence-claim-option-text">
                    <span>{item.text}</span>
                    <small>{claimLabel(item)}</small>
                  </span>
                </button>
              ))}
            </div>
            {visibleClaims.length > pageSize && (
              <div className="evidence-page-actions">
                <button type="button" className="text-link" onClick={() => onSelect(visibleClaims[pageStart - pageSize].id)} disabled={!pageStart}>
                  Nhóm trước
                </button>
                <button type="button" className="text-link" onClick={() => onSelect(visibleClaims[pageStart + pageSize].id)} disabled={pageStart + pageSize >= visibleClaims.length}>
                  Nhóm sau
                </button>
              </div>
            )}
          </div>
          <div className="selected-claim" data-verdict={claimTone}>
            {claim.location && (
              <div className="evidence-location">
                <span>{claim.location.heading}</span>
                {claim.location.paragraphIndex !== undefined && (
                  <span>, đoạn {claim.location.paragraphIndex + 1}</span>
                )}
              </div>
            )}
            <h3 aria-live="polite">{claim.text}</h3>
            <div className="evidence-badges">
              <span className={"evidence-verdict " + claimVerdict}>
                {claimVerdict === "supported" || claimVerdict === "accepted" ? (
                  <CheckCircle2 size={15} aria-hidden="true" />
                ) : (
                  <CircleAlert size={15} aria-hidden="true" />
                )}{" "}
                {claimLabel(claim)}
              </span>
              {claim.statusChange === "resolved" && (
                <span className="evidence-badge evidence-resolved">
                  Đã sửa ở vòng 2
                </span>
              )}
            </div>
            {claim.supervisorAccepted && claim.supervisorAcceptReason && (
              <p className="evidence-accepted-note">
                <strong>Bé Lứt:</strong> {claim.supervisorAcceptReason}
              </p>
            )}
            {claim.explanation && <ClampText className="evidence-explanation">{claim.explanation}</ClampText>}
            {claim.checked && <p className="evidence-caption">{claim.reused
              ? 'Giữ kết quả còn hiệu lực: nội dung, ngữ cảnh và bộ nguồn không thay đổi.'
              : 'Đã đối chiếu trong lượt kiểm chứng này.'}</p>}
            {claim.evidence && claim.evidence.length > 0 ? (
              <>
                {claim.evidence.map((ev, idx) => {
                  const src =
                    sources.find((s) => s.id === ev.sourceId) ||
                    (evidenceSource?.id === ev.sourceId ? evidenceSource : null);
                  return (
                    <div key={ev.chunkId || idx} className="evidence-excerpt">
                      <div className="evidence-badges">
                        {src && <strong>{src.title}</strong>}
                        {ev.trustTier && (
                          <span className="evidence-badge">
                            Tier {ev.trustTier}
                          </span>
                        )}
                        {!src && (
                          <span className="evidence-location">{ev.origin === "article_brand_snapshot" ? "Theo hồ sơ thương hiệu" : ev.domain || "Nguồn nội bộ"}</span>
                        )}
                      </div>
                      <ClampText as="blockquote">{ev.quote}</ClampText>

                    </div>
                  );
                })}
              </>
            ) : claim.quote ? (
              <>
                <blockquote>{claim.quote}</blockquote>

              </>
            ) : (
              <p className="evidence-empty">Chưa có đoạn bằng chứng.</p>
            )}
            {claim.suggestedCorrection && (
              <div className="evidence-correction">
                <strong>Gợi ý sửa</strong>
                <ClampText>{claim.suggestedCorrection}</ClampText>
              </div>
            )}
            {claim.evidenceAssessment && (
              <details className="evidence-assessment">
                <summary>
                  <span>Kiểm tra dẫn chứng</span>
                  <small>{assessmentSummary(claim.evidenceAssessment.metrics)}</small>
                </summary>
                <dl>{Object.entries(claim.evidenceAssessment.metrics)
                  .sort(([, a], [, b]) => (evidenceStatusRank[a] ?? 4) - (evidenceStatusRank[b] ?? 4))
                  .map(([key, status]) => (
                    <div key={key}><dt>{evidenceCriteria[key] || key}</dt><dd data-status={status}>{evidenceStatus[status]}</dd></div>
                  ))}</dl>
                {claim.evidenceAssessment.items.map((item) => (
                  <div key={item.evidenceId} className="evidence-assessment-item">
                    <strong>{claim.evidence?.some(ev => ev.sourceId === item.sourceId && ev.origin === "article_brand_snapshot")
                      ? "Theo hồ sơ thương hiệu" : sources.find((s) => s.id === item.sourceId)?.title || "Chưa có tên nguồn"}</strong>
                    <p>{item.relation === "entails" ? "Hỗ trợ" : item.relation === "refutes" ? "Bác bỏ" : "Chưa đủ hỗ trợ"}{item.tier && `, Tier ${item.tier}`}</p>
                    <ClampText>{item.reason}</ClampText>
                  </div>
                ))}
              </details>
            )}
            <div className="evidence-claim-actions">
              <button
                className="button button-secondary"
                onClick={() => onLocate(claim.id)}
              >
                Xem trong bài
              </button>

            </div>
            {onSave && <ClaimRepair key={`${claim.id}:${article.contentHash}`} claim={claim} onRepair={onRepair} onSave={onSave}
              onNext={() => { if (visibleClaims.length > 1) moveClaim(1); }} />}
          </div>
        </>
      ) : (
        <p className="inspector-context">Báo cáo xuất hiện sau bước kiểm chứng.</p>
      )}
    </section>
  );
}
