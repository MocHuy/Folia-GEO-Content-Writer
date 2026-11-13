import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Loader2,
  RotateCcw,
  Save,
  Scissors,
} from "lucide-react";
import type { Article, Citation, Section } from "./types";
import CitationFields from "./features/articles/CitationFields";
import { post } from "./api";

export default function ArticleEditor({
  article,
  open,
  onClose,
  onSaved,
  onDirtyChange,
  selectedText,
  selectedLocation,
  connected,
}: {
  article: Article;
  open: boolean;
  onClose: () => void;
  onSaved: () => Promise<void>;
  onDirtyChange: (dirty: boolean) => void;
  selectedText?: string;
  selectedLocation?: { value: string };
  connected: boolean;
}) {
  const [content, setContent] = useState<Section[]>([]);
  const [title, setTitle] = useState("");
  const [excerpt, setExcerpt] = useState("");
  const [metaDescription, setMetaDescription] = useState("");
  const [secondaryKeywords, setSecondaryKeywords] = useState<string[]>([]);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [previewRemoval, setPreviewRemoval] = useState(false);
  const [undo, setUndo] = useState<Section[] | null>(null);
  const [locateMessage, setLocateMessage] = useState("");
  const initial = useRef("");
  const baseVersion = useRef(article.contentVersion);
  const fieldsRef = useRef<HTMLFieldSetElement>(null);
  useEffect(() => {
    if (!open) return;
    const snapshot = {
      title: article.title,
      excerpt: article.excerpt,
      content: structuredClone(article.content),
      metaDescription: article.metaDescription || "",
      secondaryKeywords: article.secondaryKeywords || [],
      citations: article.citations || [],
    };
    setTitle(snapshot.title);
    setExcerpt(snapshot.excerpt);
    setContent(snapshot.content);
    setMetaDescription(snapshot.metaDescription);
    setSecondaryKeywords(snapshot.secondaryKeywords);
    setCitations(snapshot.citations);
    initial.current = JSON.stringify(snapshot);
    baseVersion.current = article.contentVersion;
    setError("");
    setUndo(null);
    setPreviewRemoval(false);
    setLocateMessage("");
    // Polling must not replace an unsaved editing buffer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, article.id]);
  const dirty =
    open &&
    initial.current !==
      JSON.stringify({
        title,
        excerpt,
        content,
        metaDescription,
        secondaryKeywords,
        citations,
      });
  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);
  useEffect(() => {
    if (!open || (!selectedText && !selectedLocation) || !content.length) return;
    const frame = requestAnimationFrame(() => {
      const fields = Array.from(fieldsRef.current?.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("[data-edit-location]") || []);
      const location = selectedLocation?.value.replace(/^(content\.\d+\.(?:paragraphs|list))\.\d+$/, "$1");
      const target = selectedText
        ? fields.find((field) => field.value.includes(selectedText))
        : fields.find((field) => field.dataset.editLocation === location);
      if (!target) {
        setLocateMessage("Không tìm thấy vị trí trong nội dung đang sửa.");
        return;
      }
      const details = target.closest("details");
      if (details) details.open = true;
      target.focus({ preventScroll: true });
      const start = selectedText ? target.value.indexOf(selectedText) : 0;
      target.setSelectionRange(start, selectedText ? start + selectedText.length : target.value.length);
      target.scrollIntoView({ block: "center" });
      setLocateMessage("");
    });
    return () => cancelAnimationFrame(frame);
  }, [open, selectedText, selectedLocation, content.length]);
  function close() {
    if (
      !busy &&
      (!dirty ||
        window.confirm("Bỏ những thay đổi chưa lưu và quay lại bản thảo?"))
    ) {
      onDirtyChange(false);
      onClose();
    }
  }
  function change(
    index: number,
    field: "heading" | "paragraphs" | "list",
    value: string,
  ) {
    setContent((items) =>
      items.map((section, i) =>
        i !== index
          ? section
          : {
              ...section,
              [field]:
                field === "heading"
                  ? value
                  : field === "paragraphs"
                    ? value.split(/\n\s*\n/)
                    : value.split("\n").filter(Boolean),
            },
      ),
    );
  }
  const unsupported = article.claims
    .filter((claim) => !claim.checked || claim.verdict !== "supported")
    .map((claim) => claim.text);
  function removeUnsupported() {
    setUndo(structuredClone(content));
    const clean = (text: string) =>
      unsupported
        .reduce((value, claim) => value.replaceAll(claim, ""), text)
        .trim();
    setContent((items) =>
      items.map((section) => ({
        ...section,
        paragraphs: section.paragraphs
          .map(clean)
          .filter((text) => text.replace(/\[\d+\]/g, "").trim().length > 2),
        list: section.list?.map(clean).filter(Boolean),
      })),
    );
    setPreviewRemoval(false);
  }
  const stale = article.contentVersion !== baseVersion.current;
  function updateCitationBlock(
    location: string,
    changeText: (value: string) => string,
  ) {
    if (location === "excerpt") setExcerpt(changeText);
    else {
      const [, section, field, row, cell] = location.split(".");
      setContent((items) => {
        const next = structuredClone(items);
        if (!next[Number(section)]) return next;
        if (field === "paragraphs" || field === "list")
          if (typeof next[Number(section)][field]?.[Number(row)] === "string")
            next[Number(section)][field]![Number(row)] = changeText(
              next[Number(section)][field]![Number(row)],
            );
        if (
          field === "table" &&
          typeof next[Number(section)].table?.[Number(row)]?.[Number(cell)] ===
            "string"
        )
          next[Number(section)].table![Number(row)][Number(cell)] = changeText(
            next[Number(section)].table![Number(row)][Number(cell)],
          );
        return next;
      });
    }
  }
  function addCitation(citation: Citation) {
    if (
      citations.some(
        (item) =>
          item.location === citation.location &&
          item.chunkId === citation.chunkId,
      )
    )
      return;
    const marker = `[${article.sourceIds.indexOf(citation.sourceId) + 1}]`;
    updateCitationBlock(citation.location, (value) =>
      value.includes(marker) ? value : `${value} ${marker}`,
    );
    setCitations((items) => [...items, citation]);
  }
  function removeCitation(index: number) {
    const citation = citations[index];
    const remaining = citations.filter((_, at) => at !== index);
    if (
      !remaining.some(
        (item) =>
          item.location === citation.location &&
          item.sourceId === citation.sourceId,
      )
    ) {
      const marker = `[${article.sourceIds.indexOf(citation.sourceId) + 1}]`;
      updateCitationBlock(citation.location, (value) =>
        value.replaceAll(marker, "").trim(),
      );
    }
    setCitations(remaining);
  }
  async function save() {
    if (busy || stale || !connected) return;
    setBusy(true);
    setError("");
    try {
      await post(`/articles/${article.id}/edit`, {
        title,
        excerpt,
        content,
        metaDescription,
        secondaryKeywords,
        citations,
        contentVersion: baseVersion.current,
      });
      initial.current = JSON.stringify({
        title,
        excerpt,
        content,
        metaDescription,
        secondaryKeywords,
        citations,
      });
      onDirtyChange(false);
      onClose();
      await onSaved();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (!open) return null;
  return (
    <div className="article-editor inline-editor">
      <div className="inline-editor-header">
        <div>
          <h2>Biên tập bản thảo</h2>
          <p>
            Bản {baseVersion.current ?? 0} ·{" "}
            {dirty ? "Có thay đổi chưa lưu" : "Chưa có thay đổi"}
          </p>
        </div>
        <button
          className="button button-secondary"
          onClick={close}
          disabled={busy}
        >
          <ArrowLeft size={15} />
          Thoát chỉnh sửa
        </button>
      </div>
      {locateMessage && (
        <p className="editor-location-note" role="status">
          {locateMessage}
        </p>
      )}
      {stale && (
        <p className="error-inline" role="alert">
          Phiên bản trên máy chủ đã thay đổi. Sao chép phần bạn cần giữ rồi quay
          lại bản thảo và mở sửa lại; chưa thể ghi đè bản mới.
        </p>
      )}
      {!!unsupported.length && (
        <div className="editor-tools">
          <button
            className="button button-secondary"
            onClick={() => setPreviewRemoval((v) => !v)}
            disabled={busy}
          >
            <Scissors size={14} />
            Xem trước gỡ câu thiếu nguồn
          </button>
          {undo && (
            <button
              className="button button-ghost"
              onClick={() => {
                setContent(undo);
                setUndo(null);
              }}
              disabled={busy}
            >
              <RotateCcw size={14} />
              Hoàn tác lần gỡ câu
            </button>
          )}
        </div>
      )}
      {previewRemoval && (
        <div className="removal-preview">
          <h3>Các câu sẽ được gỡ nếu trùng nguyên văn</h3>
          <p>
            Chỉ gỡ khỏi đoạn văn và danh sách; chưa thay đổi mở bài, tiêu đề
            hoặc bảng. Bản sửa vẫn phải kiểm tra lại.
          </p>
          <ul>
            {unsupported.map((text, index) => (
              <li key={index}>{text}</li>
            ))}
          </ul>
          <button
            className="button button-secondary"
            onClick={removeUnsupported}
          >
            Áp dụng vào bản đang sửa
          </button>
        </div>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <fieldset ref={fieldsRef} disabled={busy} className="editor-fields">
          <label>
            Tiêu đề bài
            <input
              className="draft-heading"
              data-edit-location="title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              minLength={8}
              maxLength={180}
              required
            />
          </label>
          <label>
            Mở bài
            <textarea
              className="draft-body"
              data-edit-location="excerpt"
              value={excerpt}
              onChange={(e) => setExcerpt(e.target.value)}
              minLength={1}
              maxLength={1200}
              rows={4}
              required
            />
          </label>
          {article.outline && (
            <details className="editor-section-settings">
              <summary>Mô tả bài và từ khóa</summary>
              <label>
                Meta description
                <textarea
                  data-edit-location="metaDescription"
                  value={metaDescription}
                  maxLength={500}
                  rows={3}
                  onChange={(event) => setMetaDescription(event.target.value)}
                />
              </label>
              <label>
                Từ khóa phụ
                <input
                  value={secondaryKeywords.join(", ")}
                  onChange={(event) =>
                    setSecondaryKeywords(
                      event.target.value
                        .split(",")
                        .map((value) => value.trim()),
                    )
                  }
                />
              </label>
            </details>
          )}
          {content.map((section, index) => (
            <section className="editable-section" key={index}
              id={section.id ? `draft-section-${section.id}` : undefined}>
              <label>
                Tiêu đề mục {index + 1}
                <input
                  className="draft-heading"
                  data-edit-location={`content.${index}.heading`}
                  value={section.heading}
                  onChange={(e) => change(index, "heading", e.target.value)}
                  maxLength={180}
                  required
                />
              </label>
              {section.id && (
                <details className="editor-section-settings">
                  <summary>Cấu trúc mục</summary>
                  <div className="writer-review-toolbar">
                  <label>
                    Cấp heading{" "}
                    <select
                      value={section.level || 2}
                      onChange={(event) =>
                        setContent((items) =>
                          items.map((item, i) =>
                            i === index
                              ? {
                                  ...item,
                                  level: Number(event.target.value) as 2 | 3,
                                }
                              : item,
                          ),
                        )
                      }
                    >
                      <option value={2}>H2</option>
                      <option value={3}>H3</option>
                    </select>
                  </label>
                  <label>
                    Prompt được trả lời
                    <select
                      multiple
                      value={section.targetPromptIds || []}
                      onChange={(event) => {
                        const values = Array.from(
                          event.target.selectedOptions,
                          (option) => option.value,
                        );
                        setContent((items) =>
                          items.map((item, i) =>
                            i === index
                              ? { ...item, targetPromptIds: values }
                              : item,
                          ),
                        );
                      }}
                    >
                      {article.targetPrompts?.map((prompt) => (
                        <option value={prompt.id} key={prompt.id}>
                          {prompt.text}
                        </option>
                      ))}
                    </select>
                  </label>
                  </div>
                </details>
              )}
              <label>
                Nội dung mục {index + 1}
                <textarea
                  className="draft-body"
                  data-edit-location={`content.${index}.paragraphs`}
                  value={section.paragraphs.join("\n\n")}
                  onChange={(e) => change(index, "paragraphs", e.target.value)}
                  rows={Math.min(
                    15,
                    Math.max(
                      5,
                      Math.ceil(section.paragraphs.join(" ").length / 100),
                    ),
                  )}
                />
                <small>Mỗi đoạn cách nhau bằng một dòng trống.</small>
              </label>
              {!!section.list?.length && (
                <label>
                  Danh sách mục {index + 1}
                  <textarea
                    className="draft-body"
                    data-edit-location={`content.${index}.list`}
                    value={section.list.join("\n")}
                    onChange={(e) => change(index, "list", e.target.value)}
                    rows={4}
                  />
                  <small>Mỗi dòng là một ý.</small>
                </label>
              )}
              {!!section.table?.length && (
                <div className="editable-table">
                  <h3>Bảng mục {index + 1}</h3>
                  {section.table.map((row, rowIndex) => (
                    <div key={rowIndex} className="editable-table-row">
                      {row.map((cell, cellIndex) => (
                        <label key={cellIndex}>
                          <span className="sr-only">
                            Hàng {rowIndex + 1}, cột {cellIndex + 1}
                          </span>
                          <textarea
                            data-edit-location={`content.${index}.table.${rowIndex}.${cellIndex}`}
                            value={cell}
                            rows={2}
                            onChange={(e) =>
                              setContent((items) =>
                                items.map((item, at) =>
                                  at !== index
                                    ? item
                                    : {
                                        ...item,
                                        table: item.table?.map((cells, r) =>
                                          r !== rowIndex
                                            ? cells
                                            : cells.map((value, c) =>
                                                c === cellIndex
                                                  ? e.target.value
                                                  : value,
                                              ),
                                        ),
                                      },
                                ),
                              )
                            }
                          />
                        </label>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </section>
          ))}
          {article.outline && (
            <CitationFields
              content={content}
              sources={article.evidenceSources || []}
              citations={citations}
              onAdd={addCitation}
              onRemove={removeCitation}
            />
          )}
        </fieldset>
        {error && (
          <p role="alert" className="error-inline">
            Chưa lưu được. {error} Nội dung bạn sửa vẫn được giữ.
          </p>
        )}
        <div className="editor-savebar">
          <span>{dirty ? "Chưa lưu thay đổi" : "Bản đang sửa"}</span>
          <button
            className="button button-primary"
            disabled={busy || stale || !connected || !dirty}
          >
            {busy ? <Loader2 className="spin" size={15} /> : <Save size={15} />}
            Lưu và kiểm tra lại
          </button>
        </div>
      </form>
    </div>
  );
}
