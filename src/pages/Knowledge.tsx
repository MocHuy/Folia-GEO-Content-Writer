import { useRef, useState } from "react";
import { Activity, ArrowUpRight, FileText, Flag, Search } from "lucide-react";
import { Empty, dateLabel, timeLabel } from "../components";
import SourceDetails from "../SourceDetails";
import ResearchPanel from "../features/research/ResearchPanel";
import type { Source, ResearchStatus } from "../types";

function getTierBadgeClass(tier?: string | null, origin?: string) {
  if (origin === "self-authored-fixture") {
    return "tier-badge tier-fixture";
  }
  switch (tier) {
    case "A":
      return "tier-badge tier-a";
    case "B":
      return "tier-badge tier-b";
    case "C":
      return "tier-badge tier-c";
    default:
      return "tier-badge tier-c";
  }
}

export default function Knowledge({
  sources,
  research,
  refresh,
  readOnly = false,
}: {
  sources: Source[];
  research?: ResearchStatus | null;
  refresh: () => Promise<void>;
  readOnly?: boolean;
}) {
  const [filter, setFilter] = useState("Tất cả");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const detailRef = useRef<HTMLElement>(null);

  const collections = [
    "Tất cả",
    ...new Set(sources.map((source) => source.collection)),
  ];

  const normalized = (text: string) =>
    text
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[đĐ]/g, "d")
      .toLowerCase();

  const list = sources.filter(
    (source) =>
      (filter === "Tất cả" || source.collection === filter) &&
      normalized(source.title + " " + source.content).includes(
        normalized(query),
      ),
  );

  const selected = list.find((source) => source.id === selectedId);

  const webSources = sources.filter((s) => s.origin === "web");
  const fixtureSources = sources.filter(
    (s) => s.origin === "self-authored-fixture",
  );
  const tierACount = webSources.filter((s) => s.trustTier === "A").length;
  const tierBCount = webSources.filter((s) => s.trustTier === "B").length;
  const tierCCount = webSources.filter((s) => s.trustTier === "C" || !s.trustTier).length;
  const duplicateCount = sources.filter((s) => Boolean(s.duplicateOf)).length;
  const hasDomainStats =
    research?.domainStats && Object.keys(research.domainStats).length > 0;
  const hasRecentFailures =
    research?.recentFailures && research.recentFailures.length > 0;

  return (
    <>
      {!readOnly && (
        <ResearchPanel
          status={research}
          refresh={refresh}
          onCollected={(source) => {
            setFilter("Web");
            setQuery("");
            setSelectedId(source.id);
          }}
        />
      )}

      <div className="knowledge-notice">
        <span className="outlined-label">KHO NGUỒN</span>
        <p>
          {webSources.length} nguồn web ({tierACount} Tier A · {tierBCount} Tier B · {tierCCount} Tier C
          {duplicateCount > 0 ? ` · ${duplicateCount} trùng lặp` : ""}) ·{" "}
          {fixtureSources.length} tài liệu mẫu. Bài AI chỉ nghiên cứu từ nguồn web hợp lệ; dữ liệu mẫu dành cho luồng demo.
        </p>
      </div>

      {(hasDomainStats || hasRecentFailures) && (
        <details className="research-settings crawl-stats-details">
          <summary>
            <Activity size={14} /> Thống kê thu thập &amp; giám sát lỗi crawler ({Object.keys(research?.domainStats || {}).length} domain)
          </summary>
          <div className="crawl-stats-content">
            {hasDomainStats && (
              <div className="crawl-stats-table-wrapper">
                <table className="crawl-stats-table">
                  <thead>
                    <tr>
                      <th>Domain</th>
                      <th>Lần thử</th>
                      <th>Thành công</th>
                      <th>Thất bại</th>
                      <th>Cache-hit</th>
                      <th>Thử lại</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(research!.domainStats!).map(([domain, stats]) => (
                      <tr key={domain}>
                        <td>
                          <code>{domain}</code>
                        </td>
                        <td>{stats.attempts}</td>
                        <td className="stat-success">{stats.success}</td>
                        <td className={stats.failure > 0 ? "stat-failure" : ""}>
                          {stats.failure}
                        </td>
                        <td>{stats.cacheHit}</td>
                        <td>{stats.retries}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {hasRecentFailures && (
              <div className="recent-failures-block">
                <h6>Lỗi thu thập gần đây ({research!.recentFailures!.length})</h6>
                <ul className="recent-failures-list">
                  {research!.recentFailures!.map((item, index) => (
                    <li key={index}>
                      <span className="failure-time">{timeLabel(item.timestamp)}</span>
                      <code>{item.domain}</code>
                      <span className="failure-code">{item.errorCode}</span>
                      <span className="failure-stage">[{item.failureStage}]</span>
                      <span className="failure-msg">{item.errorMessage}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </details>
      )}

      {sources.length > 0 && <div className="list-toolbar">
        <div className="filter-group">
          <span className="filter-label">Bộ sưu tập:</span>
          <div className="filter-tabs" role="group" aria-label="Lọc bộ sưu tập">
            {collections.map((collection) => {
              const count =
                collection === "Tất cả"
                  ? sources.length
                  : sources.filter((s) => s.collection === collection).length;
              return (
                <button
                  key={collection}
                  aria-pressed={filter === collection}
                  className={filter === collection ? "active" : ""}
                  onClick={() => {
                    setFilter(collection);
                    setSelectedId(null);
                  }}
                >
                  <span>{collection}</span>
                  <span className="filter-count">{count}</span>
                </button>
              );
            })}
          </div>
        </div>
        <div className="list-search">
          <Search size={16} />
          <input
            aria-label="Tìm tài liệu"
            placeholder="Tìm trong nguồn…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
      </div>}

      {list.length ? (
        <div className="knowledge-layout">
          <section className="source-list" aria-label="Danh sách tài liệu">
            <div className="source-list-heading">
              <span>{list.length} tài liệu</span>
              <span>Cập nhật</span>
            </div>
            {list.map((source) => (
              <button
                className={
                  "source-row " + (selected?.id === source.id ? "selected" : "")
                }
                aria-pressed={selected?.id === source.id}
                key={source.id}
                onClick={() => {
                  setSelectedId(source.id);
                  requestAnimationFrame(() => {
                    if (window.innerWidth <= 1180) {
                      detailRef.current?.focus({ preventScroll: true });
                      detailRef.current?.scrollIntoView({ block: "start" });
                    }
                  });
                }}
              >
                <span
                  className={
                    source.security?.suspicious
                      ? "source-row-icon warning"
                      : "source-row-icon"
                  }
                >
                  {source.security?.suspicious ? (
                    <Flag size={19} />
                  ) : (
                    <FileText size={19} />
                  )}
                </span>
                <span className="source-row-copy">
                  <strong>{source.title}</strong>
                  <small className="source-row-sub">
                    <span className={getTierBadgeClass(source.trustTier, source.origin)}>
                      {source.origin === "self-authored-fixture"
                        ? "Mẫu"
                        : `Tier ${source.trustTier || "C"}`}
                    </span>
                    {source.duplicateOf && (
                      <span
                        className="source-duplicate-tag"
                        title="Nội dung trùng lặp · Loại khỏi truy xuất"
                      >
                        Trùng lặp
                      </span>
                    )}
                    <span>
                      {source.collection} ·{" "}
                      {source.security?.suspicious
                        ? "Có đoạn cần xem xét"
                        : source.origin === "web"
                          ? source.domain
                          : "Tài liệu mẫu"}
                    </span>
                  </small>
                </span>
                <span className="source-row-date">
                  {dateLabel(source.updatedAt)}
                </span>
                <ArrowUpRight size={15} />
              </button>
            ))}
          </section>
          <aside
            tabIndex={-1}
            ref={detailRef}
            className={
              "knowledge-detail " + (selectedId ? "source-selected" : "")
            }
            aria-label="Chi tiết nguồn"
          >
            {selected ? <SourceDetails source={selected} /> : <p>Chọn một tài liệu để xem nội dung và thông tin nguồn.</p>}
          </aside>
        </div>
      ) : sources.length ? (
        <Empty title="Không tìm thấy tài liệu">
          Đổi bộ lọc hoặc thử từ khóa khác.
        </Empty>
      ) : <Empty title="Tòa soạn chưa có tài liệu" />}
    </>
  );
}
