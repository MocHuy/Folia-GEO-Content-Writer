import { useId } from "react";
import { compactNumber, usageNumber } from "./usageFormat";

type Series = { name: string; tone: "calls" | "errors" | "input" | "output" };
export type ChartPoint = { label: string; detail: string; values: (number | null)[]; partial?: boolean };
const sum = (point: ChartPoint) => point.values.reduce<number>((total, value) => total + (value ?? 0), 0);

function scale(max: number) {
  const step = Math.max(max, 3) / 3;
  const magnitude = 10 ** Math.floor(Math.log10(step));
  return ([1, 2, 2.5, 5, 10].find((value) => value * magnitude >= step) ?? 10) * magnitude;
}

export function UsageChart({ title, series, points, empty, note }: {
  title: string; series: Series[]; points: ChartPoint[]; empty: string; note?: string;
}) {
  const id = useId();
  const hasData = points.some((point) => point.values.some((value) => value !== null));
  const step = scale(Math.max(0, ...points.map(sum)));
  const width = 480, height = 180, left = 52, right = 10, top = 12, bottom = 150;
  const plotWidth = width - left - right;
  const column = plotWidth / Math.max(1, points.length);
  const barWidth = Math.min(28, column * 0.7);
  const y = (n: number) => bottom - n * (bottom - top) / (3 * step);
  const labelEvery = Math.ceil(points.length / 5);
  return <section className="admin-usage-panel" aria-labelledby={id}>
    <h2 id={id}>{title}</h2>
    {!hasData ? <p className="admin-usage-empty">{empty}</p> : <>
      <ul className="admin-usage-legend" aria-label="Chú thích">
        {series.map((item) => <li key={item.name}><i className={`usage-fill-${item.tone}`} aria-hidden="true" />{item.name}</li>)}
      </ul>
      <svg className="admin-usage-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={id} aria-describedby={`${id}-desc`}>
        <desc id={`${id}-desc`}>Biểu đồ cột. Mở mục Xem số liệu để đọc giá trị từng mốc.</desc>
        {[0, 1, 2, 3].map((n) => <g key={n}>
          <line className="admin-usage-gridline" x1={left} x2={width - right} y1={y(n * step)} y2={y(n * step)} />
          <text x={left - 8} y={y(n * step) + 4} textAnchor="end">{compactNumber(n * step)}</text>
        </g>)}
        {points.map((point, index) => {
          const center = left + (index + 0.5) * column;
          let base = 0;
          return <g key={index}>
            <title>{point.detail}: {series.map((item, i) => `${item.name} ${usageNumber(point.values[i])}`).join(", ")}{point.partial ? ", thiếu số liệu token" : ""}</title>
            <rect className="admin-usage-chart-hit" x={left + index * column} y={top} width={column} height={bottom - top} />
            {point.values.map((value, i) => {
              if (!value) return null;
              const next = base + value;
              const bar = <rect key={i} className={`usage-fill-${series[i].tone}`} x={center - barWidth / 2}
                y={y(next)} width={barWidth} height={y(base) - y(next)} />;
              base = next;
              return bar;
            })}
            {point.values.every((value) => value === null) && <text x={center} y={bottom - 5} textAnchor="middle">·</text>}
            {index % labelEvery === 0 && <text x={center} y={bottom + 20} textAnchor="middle">{point.label}</text>}
          </g>;
        })}
      </svg>
      <details className="admin-usage-chart-data">
        <summary>Xem số liệu<span className="sr-only">: {title}</span></summary>
        <table className="admin-usage-data-table">
          <thead><tr><th scope="col">Thời gian</th>{series.map((item) => <th key={item.name} scope="col">{item.name}</th>)}</tr></thead>
          <tbody>{points.map((point, index) => <tr key={index}>
            <th scope="row">{point.detail}{point.partial && <small>Thiếu số liệu token</small>}</th>
            {point.values.map((value, i) => <td key={i}>{usageNumber(value)}</td>)}
          </tr>)}</tbody>
        </table>
      </details>
    </>}
    {note && <p className="admin-usage-note">{note}</p>}
  </section>;
}
