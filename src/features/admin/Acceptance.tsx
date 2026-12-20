import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { ArrowLeft, ChevronDown, Play, RefreshCw } from "lucide-react";
import { Modal, PageHeading } from "../../components";
import { formatMinutes, formatNumber, type Status } from "./uc01-report-model";
import "./acceptance.css";

/** Khung chung của trang nghiệm thu UC-01 và UC-07: kết luận ở trên, mỗi phần một thẻ, mỗi ý một hàng. */
/** "loading" là chưa biết kết quả: không được đếm là chưa đạt hay chưa chạy. */
export type RowStatus = Status | "pending" | "loading";
const statusText: Record<RowStatus, string> = { pass: "Đạt", fail: "Chưa đạt", none: "Chưa có", pending: "Chờ", loading: "Đang tải" };

export function Badge({ status, children }: { status: RowStatus; children?: ReactNode }) {
  return <span className="acc-badge" data-status={status}>{children ?? statusText[status]}</span>;
}

export type RowContent = {
  /** Số thứ tự của mục trong đề bài. */
  index?: number;
  title: string; detail?: ReactNode; note?: ReactNode;
  /** Filled part and whole of the bar; null when the row has nothing to divide. */
  bar?: [number, number] | null;
  count?: string; unit?: string; status?: RowStatus; label?: string;
};

function RowCells({ index, title, detail, note, bar, count, unit, status, label }: RowContent) {
  return <>
    <span className="acc-name"><strong>{index != null && `${index}. `}{title}</strong>{detail && <span>{detail}</span>}{note && <span data-tone="note">{note}</span>}</span>
    <span className="acc-track" aria-hidden="true">{bar && bar[1] > 0 && <span><i style={{ inlineSize: `${100 * bar[0] / bar[1]}%` }} /></span>}</span>
    <span className="acc-count">{count && <><strong>{count}</strong> {unit}</>}</span>
    <span className="acc-state">{status && <Badge status={status}>{label}</Badge>}</span>
  </>;
}

export function Rows({ label, children }: { label: string; children: ReactNode }) {
  return <ul className="acc-rows" aria-label={label}>{children}</ul>;
}

export function Row(props: RowContent) {
  return <li className="acc-row"><RowCells {...props} /></li>;
}

/** A row that opens its own details below it. */
export function OpenRow({ open, onToggle, children, ...row }: RowContent & { open: boolean; onToggle: () => void; children: ReactNode }) { // ui-lint-ignore: TypeScript intersection, not display text.
  const id = useId();
  return <li className="acc-open-row">
    <button type="button" className="acc-row" aria-expanded={open} aria-controls={open ? id : undefined} aria-label={row.title} onClick={onToggle}>
      <RowCells {...row} /><ChevronDown size={16} aria-hidden="true" /></button>
    {open && <div className="acc-detail" id={id}>{children}</div>}
  </li>;
}

export function Fold({ title, count, open, children }: { title: string; count?: string; open?: boolean; children: ReactNode }) {
  return <details className="acc-fold" open={open}><summary>{title}{count && <small>{count}</small>}</summary><div>{children}</div></details>;
}

type AcceptanceTab = { id: string; name: string; content: ReactNode };

export function Acceptance({ uc, cases, criteria, meta, picker, tabs, tab, onTab, loading, onRefresh, onRun, running, canRun, notices, children }: {
  uc: "UC-01" | "UC-07"; cases: RowContent[]; criteria: RowContent[]; meta: ReactNode; picker?: ReactNode;
  tabs: AcceptanceTab[]; tab: string; onTab: (id: string) => void; loading: boolean; onRefresh: () => void;
  onRun: () => void; running: boolean; canRun: boolean; notices?: ReactNode; children?: ReactNode;
}) {
  const list = useRef<HTMLDivElement>(null);
  const waiting = (rows: RowContent[]) => rows.some(item => item.status === "loading");
  const passed = (rows: RowContent[]) => waiting(rows) ? "…" : rows.filter(item => item.status === "pass").length;
  const incomplete = waiting(cases) || waiting(criteria);
  const numbers = (rows: RowContent[], ...wanted: RowStatus[]) => rows.filter(item => item.status && wanted.includes(item.status)).map(item => item.index).join(", ");
  const named = (status: RowStatus) => criteria.filter(item => item.status === status).map(item => `${item.title.toLowerCase()} (${item.index})`).join(", ");
  const left = ([["Eval case chưa đạt", numbers(cases, "fail")], ["Eval case chưa chạy", numbers(cases, "none", "pending")],
    ["Tiêu chí chưa đạt", named("fail")], ["Tiêu chí đang chờ", named("pending")], ["Tiêu chí chưa có dữ liệu", named("none")]] as const).filter(([, names]) => names);
  const move = (event: KeyboardEvent) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = (tabs.findIndex(item => item.id === tab) + step + tabs.length) % tabs.length;
    onTab(tabs[next].id);
    list.current?.querySelectorAll("button")[next]?.focus();
  };
  return <section className="acc" aria-label={`Nghiệm thu ${uc}`}>
    <PageHeading title={`Nghiệm thu ${uc}`} />
    <div className="acc-top">
      <a className="editorial-reader-back" href={`#admin/evaluations/${uc}`}><ArrowLeft size={16} />Đánh giá UC</a>
      <div className="acc-actions">
        <button type="button" className="icon-button" aria-label="Tải lại" disabled={loading} onClick={onRefresh}><RefreshCw size={16} /></button>
        <button type="button" className="button button-primary" disabled={running || !canRun} onClick={onRun}>
          <Play size={15} aria-hidden="true" />{running ? "Đang chạy…" : "Chạy lượt nghiệm thu"}</button>
      </div>
    </div>
    {notices}
    <div className="acc-sheet">
      <header className="acc-head">
        <div className="acc-scores">
          <p className="acc-score"><strong>{passed(cases)}</strong>/{cases.length}<span>eval case đạt</span></p>
          <p className="acc-score"><strong>{passed(criteria)}</strong>/{criteria.length}<span>tiêu chí đạt</span></p>
        </div>
        <div className="acc-verdict">
          {left.map(([name, names]) => <p key={name}><strong>{name}:</strong> {names}.</p>)}
          {incomplete ? <p role="status">Đang tải kết quả đã lưu…</p> : !left.length && <p>Mọi eval case và tiêu chí của đề bài đều đạt.</p>}
          <p className="acc-meta">{meta}</p>
        </div>
        {picker}
      </header>
      <div className="acc-tabs" role="tablist" aria-label={`Các phần nghiệm thu ${uc}`} ref={list} onKeyDown={move}>
        {tabs.map(item => <button type="button" role="tab" key={item.id} id={`acc-tab-${item.id}`} aria-selected={item.id === tab}
          aria-controls={`acc-panel-${item.id}`} tabIndex={item.id === tab ? 0 : -1} onClick={() => onTab(item.id)}>{item.name}</button>)}
      </div>
      {tabs.map(item => <div key={item.id} role="tabpanel" id={`acc-panel-${item.id}`} aria-labelledby={`acc-tab-${item.id}`}
        className="acc-panel" hidden={item.id !== tab}>{item.id === tab && item.content}</div>)}
    </div>
    {children}
  </section>;
}

export function RunPicker({ value, options, onChange }: { value?: string; options: { id: string; label: string }[]; onChange: (id: string) => void }) {
  return <label className="acc-picker"><span>Lượt đang xem</span>
    <select value={value} onChange={event => onChange(event.target.value)}>
      {options.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
    </select></label>;
}

/** Một chấm là một eval case của một lượt; bấm để mở eval case đó. */
export function CaseDot({ passed, name, onClick }: { passed?: boolean; name: string; onClick: () => void }) {
  const text = `${name}: ${passed == null ? "Chưa chạy" : passed ? "Đạt" : "Chưa đạt"}`;
  return <button type="button" className="acc-dot" data-status={passed == null ? "none" : passed ? "pass" : "fail"} disabled={passed == null}
    aria-label={text} onClick={onClick} />;
}

export function Progress({ text, value, max, charged, cap }: { text: string; value: number; max: number; charged: number; cap: number }) {
  return <div className="acc-progress" role="status">
    <progress max={max} value={value} aria-label="Tiến độ lượt nghiệm thu" />
    <span>{text}, đã dùng {formatNumber(charged)}/{formatNumber(cap)} token</span>
  </div>;
}

type Estimate = { mean: number; max: number; latency: number; count: number; fromWeb: boolean } | null;

export function RunDialog({ open, onOpenChange, uc, content, missing, estimate, cap, model, busy, error, onConfirm }: {
  open: boolean; onOpenChange: (open: boolean) => void; uc: string; content: string; missing: string; estimate: Estimate; cap: number;
  model: string | null; busy: boolean; error: string; onConfirm: () => void;
}) {
  return <Modal open={open} onOpenChange={onOpenChange} title={`Chạy lượt nghiệm thu ${uc}`}
    description="Gửi dữ liệu đánh giá tới model đã cấu hình. Lượt mới không ghi đè lượt cũ.">
    <dl className="acc-confirm">
      <div><dt>Nội dung</dt><dd>{content}</dd></div>
      <div><dt>Model</dt><dd>{model || "Chưa cấu hình"}</dd></div>
      <div><dt>Ước tính</dt><dd>{estimate
        ? `Khoảng ${formatNumber(estimate.mean)} token, cao nhất ${formatNumber(estimate.max)}${estimate.latency ? `, gọi model ${formatMinutes(estimate.latency)}` : ""}${estimate.fromWeb ? "" : `. ${missing}`}`
        : "Chưa có lượt cũ để ước tính"}</dd></div>
      <div><dt>Trần token</dt><dd>{formatNumber(cap)}. Chạm trần thì dừng, phần dở dang không được tính.</dd></div>
    </dl>
    {error && <p className="error-inline" role="alert">{error}</p>}
    <div className="modal-actions">
      <button type="button" className="button button-secondary" onClick={() => onOpenChange(false)}>Hủy</button>
      <button type="button" className="button button-primary" disabled={busy} onClick={onConfirm}>{busy ? "Đang bắt đầu…" : "Chạy"}</button>
    </div>
  </Modal>;
}
