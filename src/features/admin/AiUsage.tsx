import { useId } from "react";
import { PageHeading } from "../../components";
import { useAdminData } from "./useAdminData";
import { UsageChart, type ChartPoint } from "./UsageChart";
import { UsageCallTable } from "./UsageCallTable";
import { UsageRangePicker, UsageRefresh } from "./UsageControls";
import {
  bucketLabel, bucketMoment, compactNumber, errorRate, fullMoment, usageNumber,
  type Counts, type RangeProps, type UsageReport,
} from "./usageFormat";

const empty = "Chưa ghi nhận lượt gọi model trong khoảng này.";
const logHref = "#admin/usage/nhat-ky";

function Summary({ stats }: { stats: Counts }) {
  const items = [
    { label: "Requests", value: usageNumber(stats.requests),
      note: <>Gồm thử lại{stats.blocked > 0 && <><br />{usageNumber(stats.blocked)} lượt chưa gửi</>}</> },
    { label: "Token", value: compactNumber(stats.totalTokens), exact: usageNumber(stats.totalTokens),
      note: <>Input token: {usageNumber(stats.inputTokens)}, Output token: {usageNumber(stats.outputTokens)}</> },
    { label: "Tỉ lệ lỗi", value: errorRate(stats), note: `${usageNumber(stats.errors)} lượt lỗi trong số lượt đã gửi`, alert: stats.errors > 0 },
  ];
  return <dl className="admin-usage-summary">
    {items.map((item) => <div key={item.label}>
      <dt>{item.label}</dt><dd title={item.exact} className={item.alert ? "usage-error" : undefined}>{item.value}</dd>
      <dd className="admin-usage-kpi-note">{item.note}</dd>
    </div>)}
  </dl>;
}

type Group = { id: string; label: string; counts: Counts };
function Breakdown({ title, rows }: { title: string; rows: Group[] }) {
  const id = useId();
  const max = Math.max(1, ...rows.map((row) => row.counts.requests));
  return <section className="admin-usage-panel" aria-labelledby={id}>
    <h2 id={id}>{title}</h2>
    {!rows.length ? <p className="admin-usage-empty">{empty}</p> : <table className="admin-usage-data-table admin-usage-breakdown">
      <thead><tr><th scope="col">Nhóm</th><th scope="col" className="usage-numeric">Requests</th><th scope="col" className="usage-numeric">Token</th></tr></thead>
      <tbody>{rows.map(({ id, label, counts }) => <tr key={id}>
        <th scope="row">{label}{counts.blocked > 0 && <small>{usageNumber(counts.blocked)} lượt chưa gửi</small>}</th>
        <td className="usage-numeric">
          <meter min={0} max={max} value={counts.requests} aria-hidden="true" />{usageNumber(counts.requests)}
          <small>{usageNumber(counts.errors)} lượt lỗi</small>
        </td>
        <td className={`usage-numeric${counts.totalTokens === null ? " usage-muted" : ""}`}>
          {usageNumber(counts.totalTokens)}
        </td>
      </tr>)}</tbody>
    </table>}
  </section>;
}

function Trends({ report }: { report: UsageReport }) {
  const hourly = report.bucketHours === 1;
  const period = hourly ? "giờ" : "ngày";
  // The first bucket can be partial in a rolling window. Keep its data, but show only the requested number of ticks.
  const tickCount = hourly ? 24 : report.range === "7d" ? 7 : report.byTime.length;
  const point = (at: string, index: number) => ({
    label: index < report.byTime.length - tickCount ? undefined : bucketLabel(at, hourly),
    detail: bucketMoment(at, hourly),
  });
  const requests: ChartPoint[] = report.byTime.map((row, index) => ({ ...point(row.at, index), value: row.requests }));
  const tokens: ChartPoint[] = report.byTime.map((row, index) => ({
    ...point(row.at, index), value: !row.requests && report.summary.totalTokens !== null ? 0 : row.totalTokens,
    hint: row.missingUsage ? `${usageNumber(row.missingUsage)} lượt thiếu số liệu token` : undefined,
  }));
  const hours: ChartPoint[] = report.byHourOfDay.map((row) => {
    const label = `${String(row.hour).padStart(2, "0")}:00`;
    return { label, detail: label, value: row.requests };
  });
  const missing = report.summary.missingUsage;
  const tokenNote = missing > 0 ? `${usageNumber(missing)} lượt thiếu số liệu token. Biểu đồ chỉ tính phần nhà cung cấp đã báo.` : undefined;
  const models = report.byModel;
  const axis = hourly ? "hours" : report.range === "7d" ? "week" : "month";
  const requestEmpty = requests.some((point) => point.value) ? undefined : empty;
  const tokenEmpty = tokens.every((point) => point.value === null) ? requestEmpty ?? "Chưa có số liệu token." : undefined;
  return <div className="admin-usage-grid">
    <UsageChart title={`Requests theo ${period}`} metric="Requests" points={requests} axis={axis} empty={requestEmpty} />
    <UsageChart title={`Token theo ${period}`} metric="Token" points={tokens} axis={axis} empty={tokenEmpty} note={tokenNote} />
    {!hourly && <UsageChart title="Phân bố theo giờ trong ngày" metric="Requests" points={hours} axis="hours" empty={report.summary.requests ? undefined : empty} />}
    <Breakdown title="Theo tác vụ" rows={report.byOperation.map((row) => ({ id: row.operation, label: row.operation, counts: row }))} />
    {models.length > 1 && <Breakdown title="Theo model" rows={models.map((row) => ({
      id: JSON.stringify([row.provider, row.model]), label: `${row.model} (${row.provider})`, counts: row,
    }))} />}
  </div>;
}

type EndpointMetric = {
  route: string;
  requests: number;
  errors: number;
  notModified304: number;
  rateLimited429: number;
  avgMs: number;
  p50Ms: number;
  p95Ms: number;
  maxMs: number;
  totalKb: number;
  avgKb: number;
};

type SystemMetricsSnapshot = {
  uptimeSeconds: number;
  cpu: {
    cores: number;
    processCpuPct: number;
    processSingleCorePct?: number;
    hostCpuPct: number | null;
    loadAvg: { m1: number; m5: number; m15: number } | null;
  };
  memory: {
    processRssMb: number;
    totalMb?: number;
    usedMb?: number;
    usedPct?: number;
  };
  disk: {
    totalGb?: number;
    freeGb?: number;
    usedPct?: number;
  };
  http: {
    totalRequests: number;
    totalErrors: number;
    errorRatePct: number;
    totalMb: number;
    topEndpoints: EndpointMetric[];
  };
  pgPool: {
    poolCount?: number;
    maxSize?: number;
    created?: number;
    active?: number;
    idle?: number;
    waiters?: number;
    avgWaitMs?: number;
    avgCheckoutMs?: number;
  };
  aiQueue: {
    queued?: number;
    running?: number;
    maxConcurrent?: number;
    maxPerUser?: number;
  };
  rateLimit: {
    enabled?: boolean;
    blockedTotal?: number;
    apiRpm?: number;
    aiRpm?: number;
  };
  embeddingCache: {
    provider?: string;
    hits?: number;
    misses?: number;
    queryEntries?: number;
    passageEntries?: number;
  };
};

function formatUptime(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3600);
  const mins = Math.floor((total % 3600) / 60);
  if (hours > 0) return `${hours} giờ ${mins} phút`;
  return `${mins} phút`;
}

function SystemMetricsPanel({ metrics }: { metrics: SystemMetricsSnapshot }) {
  const hostCpu = metrics.cpu.hostCpuPct !== null && metrics.cpu.hostCpuPct !== undefined
    ? `${metrics.cpu.hostCpuPct.toFixed(1)}%`
    : "Chưa có";
  const loadNote = metrics.cpu.loadAvg
    ? `Load: ${metrics.cpu.loadAvg.m1}, ${metrics.cpu.loadAvg.m5}, ${metrics.cpu.loadAvg.m15} (${metrics.cpu.cores} vCPU)`
    : `${metrics.cpu.cores} vCPU`;
  const memValue = metrics.memory.usedPct !== undefined
    ? `${metrics.memory.usedPct.toFixed(1)}%`
    : `${metrics.memory.processRssMb.toFixed(0)} MB`;
  const memNote = metrics.memory.totalMb
    ? `Tiến trình ${metrics.memory.processRssMb.toFixed(0)} MB, máy chủ ${metrics.memory.usedMb?.toFixed(0) ?? 0}/${metrics.memory.totalMb.toFixed(0)} MB`
    : `RSS tiến trình: ${metrics.memory.processRssMb.toFixed(0)} MB`;
  const poolActive = metrics.pgPool.active ?? 0;
  const poolCreated = metrics.pgPool.created ?? 0;
  const poolMax = metrics.pgPool.maxSize ?? 10;
  const aiRunning = metrics.aiQueue.running ?? 0;
  const aiQueued = metrics.aiQueue.queued ?? 0;
  const aiMax = metrics.aiQueue.maxConcurrent ?? 4;
  const embHits = metrics.embeddingCache.hits ?? 0;
  const embTotal = embHits + (metrics.embeddingCache.misses ?? 0);
  const embHitRate = embTotal > 0 ? `${Math.round((embHits / embTotal) * 100)}%` : "Chưa có";

  const cards = [
    {
      label: "CPU máy chủ",
      value: hostCpu,
      note: `Tiến trình backend: ${metrics.cpu.processCpuPct.toFixed(1)}%. ${loadNote}`,
      alert: (metrics.cpu.hostCpuPct ?? 0) >= 80,
    },
    {
      label: "Bộ nhớ và ổ đĩa",
      value: memValue,
      note: `${memNote}${metrics.disk.freeGb !== undefined ? `. Ổ đĩa trống: ${metrics.disk.freeGb.toFixed(1)} GB` : ""}`,
      alert: (metrics.memory.usedPct ?? 0) >= 85,
    },
    {
      label: "Kết nối PostgreSQL và hàng đợi AI",
      value: `${poolActive}/${poolMax} kết nối`,
      note: `Đã mở ${poolCreated}, chờ ${metrics.pgPool.waiters ?? 0}. AI chạy ${aiRunning}/${aiMax}, đang chờ ${aiQueued}.`,
      alert: (metrics.pgPool.waiters ?? 0) > 0,
    },
    {
      label: "Lưu lượng API và cache",
      value: `${usageNumber(metrics.http.totalRequests)} req`,
      note: `Tổng ${metrics.http.totalMb.toFixed(2)} MB, lỗi ${metrics.http.errorRatePct.toFixed(2)}%, giới hạn tốc độ chặn ${metrics.rateLimit.blockedTotal ?? 0}. Embedding (${metrics.embeddingCache.provider ?? "mock"}): cache hit ${embHitRate}.`,
      alert: metrics.http.errorRatePct >= 1,
    },
  ];

  const topRoutes = metrics.http.topEndpoints.slice(0, 8);

  return <section className="admin-usage-panel admin-usage-recent" aria-label="Tài nguyên máy chủ và hiệu năng">
    <h2>Tài nguyên máy chủ và hiệu năng (hoạt động {formatUptime(metrics.uptimeSeconds)})</h2>
    <dl className="admin-usage-summary">
      {cards.map((item) => <div key={item.label}>
        <dt>{item.label}</dt>
        <dd className={item.alert ? "usage-error" : undefined}>{item.value}</dd>
        <dd className="admin-usage-kpi-note">{item.note}</dd>
      </div>)}
    </dl>
    {topRoutes.length > 0 && <table className="admin-usage-data-table">
      <thead>
        <tr>
          <th scope="col">Endpoint</th>
          <th scope="col" className="usage-numeric">Lượt gọi</th>
          <th scope="col" className="usage-numeric">p95 (ms)</th>
          <th scope="col" className="usage-numeric">TB (KB)</th>
          <th scope="col" className="usage-numeric">304</th>
          <th scope="col" className="usage-numeric">Lỗi</th>
        </tr>
      </thead>
      <tbody>
        {topRoutes.map((row) => <tr key={row.route}>
          <th scope="row"><code>{row.route}</code></th>
          <td className="usage-numeric">{usageNumber(row.requests)}</td>
          <td className="usage-numeric">{row.p95Ms.toFixed(1)}</td>
          <td className="usage-numeric">{row.avgKb.toFixed(1)}</td>
          <td className="usage-numeric">{usageNumber(row.notModified304)}</td>
          <td className={`usage-numeric${row.errors > 0 ? " usage-error" : ""}`}>{usageNumber(row.errors)}</td>
        </tr>)}
      </tbody>
    </table>}
  </section>;
}

export function AiUsage({ range, onRange }: RangeProps) {
  const offset = -new Date().getTimezoneOffset();
  const { data, error, loading, refresh } = useAdminData<UsageReport>(`/admin/usage?range=${range}&tz=${offset}`);
  const { data: sysMetrics, refresh: refreshMetrics } = useAdminData<SystemMetricsSnapshot>("/admin/system-metrics");
  const report = data?.range === range && !error ? data : undefined;
  const singleModel = report?.byModel.length === 1 ? report.byModel[0] : undefined;
  const timezone = `UTC${offset >= 0 ? "+" : "-"}${String(Math.floor(Math.abs(offset) / 60)).padStart(2, "0")}:${String(Math.abs(offset) % 60).padStart(2, "0")}`;
  const handleRefresh = () => {
    refresh();
    refreshMetrics();
  };
  return <section className="admin-usage" aria-label="Sử dụng AI">
    <PageHeading title="Sử dụng AI" />
    <div className="admin-usage-toolbar">
      <UsageRangePicker range={range} onRange={onRange} />
      <span className="admin-usage-note" role="status">{loading || (!report && !error) ? "Đang tải thống kê…" : report &&
        <>Cập nhật lúc <time dateTime={report.toAt}>{fullMoment(report.toAt)}</time></>}</span>
      <a className="button button-primary" href={logHref}>Nhật ký lượt gọi</a>
      <UsageRefresh loading={loading} onRefresh={handleRefresh} />
    </div>
    {error && <p className="error-inline" role="alert">{error}</p>}
    {report && <>
      <Summary stats={report.summary} />
      <div className="admin-usage-context">
        <span>Giờ thống kê: {timezone}</span>
        {singleModel && <span>Model: {singleModel.model} ({singleModel.provider})</span>}
      </div>
      <Trends report={report} />
      <section className="admin-usage-panel admin-usage-recent" aria-label="Lượt gọi gần đây">
        <h2>Lượt gọi gần đây</h2>
        {report.recent.length ? <UsageCallTable calls={report.recent} compact /> : <p className="admin-usage-empty">Chưa có nhật ký trong khoảng này.</p>}
      </section>
    </>}
    {sysMetrics && <SystemMetricsPanel metrics={sysMetrics} />}
  </section>;
}
