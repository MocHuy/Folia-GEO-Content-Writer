import { useEffect, useId, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { compactNumber, usageNumber } from "./usageFormat";

export type ChartPoint = { label?: string; detail: string; value: number | null; hint?: string };
type Position = { x: number; y: number };

function scale(max: number) {
  const step = Math.max(max, 3) / 3;
  const magnitude = 10 ** Math.floor(Math.log10(step));
  return ([1, 2, 2.5, 5, 10].find((value) => value * magnitude >= step) ?? 10) * magnitude;
}

function curve([first, ...rest]: Position[]) {
  return rest.reduce((path, point, index) => {
    const previous = index ? rest[index - 1] : first;
    const middle = (previous.x + point.x) / 2;
    return `${path} C${middle},${previous.y} ${middle},${point.y} ${point.x},${point.y}`;
  }, `M${first.x},${first.y}`);
}

export function UsageChart({ title, metric, points, axis, empty, note }: {
  title: string; metric: string; points: ChartPoint[]; axis: "hours" | "week" | "month"; empty?: string; note?: string;
}) {
  const id = useId();
  const scroller = useRef<HTMLDivElement>(null);
  const hitArea = useRef<HTMLDivElement>(null);
  const [selected, setSelected] = useState<{ index: number; left: number; top: number; above: boolean; frameWidth: number } | null>(null);
  const [scrollLeft, setScrollLeft] = useState(0);
  const [cursor, setCursor] = useState(0);
  const tooltipLeft = selected ? selected.left - scrollLeft : 0;
  const active = selected ? points[selected.index] : undefined;
  const hourly = axis === "hours";
  const step = scale(Math.max(0, ...points.map((point) => point.value ?? 0)));
  const width = hourly ? 552 : 480, height = hourly ? 194 : 180;
  const left = hourly ? 60 : 54, right = hourly ? 14 : 25, top = 12, bottom = 150;
  const column = (width - left - right) / Math.max(1, points.length);
  const x = (index: number) => left + (index + 0.5) * column;
  const y = (n: number) => bottom - n * (bottom - top) / (3 * step);
  const segments: Position[][] = [];
  points.forEach((point, index) => {
    if (point.value === null) return;
    // Unknown values break the line; known zeros stay on the baseline.
    if (index === 0 || points[index - 1].value === null) segments.push([]);
    segments[segments.length - 1].push({ x: x(index), y: y(point.value) });
  });
  const labelCount = Math.min(6, points.length);
  const monthLabels = new Set(Array.from({ length: labelCount }, (_, i) => Math.round(i * (points.length - 1) / Math.max(1, labelCount - 1))));
  const pointY = (point: ChartPoint) => y(point.value ?? 0);

  function selectPoint(event: MouseEvent<HTMLButtonElement>, index: number) {
    setCursor(index);
    const container = scroller.current;
    if (!container) return;
    const bounds = container.getBoundingClientRect();
    const hit = event.currentTarget.getBoundingClientRect();
    const top = hit.top - bounds.top + (pointY(points[index]) - topEdge) * hit.height / hitHeight;
    setScrollLeft(container.scrollLeft);
    setSelected((current) => current?.index === index ? null : {
      index, left: hit.left - bounds.left + hit.width / 2 + container.scrollLeft,
      top, above: top >= 96, frameWidth: bounds.width,
    });
  }

  function moveCursor(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const next = event.key === "ArrowLeft" ? Math.max(0, index - 1)
      : event.key === "ArrowRight" ? Math.min(points.length - 1, index + 1)
      : event.key === "Home" ? 0 : event.key === "End" ? points.length - 1 : null;
    if (next === null) return;
    event.preventDefault();
    setCursor(next);
    setSelected(null);
    hitArea.current?.querySelectorAll("button")[next]?.focus();
  }

  const isOpen = selected !== null;
  useEffect(() => {
    if (!isOpen) return;
    const dismiss = () => setSelected(null);
    const onOutside = (event: PointerEvent) => {
      if (!hitArea.current?.contains(event.target as Node)) dismiss();
    };
    const onEscape = (event: globalThis.KeyboardEvent) => { if (event.key === "Escape") dismiss(); };
    document.addEventListener("pointerdown", onOutside);
    document.addEventListener("keydown", onEscape);
    window.addEventListener("resize", dismiss);
    return () => {
      document.removeEventListener("pointerdown", onOutside);
      document.removeEventListener("keydown", onEscape);
      window.removeEventListener("resize", dismiss);
    };
  }, [isOpen]);

  const topEdge = top - 6, hitHeight = bottom - top + 12;
  return <section className="admin-usage-panel admin-usage-chart-panel" aria-labelledby={id}>
    <h2 id={id}>{title}</h2>
    <div className="admin-usage-chart-frame">
      <div className="admin-usage-chart-scroller" ref={scroller} onScroll={(event) => setScrollLeft(event.currentTarget.scrollLeft)}>
        <div className="admin-usage-chart-canvas" data-hourly={hourly || undefined}>
          <svg className="admin-usage-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={id}>
            {[0, 1, 2, 3].map((n) => <g key={n}>
              <line className="admin-usage-gridline" x1={left} x2={width - right} y1={y(n * step)} y2={y(n * step)} />
              <text x={left - 8} y={y(n * step) + 4} textAnchor="end">{compactNumber(n * step)}</text>
            </g>)}
            {segments.filter((segment) => segment.length > 1).map((segment) => {
              const first = segment[0].x, last = segment[segment.length - 1].x;
              const line = curve(segment);
              return <g key={first}>
                <path className="admin-usage-chart-area" d={`${line} L${last},${bottom} H${first} Z`} />
                <path className="admin-usage-chart-line" d={line} />
              </g>;
            })}
            {selected && active && <line className="admin-usage-chart-guide" x1={x(selected.index)} x2={x(selected.index)} y1={top} y2={bottom} />}
            {points.map((point, index) => <g key={point.detail}>
              {point.value !== null && <circle className="admin-usage-chart-dot" data-active={selected?.index === index || undefined}
                cx={x(index)} cy={pointY(point)} r={selected?.index === index ? 4 : 2} />}
              {point.label && (axis !== "month" || monthLabels.has(index)) && <text className="admin-usage-chart-tick"
                x={x(index)} y={bottom + (hourly ? 11 : 20)} textAnchor={hourly ? "end" : "middle"}
                transform={hourly ? `rotate(-55 ${x(index)} ${bottom + 11})` : undefined}>{point.label}</text>}
            </g>)}
          </svg>
          <div ref={hitArea} className="admin-usage-chart-targets" role="group" aria-label="Các mốc thời gian"
            style={{ left: `${100 * left / width}%`, right: `${100 * right / width}%`, top: `${100 * topEdge / height}%`, height: `${100 * hitHeight / height}%` }}>
            {points.map((point, index) => <button key={point.detail} type="button" className="admin-usage-chart-target"
              aria-label={`${point.detail}, ${metric}: ${usageNumber(point.value)}${point.hint ? `, ${point.hint}` : ""}`}
              aria-pressed={selected?.index === index} tabIndex={cursor === index ? 0 : -1}
              onClick={(event) => selectPoint(event, index)} onKeyDown={(event) => moveCursor(event, index)} />)}
          </div>
        </div>
      </div>
      {hourly && <p className="admin-usage-chart-scroll-hint">Cuộn ngang để xem đủ các giờ.</p>}
      {selected && active && tooltipLeft >= 0 && tooltipLeft <= selected.frameWidth &&
        <div className="admin-usage-chart-tip" role="tooltip" data-above={selected.above || undefined}
          style={{ left: `clamp(min(100px, 50%), ${tooltipLeft}px, max(50%, 100% - 100px))`, top: selected.top }}>
          <strong>{active.detail}</strong>
          <span>{metric}: <b>{usageNumber(active.value)}</b></span>
          {active.hint && <small>{active.hint}</small>}
        </div>}
    </div>
    {empty && <p className="admin-usage-empty">{empty}</p>}
    {note && <p className="admin-usage-note">{note}</p>}
  </section>;
}
