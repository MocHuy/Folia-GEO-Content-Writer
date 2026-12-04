import WebsiteCollection from "../features/research/WebsiteCollection";
import { useRef, useState } from "react";
import { ArrowUpRight, FileText, Flag, Search, X } from "lucide-react";
import { Empty, Modal, dateLabel } from "../components";
import SourceDetails from "../SourceDetails";
import ResearchPanel from "../features/research/ResearchPanel";
import AttachSource from "../features/research/AttachSource";
import SourceManager from "../features/research/SourceManager";
import type { Source, ResearchStatus } from "../types";
import { api, post, currentNewsroomId } from "../api";

export default function Knowledge(props: { sources: Source[]; research?: ResearchStatus | null; refresh: () => Promise<void>; readOnly?: boolean; canEditPolicy?: boolean }) {
  return <SourceManager readOnly={props.readOnly} canEditPolicy={props.canEditPolicy} refresh={props.refresh}
    sharedContent={<SharedKnowledge {...props} />} />;
}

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

function SharedKnowledge({
  sources: allSources,
  research,
  refresh,
  readOnly = false,
}: {
  sources: Source[];
  research?: ResearchStatus | null;
  refresh: () => Promise<void>;
  readOnly?: boolean;
  canEditPolicy?: boolean;
}) {
  const sources = allSources.filter((source) => source.origin === "web" || source.origin === "brand-profile");
  const [filter, setFilter] = useState("Tất cả");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState("");
  const [deleting, setDeleting] = useState<Source | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [deletingSnapshot, setDeletingSnapshot] = useState<{ sourceId: string; title: string; snapshotId: string; version: number } | null>(null);
  const [snapshotBusy, setSnapshotBusy] = useState(false);
  const [snapshotError, setSnapshotError] = useState("");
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
  const tierACount = webSources.filter((s) => s.trustTier === "A").length;
  const tierBCount = webSources.filter((s) => s.trustTier === "B").length;
  const tierCCount = webSources.filter(
    (s) => s.trustTier === "C" || !s.trustTier,
  ).length;
  const duplicateCount = sources.filter((s) => Boolean(s.duplicateOf)).length;

  return (
    <>
      <Modal open={!!deletingSnapshot} onOpenChange={open => { if (!open && !snapshotBusy) setDeletingSnapshot(null); }} title="Xóa phiên bản snapshot?"
        description={`Xóa phiên bản v${deletingSnapshot?.version} của “${deletingSnapshot?.title ?? ""}” khỏi lịch sử kho tri thức?`}>
        <p>Bản lưu đối chiếu vẫn được giữ cho các bài viết cũ. Nội dung phiên bản hiện tại không thay đổi.</p>
        {snapshotError && <p role="alert" className="error-inline">{snapshotError}</p>}
        <div className="knowledge-delete-actions">
          <button type="button" className="button button-secondary" disabled={snapshotBusy} onClick={() => setDeletingSnapshot(null)}>Hủy</button>
          <button type="button" className="button button-primary" disabled={snapshotBusy} onClick={async () => {
            if (!deletingSnapshot) return;
            setSnapshotBusy(true); setSnapshotError("");
            try {
              await api(`/sources/${encodeURIComponent(deletingSnapshot.sourceId)}/snapshots/${encodeURIComponent(deletingSnapshot.snapshotId)}`, { method: "DELETE" });
              setDeletingSnapshot(null); setSnapshotBusy(false);
              try { await refresh(); } catch { setRefreshError("Đã xóa phiên bản. Chưa tải lại được danh sách; hãy tải lại trang."); }
            } catch (error) { setSnapshotError((error as Error).message); }
            finally { setSnapshotBusy(false); }
          }}>{snapshotBusy ? "Đang xóa…" : "Xóa phiên bản"}</button>
        </div>
      </Modal>
      <Modal open={!!deleting} onOpenChange={open => { if (!open && !deleteBusy) setDeleting(null); }} title="Xóa tài liệu?" description={`Bạn có chắc chắn muốn xóa “${deleting?.title ?? ''}” khỏi kho tri thức?`}>
        <p>Tài liệu sẽ được gỡ khỏi kho dùng cho truy xuất. Bản lưu đối chiếu của các phiên bản cũ vẫn được giữ.</p>
        {deleteError && <p role="alert" className="error-inline">{deleteError}</p>}
        <div className="knowledge-delete-actions">
          <button className="button button-secondary" disabled={deleteBusy} onClick={() => setDeleting(null)}>Hủy</button>
          <button className="button button-primary" disabled={deleteBusy} onClick={async () => {
            if (!deleting) return;
            setDeleteBusy(true); setDeleteError("");
            try { await api(`/sources/${encodeURIComponent(deleting.id)}`, { method: "DELETE" }); setSelectedId(null); await refresh(); setDeleting(null); }
            catch (error) { setDeleteError((error as Error).message); }
            finally { setDeleteBusy(false); }
          }}>{deleteBusy ? "Đang xóa…" : "Xóa tài liệu"}</button>
        </div>
      </Modal>
      {!readOnly && <WebsiteCollection refresh={refresh} />}
      {!readOnly && <AttachSource refresh={refresh} />}
      {!readOnly && (
        <ResearchPanel
          status={research}
          refresh={refresh}
          onCollected={(source) => {
            setFilter(source.collection);
            setQuery("");
            setSelectedId(source.id);
          }}
        />
      )}

      <div className="knowledge-notice">
        <span className="outlined-label">KHO TRI THỨC</span>
        <p>
          Tòa soạn: {currentNewsroomId()} · {webSources.length} nguồn web (
          {tierACount} Tier A · {tierBCount} Tier B · {tierCCount} Tier C
          {duplicateCount > 0 ? ` · ${duplicateCount} trùng lặp` : ""}) · Nguồn
          được thành viên chọn lưu hoặc UC-02 thu thập, dùng chung trong tòa
          soạn. Kho nguồn eval được quản lý riêng ở phần đánh giá.
          {sources.some((source) => source.origin === "brand-profile") && " Hồ sơ thương hiệu nội bộ được đồng bộ để cá nhân hóa bài viết."}
        </p>
      </div>

      {sources.length > 0 && (
        <div className="list-toolbar">
          <div className="filter-group">
            <span className="filter-label">Bộ sưu tập:</span>
            <div
              className="filter-tabs"
              role="group"
              aria-label="Lọc bộ sưu tập"
            >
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
        </div>
      )}

      {list.length ? (
        <div className="knowledge-layout">
          <section className="source-list" aria-label="Danh sách tài liệu">
            <div className="source-list-heading">
              <span>{list.length} tài liệu</span>
              <span>Cập nhật</span>
            </div>
            {list.map((source) => (
              <div className="source-list-item" key={source.id}>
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
                    <span
                      className={getTierBadgeClass(
                        source.trustTier,
                        source.origin,
                      )}
                    >
                      {source.origin === "self-authored-fixture"
                        ? "Mẫu"
                        : source.origin === "brand-profile" ? "Nội bộ"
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
                          : source.origin === "brand-profile" ? "Hồ sơ thương hiệu" : "Tài liệu mẫu"}
                    </span>
                  </small>
                </span>
                <span className="source-row-date">
                  {dateLabel(source.updatedAt)}
                </span>
                <ArrowUpRight size={15} />
              </button>
              {!readOnly && source.origin === "web" && <button className="icon-button source-delete" aria-label={`Xóa tài liệu ${source.title}`} title="Xóa tài liệu" onClick={() => { setDeleting(source); setDeleteError(""); }}><X size={16} /></button>}
              </div>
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
            {selected ? (
              <>
                {!readOnly && selected.originalUrl && (
                  <button
                    className="button button-secondary"
                    disabled={refreshing}
                    onClick={async () => {
                      setRefreshing(true);
                      setRefreshError("");
                      try {
                        await post("/research/fetch", {
                          url: selected.originalUrl,
                          refresh: true,
                        });
                        await refresh();
                      } catch (error) {
                        setRefreshError((error as Error).message);
                      } finally {
                        setRefreshing(false);
                      }
                    }}
                  >
                    {refreshing
                      ? "Đang đọc lại trang…"
                      : "Crawl lại nội dung mới nhất"}
                  </button>
                )}
                {refreshError && (
                  <p role="alert" className="error-inline">
                    {refreshError}
                  </p>
                )}
                <SourceDetails source={selected} onDeleteSnapshot={!readOnly && selected.origin === "web" ? (snapshotId, version) => {
                  setSnapshotError(""); setDeletingSnapshot({ sourceId: selected.id, title: selected.title, snapshotId, version });
                } : undefined} />
              </>
            ) : (
              <p>Chọn một tài liệu để xem nội dung và thông tin nguồn.</p>
            )}
          </aside>
        </div>
      ) : sources.length ? (
        <Empty title="Không tìm thấy tài liệu">
          Đổi bộ lọc hoặc thử từ khóa khác.
        </Empty>
      ) : (
        <Empty title="Tòa soạn chưa có tài liệu" />
      )}
    </>
  );
}
