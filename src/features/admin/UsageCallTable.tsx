import { duration, fullMoment, logDate, millis, statusLabels, usageNumber, type Call } from "./usageFormat";

export function UsageCallTable({ calls, compact = false }: { calls: Call[]; compact?: boolean }) {
  const label = compact ? "Lượt gọi gần đây" : "Nhật ký lượt gọi";
  return <>
    <p className="admin-usage-scroll-hint">Cuộn ngang để xem đủ các cột.</p>
    <div className="admin-usage-table-scroll" role="region" aria-label={`Bảng ${label.toLowerCase()}`} tabIndex={0}>
      <table className="admin-usage-data-table admin-usage-call-table">
        <caption className="sr-only">{label}</caption>
        <thead><tr>
          <th scope="col">Thời gian</th><th scope="col">Tác vụ</th><th scope="col">Model</th>
          {!compact && <><th scope="col" className="usage-numeric">Token vào</th><th scope="col" className="usage-numeric">Token ra</th></>}
          <th scope="col" className="usage-numeric">Độ trễ</th><th scope="col">Trạng thái</th>
        </tr></thead>
        <tbody>{calls.map((row) => <tr key={row.id}>
          <td><time dateTime={row.at} title={fullMoment(row.at)}>{logDate(row.at)}</time></td>
          <td>{row.operation}</td>
          <td>{row.model}{!compact && <small>{row.provider}</small>}</td>
          {!compact && <>
            <td className={`usage-numeric${row.inputTokens === null ? " usage-muted" : ""}`}>{usageNumber(row.inputTokens)}</td>
            <td className={`usage-numeric${row.outputTokens === null ? " usage-muted" : ""}`}>{usageNumber(row.outputTokens)}</td>
          </>}
          <td className={`usage-numeric${row.requestCount ? "" : " usage-muted"}`}>
            {row.requestCount ? (compact ? duration(row.latencyMs) : millis(row.latencyMs)) : "Chưa có"}
          </td>
          <td>
            <span className="usage-state" data-status={row.status}>{statusLabels[row.status]}</span>
            {row.httpStatus !== null && (!compact || row.status === "error") && <small>HTTP {row.httpStatus}</small>}
            {!compact && row.errorCode && <small><code>{row.errorCode}</code></small>}
            {!compact && <small>{usageNumber(row.requestCount)} lần gửi</small>}
          </td>
        </tr>)}</tbody>
      </table>
    </div>
  </>;
}
