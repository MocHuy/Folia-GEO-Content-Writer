import { useId, useRef, useState } from "react";
import { Plus, Trash2 } from "lucide-react";

type Persona = { id?: string; name: string; need: string };
type PersonaRow = Persona & { key: number }; // ui-lint-ignore: TypeScript intersection, not display text.
export const MAX_PERSONAS = 20;

export function usePersonaRows(personas: Persona[] = [], min = 0) {
  const [rows, setRows] = useState<PersonaRow[]>(() => Array.from(
    { length: Math.max(min, personas.length) }, (_, key) => ({
      ...(personas[key] ?? { name: "", need: "" }), key,
    }),
  ));
  const nextKey = useRef(rows.length);
  return {
    rows,
    add() {
      const row = { key: nextKey.current++, name: "", need: "" };
      setRows(current => current.length >= MAX_PERSONAS ? current : [...current, row]);
    },
    remove(key: number) {
      setRows(current => current.length <= min ? current : current.filter(row => row.key !== key));
    },
    edit(key: number, field: "name" | "need", value: string) {
      setRows(current => current.map(row => row.key === key ? { ...row, [field]: value } : row));
    },
  };
}

export default function PersonaRows({ model, min, disabled }: {
  model: ReturnType<typeof usePersonaRows>;
  min: number;
  disabled: boolean;
}) {
  const id = useId();
  const { rows, add, remove, edit } = model;
  return <>
    {rows.map((row, index) => <fieldset className="brand-persona-row" key={row.key} disabled={disabled}>
      <legend>Chân dung {index + 1}</legend>
      <div>
        <label htmlFor={`${id}-name-${row.key}`}>Tên hoặc nhãn chân dung</label>
        <input id={`${id}-name-${row.key}`} required maxLength={200} value={row.name}
          placeholder="Ví dụ: Lan, nhân viên văn phòng"
          onChange={event => edit(row.key, "name", event.target.value)} />
      </div>
      <div>
        <label htmlFor={`${id}-need-${row.key}`}>Nhu cầu</label>
        <textarea id={`${id}-need-${row.key}`} required maxLength={2000} rows={3} value={row.need}
          placeholder="Ví dụ: Cần sản phẩm dễ dùng hằng ngày, giá hợp lý."
          onChange={event => edit(row.key, "need", event.target.value)} />
      </div>
      {rows.length > min && <button type="button" className="button button-secondary brand-persona-remove"
        aria-label={`Xóa chân dung ${index + 1}`} onClick={() => remove(row.key)}>
        <Trash2 size={14} aria-hidden="true" />Xóa
      </button>}
    </fieldset>)}
    <div className="brand-profile-actions">
      <button type="button" className="button button-secondary" disabled={disabled || rows.length >= MAX_PERSONAS} onClick={add}>
        <Plus size={14} aria-hidden="true" />Thêm chân dung
      </button>
    </div>
  </>;
}
