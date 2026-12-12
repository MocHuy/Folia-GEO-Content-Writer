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
function timestamp(year: number, month: number, day: number, hour: number, minute: number, second: number) {
  const time = [hour % 12 || 12, minute, second].map((n) => String(n).padStart(2, "0")).join(":");
  return `${time} ${hour < 12 ? "AM" : "PM"} ${month}/${day}/${year}`;
}
export const statusLabels: Record<CallStatus, string> = { success: "Thành công", error: "Lỗi", blocked: "Chưa gửi" };
export const usageNumber = (n: number | null) => n === null ? "Chưa có" : number.format(n);
export const compactNumber = (n: number | null) => n === null ? "Chưa có" : n >= 10_000 ? compact.format(n) : usageNumber(n);
export const errorRate = (stats: Counts) => !stats.calls ? "Chưa có" : percent.format(stats.errors / stats.calls);
export const millis = (n: number | null) => n === null ? "Chưa có" : `${usageNumber(n)} ms`;
export const duration = (n: number | null) => n !== null && n >= 1000 ? `${usageNumber(n / 1000)} s` : millis(n);
export function fullMoment(at: string) {
  const date = new Date(at);
  return timestamp(date.getFullYear(), date.getMonth() + 1, date.getDate(), date.getHours(), date.getMinutes(), date.getSeconds());
}

// Buckets carry explicit offsets. Keep their wall time rather than converting to browser time.
export const bucketLabel = (at: string, hourly: boolean) => hourly ? at.slice(11, 16) : `${Number(at.slice(5, 7))}/${Number(at.slice(8, 10))}`;
export function bucketMoment(at: string, hourly: boolean) {
  const [year, month, day] = at.slice(0, 10).split("-").map(Number);
  if (!hourly) return `${month}/${day}/${year}`;
  const [hour, minute, second] = at.slice(11, 19).split(":").map(Number);
  return timestamp(year, month, day, hour, minute, second);
}
