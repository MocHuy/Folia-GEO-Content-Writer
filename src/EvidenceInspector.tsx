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
  if (claim.checked !== true) return "Chưa kiểm tra";
  if (claim.verdict === "supported") return "Có bằng chứng hỗ trợ";
  if (claim.verdict === "contradicted") return "Nguồn mâu thuẫn";
  if (claim.abstainReason === "tier_insufficient") return "Thiếu nguồn Tier A/B";
  return "Chưa đủ bằng chứng";
}

export function actionLabel(action?: string) {
  switch (action) {
    case "keep":
      return "Giữ lại";
    case "rewrite":
      return "Cần viết lại";
    case "remove":
      return "Cần xóa bỏ";
    default:
      return null;
  }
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
            {claim.location && (
              <div style={{ fontSize: "12px", color: "var(--muted)", marginBottom: "4px" }}>
                <span>Mục: {claim.location.heading}</span>
                {claim.location.paragraphIndex !== undefined && (
                  <span> · Đoạn {claim.location.paragraphIndex + 1}</span>
                )}
              </div>
            )}
            <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap", margin: "6px 0" }}>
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
              {claim.action && (
                <span
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    padding: "2px 8px",
                    borderRadius: "4px",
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
                  Khuyến nghị: {actionLabel(claim.action)}
                </span>
              )}
              {claim.statusChange === "resolved" && (
                <span
                  style={{
                    fontSize: "11px",
                    padding: "2px 6px",
                    borderRadius: "4px",
                    background: "#dcfce7",
                    color: "#166534",
                  }}
                >
                  Đã sửa ở vòng 2
                </span>
              )}
            </div>
            <h3>{claim.text}</h3>
            {claim.explanation && <p>{claim.explanation}</p>}
            {claim.suggestedCorrection && (
              <div
                style={{
                  margin: "8px 0",
                  padding: "8px 10px",
                  borderRadius: "4px",
                  background: "#faf5ff",
                  border: "1px solid #e9d5ff",
                  fontSize: "12px",
                  lineHeight: "1.5",
                  color: "var(--ink)",
                }}
              >
                <strong
                  style={{
                    display: "block",
                    color: "var(--muted)",
                    fontSize: "11px",
                    textTransform: "uppercase",
                    letterSpacing: "0.5px",
                    marginBottom: "2px",
                  }}
                >
                  Gợi ý sửa đổi
                </strong>
                {claim.suggestedCorrection}
              </div>
            )}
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
            {claim.evidence && claim.evidence.length > 0 ? (
              <>
                <span className="evidence-caption">
                  Đoạn bằng chứng đối chiếu ({claim.evidence.length})
                </span>
                {claim.evidence.map((ev, idx) => {
                  const src =
                    sources.find((s) => s.id === ev.sourceId) ||
                    (evidenceSource?.id === ev.sourceId ? evidenceSource : null);
                  return (
                    <div key={ev.chunkId || idx} style={{ margin: "8px 0 12px" }}>
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: "6px",
                          marginBottom: "4px",
                        }}
                      >
                        {ev.trustTier && (
                          <span
                            style={{
                              display: "inline-block",
                              padding: "1px 6px",
                              borderRadius: "3px",
                              fontSize: "10px",
                              fontWeight: 600,
                              background:
                                ev.trustTier === "A"
                                  ? "#ede9fe"
                                  : ev.trustTier === "B"
                                    ? "#e0e7ff"
                                    : "#f3f4f6",
                              color:
                                ev.trustTier === "A"
                                  ? "#5b21b6"
                                  : ev.trustTier === "B"
                                    ? "#3730a3"
                                    : "#4b5563",
                              border: "1px solid rgba(0,0,0,0.08)",
                            }}
                          >
                            Tier {ev.trustTier}
                          </span>
                        )}
                        <span style={{ fontSize: "11px", color: "var(--muted)" }}>
                          {ev.domain || src?.domain || "Nguồn nội bộ"}
                        </span>
                      </div>
                      <blockquote>{ev.quote}</blockquote>
                      {src && (
                        <button
                          className="evidence-source-link"
                          onClick={() => onSource(src)}
                          style={{ marginTop: "4px" }}
                        >
                          <span>
                            {src.title}
                            <small>
                              {src.origin === "self-authored-fixture"
                                ? "Nguồn mẫu tự biên soạn"
                                : src.domain}
                            </small>
                          </span>
                          <ArrowUpRight size={14} />
                        </button>
                      )}
                    </div>
                  );
                })}
              </>
            ) : claim.quote ? (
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
