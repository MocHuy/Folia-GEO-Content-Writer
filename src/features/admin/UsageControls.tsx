import { RefreshCw } from "lucide-react";
import { usageRanges, type RangeProps } from "./usageFormat";

export function UsageRangePicker({ range, onRange }: RangeProps) {
  return <div className="admin-usage-ranges" role="group" aria-label="Khoảng thời gian">
    {usageRanges.map(([id, label]) => <button key={id} type="button" className="button button-secondary"
      aria-pressed={id === range} onClick={() => onRange(id)}>{label}</button>)}
  </div>;
}

export function UsageRefresh({ loading, onRefresh }: { loading: boolean; onRefresh: () => void }) {
  return <button type="button" className="button button-secondary" disabled={loading} onClick={onRefresh}>
    <RefreshCw size={15} aria-hidden="true" /> Tải lại
  </button>;
}
