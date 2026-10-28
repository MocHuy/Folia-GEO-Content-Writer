import {
  ArrowDownWideNarrow,
  FileCheck2,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { ArticleTable, Empty, PageHeading, isRunning } from "../components";
import { needsAttention, readyToReview } from "../features/articles/state";
import type { Article } from "../types";
import type { Role } from "../auth";
import { useEffect, useRef } from "react";

export interface ArticleListState {
  query: string;
  filter: string;
  sort: string;
  mode: string;
}
export default function Articles({
  articles,
  onCreate,
  openArticle,
  state,
  onStateChange,
  onSample,
  role,
}: {
  articles: Article[];
  onCreate: () => void;
  openArticle: (id: string) => void;
  state: ArticleListState;
  onStateChange: (value: Partial<ArticleListState>) => void;
  onSample: () => void;
  role: Role;
}) {
  const { query, filter, sort, mode } = state;
  const filtersRef = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const closeOutside = (event: PointerEvent) => {
      if (
        filtersRef.current?.open &&
        !filtersRef.current.contains(event.target as Node)
      )
        filtersRef.current.open = false;
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && filtersRef.current?.open) {
        filtersRef.current.open = false;
        filtersRef.current.querySelector("summary")?.focus();
      }
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, []);
  const changeFilter = (value: Partial<ArticleListState>) => {
    onStateChange(value);
    if (filtersRef.current) {
      filtersRef.current.open = false;
      filtersRef.current.querySelector("summary")?.focus();
    }
  };
  const normalize = (v: string) =>
    v
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[đĐ]/g, "d")
      .toLowerCase();
  const filters = role === "reviewer" ? [
    { id: "review", label: "Chờ duyệt", count: articles.filter((a) => a.status === "review").length },
    { id: "ready", label: "Đủ điều kiện", count: articles.filter(readyToReview).length },
    { id: "rejected", label: "Đã trả sửa", count: articles.filter((a) => a.status === "rejected").length },
    { id: "published", label: "Đã duyệt local", count: articles.filter((a) => a.status === "published").length },
    { id: "all", label: "Tất cả", count: articles.length },
  ] : [
    { id: "all", label: "Tất cả", count: articles.length },
    {
      id: "attention",
      label: "Cần xử lý",
      count: articles.filter(needsAttention).length,
    },
    {
      id: "ready",
      label: "Sẵn sàng duyệt",
      count: articles.filter(readyToReview).length,
    },
    {
      id: "running",
      label: "Đang xử lý",
      count: articles.filter((a) => isRunning(a.status)).length,
    },
  ];
  const filtered = articles
    .filter(
      (a) =>
        (filter === "all" ||
          (filter === "attention"
            ? needsAttention(a)
            : filter === "ready"
              ? readyToReview(a)
              : filter === "running"
                ? isRunning(a.status)
                : a.status === filter)) &&
        (mode === "all" ||
          (mode === "ai" ? a.engine === "ai" : a.engine !== "ai")) &&
        normalize(`${a.title} ${a.keyword}`).includes(normalize(query)),
    )
    .sort((a, b) =>
      sort === "oldest"
        ? a.updatedAt.localeCompare(b.updatedAt)
        : b.updatedAt.localeCompare(a.updatedAt),
    );
  const reset = () => onStateChange({ query: "", filter: "all", mode: "all" });
  const nextArticle =
    role === "reviewer" ? articles.find((a) => a.status === "review") :
    articles.find(needsAttention) || articles.find(readyToReview);

  const getNextArticleReason = (art?: Article) => {
    if (!art) return "Tham khảo quy trình đọc và đối chiếu báo cáo";
    if (art.status === "failed") return `Lỗi xử lý: ${art.lastError || "Gián đoạn ở bước chạy"}`;
    if (art.status === "rejected") return "Được yêu cầu sửa đổi nội dung";
    if (art.status === "published" && !art.approvalCurrent) return "Cần kiểm tra lại do hồ sơ/nguồn thay đổi";
    const unresolved = art.claims.filter(c => !c.checked || c.verdict !== "supported").length;
    if (unresolved > 0) return `${unresolved} câu cần đối chiếu bằng chứng`;
    if (readyToReview(art)) return "Bản thảo đã kiểm tra đủ điều kiện, sẵn sàng duyệt";
    return "Cần xem lại báo cáo kiểm chứng";
  };

  return (
    <>
      <PageHeading title="Danh sách bài viết" />
      {role !== "admin" && <div className="article-workflow-note" role="region" aria-label="Bài viết cần chú ý tiếp theo">
        <FileCheck2
          className="article-workflow-icon"
          size={16}
          strokeWidth={1.5}
          aria-hidden="true"
        />
        <div className="article-workflow-copy">
          <span className="workflow-status-badge">
            {nextArticle
              ? needsAttention(nextArticle)
                ? "Cần xem"
                : "Chờ duyệt"
              : "Bài mẫu"}
          </span>
          <strong className="workflow-article-title">
            {nextArticle?.title || "Cách đọc báo cáo kiểm chứng"}
          </strong>
          <span className="workflow-reason">
            — {getNextArticleReason(nextArticle)}
          </span>
        </div>
        <button
          className="workflow-shortcut-action"
          onClick={() =>
            nextArticle ? openArticle(nextArticle.id) : onSample()
          }
        >
          {nextArticle ? "Mở bài" : "Xem ví dụ"}{" "}
          <span aria-hidden="true">→</span>
        </button>
      </div>}

      <div className="article-library">
        {/* Row 1: Primary Toolbar (Filter Tabs on Left + Create Button on Right) */}
        <div className="list-toolbar">
          <div
            className="filter-tabs"
            role="group"
            aria-label="Lọc nhanh trạng thái"
          >
            {filters.map((item) => (
              <button
                key={item.id}
                onClick={() => onStateChange({ filter: item.id })}
                className={filter === item.id ? "active" : ""}
                aria-pressed={filter === item.id}
              >
                {item.label}
                <span className="filter-count">{item.count}</span>
              </button>
            ))}
          </div>
          {role === "writer" && <button className="button button-primary" onClick={onCreate}>
            <Plus size={16} />
            Tạo bài viết
          </button>}
        </div>

        {/* Row 2: Secondary Toolbar (Search + Advanced Filters + Result Count) */}
        <div className="list-subtoolbar">
          <div className="list-search-wrapper">
            <div className="list-search">
              <Search size={15} />
              <input
                aria-label="Tìm bài viết"
                placeholder="Tìm tên bài hoặc từ khóa…"
                value={query}
                onChange={(e) => onStateChange({ query: e.target.value })}
              />
              {query && (
                <button
                  type="button"
                  className="search-clear-btn"
                  onClick={() => onStateChange({ query: "" })}
                  aria-label="Xóa tìm kiếm"
                >
                  <X size={13} />
                </button>
              )}
            </div>
            <details ref={filtersRef} className="article-filter-disclosure">
              <summary>
                <SlidersHorizontal size={14} /> Bộ lọc nâng cao
              </summary>
              <div className="list-advanced-filters">
                <label>
                  Trạng thái
                  <select
                    aria-label="Lọc tất cả trạng thái"
                    value={filter}
                    onChange={(e) => changeFilter({ filter: e.target.value })}
                  >
                    <option value="all">Tất cả</option>
                    <option value="attention">Cần xử lý</option>
                    <option value="ready">Sẵn sàng duyệt</option>
                    <option value="running">Đang xử lý</option>
                    <option value="draft">Chưa chạy</option>
                    <option value="review">Tất cả bài chờ duyệt</option>
                    <option value="published">Đã đăng thử nghiệm</option>
                    <option value="rejected">Được yêu cầu sửa</option>
                    <option value="failed">Lỗi xử lý</option>
                  </select>
                </label>
                <label>
                  Chế độ
                  <select
                    aria-label="Lọc chế độ"
                    value={mode}
                    onChange={(e) => changeFilter({ mode: e.target.value })}
                  >
                    <option value="all">Tất cả chế độ</option>
                    <option value="demo">Dữ liệu mẫu</option>
                    <option value="ai">Nội dung AI</option>
                  </select>
                </label>
                <label>
                  <ArrowDownWideNarrow size={14} />
                  <select
                    aria-label="Sắp xếp bài viết"
                    value={sort}
                    onChange={(e) => changeFilter({ sort: e.target.value })}
                  >
                    <option value="newest">Cập nhật gần nhất</option>
                    <option value="oldest">Lâu chưa cập nhật</option>
                  </select>
                </label>
              </div>
            </details>
          </div>

          <span className="article-result-count">
            Hiển thị <strong>{filtered.length}</strong> bài viết
          </span>
        </div>
        <section className="table-panel article-list-panel">
          {filtered.length ? (
            <ArticleTable articles={filtered} openArticle={openArticle} />
          ) : articles.length ? (
            <Empty
              title="Không tìm thấy bài phù hợp"
              action={
                <button className="button button-secondary" onClick={reset}>
                  <X size={14} />
                  Xóa tìm kiếm và bộ lọc
                </button>
              }
            >
              Thử từ khóa khác hoặc bỏ bớt điều kiện lọc.
            </Empty>
          ) : (
            <Empty
              title="Chưa có bài viết"
              action={role === "writer" ?
                <button className="button button-primary" onClick={onCreate}>
                  <Plus size={16} />
                  Tạo bài đầu tiên
                </button> : undefined
              }
            >
              {role === "writer" ? "Bắt đầu với một chủ đề, hoặc xem ví dụ trước khi tạo bài." : "Bài viết sẽ xuất hiện khi người viết tạo bản thảo."}
            </Empty>
          )}
        </section>
      </div>
    </>
  );
}
