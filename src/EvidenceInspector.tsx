import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  CircleAlert,
} from "lucide-react";
import SourceDetails from "./SourceDetails";
import type { Article, Claim, Source } from "./types";

export function claimLabel(claim: Claim) {
  return claim.checked !== true
    ? "Chưa kiểm tra"
    : claim.verdict === "supported"
      ? "Có bằng chứng hỗ trợ"
      : claim.verdict === "contradicted"
        ? "Nguồn mâu thuẫn"
        : "Chưa đủ bằng chứng";
}
export default function EvidenceInspector({
  article,
  sources,
  source,
  onSource,
  selectedId,
  onSelect,
  onLocate,
  onEdit,
}: {
  article: Article;
  sources: Source[];
  source: Source | null;
  onSource: (source: Source | null) => void;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onLocate: (id: string) => void;
  onEdit?: (id: string) => void;
}) {
  const [filter, setFilter] = useState<"issues" | "all">("issues");
  const unresolved = article.claims.filter(
    (item) => item.checked !== true || item.verdict !== "supported",
  );
  useEffect(() => {
    if (
      filter === "issues" &&
      selectedId &&
      !unresolved.some((item) => item.id === selectedId)
    ) {
      setFilter("all");
    }
  }, [filter, selectedId, article.claims]);
  const showAll =
    filter === "all" ||
    (!!selectedId && !unresolved.some((item) => item.id === selectedId));
  const visibleClaims = showAll ? article.claims : unresolved;
  const claim =
    article.claims.find((item) => item.id === selectedId) ||
    article.claims.find(
      (item) => item.checked !== true || item.verdict !== "supported",
    ) ||
    article.claims[0];
  const claimIndex = claim
    ? visibleClaims.findIndex((item) => item.id === claim.id)
    : -1;
  const moveClaim = (offset: number) => {
    if (!visibleClaims.length) return;
    const next =
      (claimIndex + offset + visibleClaims.length) % visibleClaims.length;
    onSelect(visibleClaims[next].id);
  };
  const evidenceSource = sources.find((item) => item.id === claim?.sourceId);
  return (
    <section
      className="inspector-block evidence-inspector"
      aria-label="Đối chiếu bằng chứng"
    >
      <div className="section-heading">
        <h2>Đối chiếu bằng chứng</h2>
        <span className="count">{article.claims.length}</span>
      </div>
      <p className="inspector-context">
        {article.engine === "ai"
          ? "AI đối chiếu với các tài liệu đã lưu."
          : "Báo cáo mẫu · Chưa kiểm chứng bằng AI."}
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
      ) : article.claims.length ? (
        <>
          <div
            className="claim-filters"
            role="group"
            aria-label="Lọc khẳng định"
          >
            <button
              aria-pressed={!showAll}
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
          <div className="claim-list" role="group" aria-label="Chọn khẳng định">
            {visibleClaims.map((item) => (
              <button
                key={item.id}
                aria-pressed={claim?.id === item.id}
                onClick={() => onSelect(item.id)}
              >
                <span>{item.text}</span>
                <small
                  className={
                    item.checked && item.verdict === "supported"
                      ? "supported"
                      : "unresolved"
                  }
                >
                  {claimLabel(item)}
                </small>
              </button>
            ))}
            {!visibleClaims.length && (
              <p className="inspector-context">
                Không có câu cần xử lý trong báo cáo này. Chọn “Tất cả” để xem
                bằng chứng.
              </p>
            )}
          </div>
          <div className="selected-claim" aria-live="polite">
            <div
              className="evidence-navigation"
              aria-label="Điều hướng khẳng định"
            >
              <span>
                {claimIndex + 1} / {visibleClaims.length} khẳng định
              </span>
              <div>
                <button
                  className="button button-secondary"
                  onClick={() => moveClaim(-1)}
                  disabled={visibleClaims.length < 2}
                  aria-label="Khẳng định trước"
                >
                  Trước
                </button>
                <button
                  className="button button-secondary"
                  onClick={() => moveClaim(1)}
                  disabled={visibleClaims.length < 2}
                  aria-label="Khẳng định tiếp theo"
                >
                  Tiếp <ArrowRight size={14} />
                </button>
              </div>
            </div>
            <span
              className={
                "evidence-verdict " +
                (claim.checked === true && claim.verdict === "supported"
                  ? "supported"
                  : "unresolved")
              }
            >
              {claim.checked === true && claim.verdict === "supported" ? (
                <CheckCircle2 size={15} />
              ) : (
                <CircleAlert size={15} />
              )}{" "}
              {claimLabel(claim)}
            </span>
            <h3>{claim.text}</h3>
            {claim.explanation && <p>{claim.explanation}</p>}
            <div className="evidence-claim-actions">
              <button
                className="button button-secondary"
                onClick={() => onLocate(claim.id)}
              >
                Đi tới câu trong bài
              </button>
              {onEdit && (
                <button
                  className="button button-primary"
                  onClick={() => onEdit(claim.id)}
                >
                  Sửa câu này
                </button>
              )}
            </div>
            {claim.quote ? (
              <>
                <span className="evidence-caption">Đoạn bằng chứng</span>
                <blockquote>{claim.quote}</blockquote>
                {evidenceSource && (
                  <button
                    className="evidence-source-link"
                    onClick={() => onSource(evidenceSource)}
                  >
                    <span>
                      {evidenceSource.title}
                      <small>
                        {evidenceSource.origin === "self-authored-fixture"
                          ? "Nguồn mẫu tự biên soạn"
                          : evidenceSource.domain}
                      </small>
                    </span>
                    <ArrowUpRight size={16} />
                  </button>
                )}
              </>
            ) : (
              <p className="source-security-note">
                Chưa có đoạn bằng chứng hỗ trợ khẳng định này.
              </p>
            )}
          </div>
        </>
      ) : (
        <p className="inspector-context">
          Báo cáo xuất hiện sau bước kiểm chứng.
        </p>
      )}
    </section>
  );
}
