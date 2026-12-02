import {
  ArrowDownWideNarrow,
  CalendarDays,
  Pencil,
  Plus,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import {
  ArticleTable,
  Empty,
  Modal,
  PageHeading,
  isRunning,
} from "../../components";
import { needsAttention, readyToReview } from "./state";
import { ContentCalendar } from "./ContentCalendar";
import ArticleComposer from "./ArticleComposer";
import type { Article, Brand, Workspace } from "../../types";
import type { Role } from "../../auth";
import { useEffect, useRef, useState, type ReactNode } from "react";
import DateTimeFilter from './DateTimeFilter';

export interface ArticleListState {
  query: string;
  filter: string;
  sort: string;
  mode: string;
  updatedAfter?: string;
  updatedBefore?: string;
}

function BrandOverview({
  brand,
  onEdit,
}: {
  brand: Brand;
  onEdit?: () => void;
}) {
  const fields = [
    ["Giới thiệu", brand.description],
    ["Độc giả mục tiêu", brand.audience],
    ["Giọng văn", brand.voice],
    ["Từ và khẳng định cần tránh", brand.forbidden],
  ].filter(([, value]) => !!value?.trim());

  return (
    <aside className="newsroom-brand-overview" aria-labelledby="newsroom-brand-heading">
      <div className="newsroom-brand-head">
        <h2 id="newsroom-brand-heading">Hồ sơ thương hiệu</h2>
        {onEdit && (
          <button
            type="button"
            className="text-link newsroom-brand-edit"
            onClick={onEdit}
          >
            <Pencil size={12} aria-hidden="true" /> Chỉnh sửa
          </button>
        )}
      </div>
      <strong className="newsroom-brand-name">{brand.name}</strong>
      {brand.tagline?.trim() && <p className="newsroom-brand-tagline">{brand.tagline}</p>}
      {!!fields.length && (
        <dl>
          {fields.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </aside>
  );
}

export default function Articles({
  articles,
  onCreate,
  openArticle,
  state,
  onStateChange,
  onSample,
  role,
  newsroomName,
  brand,
  workspace,
  connected = true,
  onArticleCreated,
  tools,
  aiConfigured,
  openPrompts,
  onOpenSources,
  onOpenCalendar,
  onOpenBrand,
}: {
  articles: Article[];
  onCreate: () => void;
  openArticle: (id: string) => void;
  state: ArticleListState;
  onStateChange: (value: Partial<ArticleListState>) => void;
  onSample: () => void;
  role: Role;
  newsroomName?: string;
  brand?: Brand;
  workspace?: Workspace;
  connected?: boolean;
  onArticleCreated?: (article: Article) => void;
  tools?: ReactNode;
  aiConfigured: boolean;
  openPrompts: () => void;
  onOpenSources?: () => void;
  onOpenCalendar?: () => void;
  onOpenBrand?: () => void;
}) {
  const { query, filter, sort, mode, updatedAfter = '', updatedBefore = '' } = state;
  const filtersRef = useRef<HTMLDetailsElement>(null);
  const scheduleTrigger = useRef<HTMLButtonElement>(null);
  const [scheduleOpen, setScheduleOpen] = useState(false);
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
    ...(role === "owner" ? [{ id: "review", label: "Chờ duyệt", count: articles.filter((a) => a.status === "review").length }] : []),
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
        normalize(`${a.title} ${a.keyword}`).includes(normalize(query)) &&
        (!updatedAfter || new Date(a.updatedAt).getTime() >= new Date(updatedAfter).getTime()) &&
        (!updatedBefore || new Date(a.updatedAt).getTime() <= new Date(updatedBefore).getTime()),
    )
    .sort((a, b) =>
      sort === "oldest"
        ? a.updatedAt.localeCompare(b.updatedAt)
        : b.updatedAt.localeCompare(a.updatedAt),
    );
  const reset = () => onStateChange({ query: "", filter: "all", mode: "all", updatedAfter: '', updatedBefore: '' });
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

  const openCalendar = () => {
    if (onOpenCalendar) onOpenCalendar();
    else setScheduleOpen(true);
  };

  const canCreate = role === "writer" || role === "owner";
  const articleActions = canCreate && (
    <div className="article-list-actions">
      {brand && <button ref={scheduleTrigger} type="button" className="button button-secondary" onClick={openCalendar}>
        <CalendarDays size={16} /> Lập lịch nội dung
      </button>}
      <button type="button" className="button button-primary" onClick={onCreate}>
        <Plus size={16} /> Tạo bài viết
      </button>
    </div>
  );

  const articleList = newsroomName && !articles.length ? (
    canCreate && workspace && onArticleCreated ? (
      <ArticleComposer
        data={workspace}
        connected={connected}
        onCreated={onArticleCreated}
        onOpenSources={onOpenSources ?? (() => {})}
        onOpenQuestions={openPrompts}
      />
    ) : (
      <section className="table-panel newsroom-empty-card">
        <Empty title="Tòa soạn chưa có bài viết">
          Bài viết sẽ xuất hiện khi người viết lưu hoặc gửi bản thảo chờ duyệt.
        </Empty>
      </section>
    )
  ) : (
    <>
      {role !== "admin" && nextArticle && (
        <section className="next-article" aria-label="Bài viết tiếp theo">
          <div>
            <span>{role === "reviewer" ? "Bài cần duyệt" : "Bài cần xử lý"}</span>
            <strong>{nextArticle.title}</strong>
            <small>{getNextArticleReason(nextArticle)}</small>
          </div>
          <button className="button button-secondary" onClick={() => openArticle(nextArticle.id)}>
            {role === "reviewer" ? "Mở để duyệt" : "Mở bài"}
          </button>
        </section>
      )}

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
          {articleActions}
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
              </div>
            </details>
          </div>

          <label className="article-sort"><ArrowDownWideNarrow size={14} /><span className="sr-only">Sắp xếp bài viết</span>
            <select aria-label="Sắp xếp bài viết" value={sort} onChange={e => onStateChange({ sort: e.target.value })}>
              <option value="newest">Cập nhật gần nhất</option><option value="oldest">Lâu chưa cập nhật</option>
            </select>
          </label>
          <span className="article-result-count">
            Hiển thị <strong>{filtered.length}</strong> bài viết
          </span>
        </div>
        <div className="article-date-filters" aria-label="Lọc theo thời điểm cập nhật">
          <DateTimeFilter label="Từ" value={updatedAfter} onChange={value => onStateChange({ updatedAfter: value })} />
          <DateTimeFilter label="Đến" value={updatedBefore} onChange={value => onStateChange({ updatedBefore: value })} />
          {(updatedAfter || updatedBefore) && <button className="text-link" onClick={() => onStateChange({ updatedAfter: '', updatedBefore: '' })}>Xóa khoảng thời gian</button>}
          {updatedAfter && updatedBefore && updatedAfter > updatedBefore && <span role="alert">Thời điểm kết thúc cần sau thời điểm bắt đầu.</span>}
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
              action={
                <>
                  {(role === "writer" || role === "owner") && (
                    <button className="button button-primary" onClick={onCreate}>
                      <Plus size={16} />
                      Tạo bài đầu tiên
                    </button>
                  )}
                  <button className="button button-secondary" onClick={onSample}>
                    Xem ví dụ
                  </button>
                </>
              }
            >
              {(role === "writer" || role === "owner") ? "Bắt đầu với một chủ đề, hoặc xem ví dụ trước khi tạo bài." : "Bài viết sẽ xuất hiện khi người viết tạo bản thảo."}
            </Empty>
          )}
        </section>
      </div>
    </>
  );

  return (
    <>
      <PageHeading title={newsroomName ? `Bài viết · ${newsroomName}` : "Danh sách bài viết"} />
      {tools && <div className="newsroom-tools">{tools}</div>}
      {brand ? (
        <div className="newsroom-articles-layout">
          <div className="newsroom-articles-list">{articleList}</div>
          <BrandOverview brand={brand} onEdit={onOpenBrand} />
        </div>
      ) : articleList}
      {scheduleOpen && brand && canCreate && <Modal
        open
        title="Lập lịch nội dung"
        description="Chọn bộ prompt để lập lịch 4 tuần. Khi bấm bắt đầu, hệ thống tạo từng bài và đưa sang chờ duyệt."
        onOpenChange={setScheduleOpen}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          scheduleTrigger.current?.focus();
        }}
      ><ContentCalendar aiConfigured={aiConfigured} openPrompts={openPrompts} /></Modal>}
    </>
  );
}
