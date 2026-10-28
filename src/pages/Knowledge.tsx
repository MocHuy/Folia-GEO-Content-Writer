import { useRef, useState } from "react";
import { ArrowUpRight, FileText, Flag, Search } from "lucide-react";
import { Empty, PageHeading, dateLabel } from "../components";
import SourceDetails from "../SourceDetails";
import ResearchPanel from "../features/research/ResearchPanel";
import type { Source, ResearchStatus } from "../types";
export default function Knowledge({ sources, research, refresh, readOnly = false }: { sources: Source[]; research?: ResearchStatus | null; refresh: () => Promise<void>; readOnly?: boolean }) {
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
  const selected = list.find((source) => source.id === selectedId) || list[0];
  return (
    <>
      <PageHeading title="Nguồn tài liệu" />
      {!readOnly && <ResearchPanel status={research} refresh={refresh} onCollected={source => {
        setFilter("Web"); setQuery(""); setSelectedId(source.id);
      }} />}
      <div className="knowledge-notice">
        <span className="outlined-label">KHO NGUỒN</span>
        <p>
          {sources.filter(s => s.origin === "web").length} nguồn web · {sources.filter(s => s.origin === "self-authored-fixture").length} tài liệu mẫu. Bài AI chỉ nghiên cứu từ nguồn web; dữ liệu mẫu dành cho luồng demo.
        </p>
      </div>
      <div className="list-toolbar">
        <div className="filter-tabs" role="group" aria-label="Lọc bộ sưu tập">
          {collections.map((collection) => (
            <button
              key={collection}
              aria-pressed={filter === collection}
              className={filter === collection ? "active" : ""}
              onClick={() => {
                setFilter(collection);
                setSelectedId(null);
              }}
            >
              {collection}
            </button>
          ))}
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
      </div>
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
                  <small>
                    {source.collection} ·{" "}
                    {source.security?.suspicious
                      ? "Có đoạn cần xem xét"
                      : source.origin === "web" ? source.domain : "Tài liệu mẫu"}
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
            {selected && <SourceDetails source={selected} />}
          </aside>
        </div>
      ) : (
        <Empty title="Không tìm thấy tài liệu">
          Đổi bộ lọc hoặc thử từ khóa khác.
        </Empty>
      )}
    </>
  );
}
