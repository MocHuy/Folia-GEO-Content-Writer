export const usageRanges = [["24h", "24 giờ"], ["7d", "7 ngày"], ["30d", "30 ngày"]] as const;
export type UsageRange = typeof usageRanges[number][0];
export type CallStatus = "success" | "error" | "blocked";
export type LogStatus = "all" | CallStatus;
export type Counts = {
  calls: number; requests: number; errors: number; blocked: number; missingUsage: number;
  inputTokens: number | null; outputTokens: number | null; totalTokens: number | null;
};
export type Call = {
  id: string; at: string; provider: string; model: string; operation: string;
  status: CallStatus; errorCode: string | null; httpStatus: number | null;
  inputTokens: number | null; outputTokens: number | null; totalTokens: number | null;
  requestCount: number; latencyMs: number;
};
export interface UsageSummary extends Counts { medianLatencyMs: number | null; p95LatencyMs: number | null }
interface TimeCounts extends Counts { at: string }
interface HourCounts extends Counts { hour: number }
interface ModelCounts extends Counts { provider: string; model: string }
interface OperationCounts extends Counts { operation: string }
export type UsageReport = {
  range: UsageRange; toAt: string; bucketHours: number;
  summary: UsageSummary; byTime: TimeCounts[]; byHourOfDay: HourCounts[];
  byModel: ModelCounts[]; byOperation: OperationCounts[]; recent: Call[];
};
export type CallsPage = { calls: Call[]; nextCursor: string | null };
export type RangeProps = { range: UsageRange; onRange: (range: UsageRange) => void };

const number = new Intl.NumberFormat("vi-VN", { useGrouping: true });
const compact = new Intl.NumberFormat("vi-VN", { notation: "compact", maximumFractionDigits: 1 });
const percent = new Intl.NumberFormat("vi-VN", { style: "percent", maximumFractionDigits: 2 });
const localDate = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" });
const dateText = (at: string, withYear: boolean) => localDate.formatToParts(new Date(at))
  .filter(({ type }) => type === "day" || type === "month" || (withYear && type === "year"))
  .map(({ value }) => value).join("/");
const time = new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const exactTime = new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
export const statusLabels: Record<CallStatus, string> = { success: "Thành công", error: "Lỗi", blocked: "Chưa gửi" };
export const usageNumber = (n: number | null) => n === null ? "Chưa có" : number.format(n);
export const compactNumber = (n: number | null) => n === null ? "Chưa có" : n >= 10_000 ? compact.format(n) : usageNumber(n);
export const errorRate = (stats: Counts) => !stats.calls ? "Chưa có" : percent.format(stats.errors / stats.calls);
export const millis = (n: number | null) => n === null ? "Chưa có" : `${usageNumber(n)} ms`;
export const duration = (n: number | null) => n !== null && n >= 1000 ? `${usageNumber(n / 1000)} s` : millis(n);
export const clockTime = (at: string) => time.format(new Date(at));
export const logDate = (at: string) => `${dateText(at, new Date(at).getFullYear() !== new Date().getFullYear())} ${exactTime.format(new Date(at))}`;
export const fullMoment = (at: string) => `${dateText(at, true)} ${exactTime.format(new Date(at))}`;

// Buckets carry explicit offsets. Display their wall time without applying DST a second time.
export const bucketLabel = (at: string, hourly: boolean) => hourly ? at.slice(11, 16) : `${at.slice(8, 10)}/${at.slice(5, 7)}`;
export const bucketMoment = (at: string, hourly: boolean) => `${bucketLabel(at, false)}/${at.slice(0, 4)}${hourly ? ` ${bucketLabel(at, true)}` : ""}`;
