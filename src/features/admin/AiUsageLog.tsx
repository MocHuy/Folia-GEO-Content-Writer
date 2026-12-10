import { useEffect, useState } from "react";
import { ArrowLeft, Search } from "lucide-react";
import { api } from "../../api";
import { PageHeading } from "../../components";
import { UsageCallTable } from "./UsageCallTable";
import { UsageRangePicker, UsageRefresh } from "./UsageControls";
import { statusLabels, usageNumber, type CallsPage, type LogStatus, type RangeProps } from "./usageFormat";

const statuses = ["all", "success", "error", "blocked"] as const;

function LogResults({ path, onLoading }: { path: string; onLoading: (loading: boolean) => void }) {
  const [page, setPage] = useState<CallsPage>();
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    onLoading(true);
    api<CallsPage>(cursor ? `${path}&before=${encodeURIComponent(cursor)}` : path, { signal: controller.signal })
      .then((next) => {
        if (controller.signal.aborted) return;
        setPage((current) => cursor && current ? { calls: [...current.calls, ...next.calls], nextCursor: next.nextCursor } : next);
      })
      .catch((cause: Error) => { if (!controller.signal.aborted) setError(cause.message); })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
          onLoading(false);
        }
      });
    return () => controller.abort();
  }, [path, cursor, onLoading]);

  return <>
    <p className="admin-usage-note admin-usage-log-count" role="status">{loading ? "Đang tải nhật ký…" : page
      ? `Đang hiển thị ${usageNumber(page.calls.length)} lượt` : ""}</p>
    {error && <p className="error-inline" role="alert">{error}</p>}
    {page && (page.calls.length ? <UsageCallTable calls={page.calls} />
      : <p className="admin-usage-empty">Không có lượt gọi khớp bộ lọc.</p>)}
    {page?.nextCursor && !error && <div className="admin-usage-more">
      <button type="button" className="button button-secondary" disabled={loading} onClick={() => {
        setLoading(true);
        setCursor(page.nextCursor);
      }}>Xem thêm</button>
    </div>}
  </>;
}

export function AiUsageLog({ range, onRange }: RangeProps) {
  const [status, setStatus] = useState<LogStatus>("all");
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const tz = String(-new Date().getTimezoneOffset());
  const path = `/admin/usage/calls?${new URLSearchParams({ range, status, q: query, tz })}`;

  return <section className="admin-usage admin-usage-log" aria-label="Nhật ký lượt gọi">
    <PageHeading title="Nhật ký lượt gọi" />
    <div className="admin-usage-toolbar">
      <a className="button button-secondary" href="#admin/usage"><ArrowLeft size={15} aria-hidden="true" /> Tổng quan</a>
      <UsageRangePicker range={range} onRange={onRange} />
      <UsageRefresh loading={loading} onRefresh={() => { setLoading(true); setRevision((value) => value + 1); }} />
    </div>
    <section className="admin-usage-panel" aria-label="Bảng nhật ký">
      <div className="admin-usage-log-filters">
        <form role="search" onSubmit={(event) => { event.preventDefault(); setQuery(draft.trim()); }}>
          <label className="admin-usage-search"><Search size={16} aria-hidden="true" />
            <input type="search" aria-label="Tìm tác vụ, model hoặc mã lỗi" placeholder="Tìm tác vụ, model, mã lỗi…"
              maxLength={100} value={draft} onChange={(event) => {
                setDraft(event.target.value);
                if (!event.target.value.trim()) setQuery("");
              }} />
          </label>
          <button type="submit" className="button button-secondary">Tìm</button>
        </form>
        <label className="admin-usage-status-filter">Trạng thái
          <select value={status} onChange={(event) => setStatus(event.target.value as LogStatus)}>
            {statuses.map((item) => <option key={item} value={item}>{item === "all" ? "Tất cả" : statusLabels[item]}</option>)}
          </select>
        </label>
      </div>
      <LogResults key={`${path}:${revision}`} path={path} onLoading={setLoading} />
    </section>
  </section>;
}
