import { MessageSquarePlus } from "lucide-react";
import { useEffect, useState } from "react";
import { Modal } from "../../components";

export type Passage = { location: string; offset: number; selection: string };
export type PassageAction = "writer" | "check" | "save";
type Anchor = Passage & { top: number; left: number };

export default function PassageComment({
  root,
  onSubmit,
  canRevise,
  canSave,
  canCheck = true,
}: {
  root: React.RefObject<HTMLDivElement | null>;
  onSubmit: (passage: Passage, note: string, action: PassageAction) => Promise<void>;
  canRevise: boolean;
  canSave: boolean;
  canCheck?: boolean;
}) {
  const [anchor, setAnchor] = useState<Anchor>();
  const [passage, setPassage] = useState<Passage>();
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [action, setAction] = useState<PassageAction>(canRevise ? "writer" : "save");

  useEffect(() => {
    function capture() {
      const selection = window.getSelection();
      if (!selection?.rangeCount || selection.isCollapsed) {
        setAnchor(undefined);
        return;
      }
      const range = selection.getRangeAt(0);
      const locationOf = (node: Node) =>
        (node instanceof Element
          ? node
          : node.parentElement
        )?.closest<HTMLElement>("[data-location]");
      const block = locationOf(range.startContainer);
      const text = range.toString();
      if (
        block &&
        Array.from(block.querySelectorAll("[data-decoration]")).some(
          (element) => range.intersectsNode(element),
        )
      ) {
        setAnchor(undefined);
        return;
      }

      if (
        !block?.dataset.location ||
        !root.current?.contains(block) ||
        locationOf(range.endContainer) !== block ||
        !text.trim() ||
        Array.from(text).length > 1200 ||
        /\[\d+\]/.test(text)
      ) {
        setAnchor(undefined);
        return;
      }
      const prefix = document.createRange();
      prefix.selectNodeContents(block);
      prefix.setEnd(range.startContainer, range.startOffset);
      const prefixContent = prefix.cloneContents();
      prefixContent
        .querySelectorAll("[data-decoration]")
        .forEach((element) => element.remove());
      const rect = range.getBoundingClientRect();
      setAnchor({
        location: block.dataset.location,
        offset: Array.from(prefixContent.textContent ?? "").length,
        selection: text,
        top: Math.max(6, rect.top - 42),
        left: Math.min(window.innerWidth - 122, Math.max(6, rect.left)),
      });
    }
    const clear = () => setAnchor(undefined);
    document.addEventListener("selectionchange", capture);
    window.addEventListener("scroll", clear, true);
    window.addEventListener("resize", clear);
    return () => {
      document.removeEventListener("selectionchange", capture);
      window.removeEventListener("scroll", clear, true);
      window.removeEventListener("resize", clear);
    };
  }, [root]);

  return (
    <>
      {anchor && !passage && (
        <button
          className="button button-primary passage-comment-trigger"
          style={{ top: anchor.top, left: anchor.left }}
          onPointerDown={(event) => event.preventDefault()}
          onClick={() => {
            setPassage(anchor);
            setAction(canRevise ? "writer" : "save");
            setAnchor(undefined);
            setError("");
          }}
        >
          <MessageSquarePlus size={15} /> Nhận xét
        </button>
      )}
      <Modal
        title="Nhận xét đoạn chọn"
        open={!!passage}
        onOpenChange={(open) => {
          if (!open && !busy) {
            setPassage(undefined);
            setNote("");
          }
        }}
        description="Gửi yêu cầu cho các bé hoặc lưu ghi chú về đoạn đã chọn."
      >
        {passage && (
          <form
            className="form-stack passage-comment-form"
            onSubmit={async (event) => {
              event.preventDefault();
              setBusy(true);
              setError("");
              try {
                await onSubmit(passage, note.trim(), action);
                setPassage(undefined);
                setNote("");
                window.getSelection()?.removeAllRanges();
              } catch (cause) {
                setError((cause as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <blockquote>{passage.selection}</blockquote>
            <label>
              Xử lý đoạn
              <select value={action} onChange={(event) => setAction(event.target.value as PassageAction)} disabled={busy}>
                {canRevise && <option value="writer">Bé Gạo: sửa và lưu đoạn</option>}
                {canRevise && canCheck && <option value="check">Bé Đậu: kiểm chứng rồi chuyển Bé Gạo sửa</option>}
                {canSave && <option value="save">Lưu ghi chú cho tòa soạn</option>}
              </select>
            </label>
            <label>
              Nhận xét
              <textarea
                rows={4}
                minLength={3}
                maxLength={1000}
                required
                value={note}
                onChange={(event) => setNote(event.target.value)}
                disabled={busy}
              />
            </label>
            {error && (
              <p role="alert" className="error-inline">
                {error}
              </p>
            )}
            <button
              className="button button-primary"
              disabled={busy || note.trim().length < 3}
            >
              {busy ? "Đang gửi…" : action === "save" ? "Lưu ghi chú" : "Gửi yêu cầu"}
            </button>
          </form>
        )}
      </Modal>
    </>
  );
}
