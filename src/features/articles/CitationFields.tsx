import { useState } from "react";
import type { Citation, Section, Source } from "../../types";

export default function CitationFields({
  content,
  sources,
  citations,
  onAdd,
  onRemove,
}: {
  content: Section[];
  sources: Source[];
  citations: Citation[];
  onAdd: (citation: Citation) => void;
  onRemove: (index: number) => void;
}) {
  const [location, setLocation] = useState("excerpt");
  const [chunkId, setChunkId] = useState("");
  const choices = sources.flatMap((source) =>
    (source.chunks || [])
      .filter((chunk) => !chunk.security?.suspicious)
      .map((chunk) => ({ source, chunk })),
  );
  const paths = [{ value: "excerpt", label: "Mở bài" }];
  content.forEach((section, i) => {
    (["paragraphs", "list"] as const).forEach((field) =>
      section[field]?.forEach((_, j) => {
        paths.push({
          value: `content.${i}.${field}.${j}`,
          label: `${section.heading}/${field === "paragraphs" ? "Đoạn" : "Ý"} ${j + 1}`,
        });
      }),
    );
    section.table?.forEach((row, j) =>
      row.forEach((_, k) =>
        paths.push({
          value: `content.${i}.table.${j}.${k}`,
          label: `${section.heading}/Bảng ${j + 1}, ${k + 1}`,
        }),
      ),
    );
  });
  const selected = choices.find((item) => item.chunk.id === chunkId);
  return (
    <details id="article-citations" open>
      <summary>Trích dẫn ({citations.length})</summary>
      <p>Chọn vị trí trong bài và đoạn nguồn, bấm Gắn trích dẫn rồi Lưu thay đổi. Người viết hoặc người duyệt được quyền sửa bài có thể thực hiện.</p>
      <div className="form-stack">
        <label>
          Vị trí{" "}
          <select
            value={location}
            onChange={(event) => setLocation(event.target.value)}
          >
            {paths.map((path) => (
              <option key={path.value} value={path.value}>
                {path.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Đoạn nguồn{" "}
          <select
            value={chunkId}
            onChange={(event) => setChunkId(event.target.value)}
          >
            <option value="">Chọn đoạn nguồn</option>
            {choices.map((item) => (
              <option key={item.chunk.id} value={item.chunk.id}>
                {item.source.title}: {item.chunk.quote.slice(0, 140)}
              </option>
            ))}
          </select>
        </label>
        {selected && <p>{selected.chunk.quote}</p>}
        <button
          type="button"
          className="button button-secondary"
          disabled={!selected || !paths.some((path) => path.value === location)}
          onClick={() => {
            if (selected)
              onAdd({
                sourceId: selected.source.id,
                chunkId: selected.chunk.id,
                location,
              });
          }}
        >
          Gắn trích dẫn
        </button>
        {citations.map((citation, index) => (
          <div
            className="writer-finding"
            key={`${citation.location}-${citation.chunkId}-${index}`}
          >
            <small>
              {citation.location} · {citation.sourceId}
            </small>
            <p>
              {choices.find((item) => item.chunk.id === citation.chunkId)?.chunk
                .quote || "Đoạn nguồn không còn trong evidence hiện tại."}
            </p>
            <button
              type="button"
              className="text-link"
              onClick={() => onRemove(index)}
            >
              Gỡ tham chiếu
            </button>
          </div>
        ))}
      </div>
    </details>
  );
}
