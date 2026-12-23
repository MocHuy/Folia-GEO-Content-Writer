import { useState } from "react";
import { api } from "../../api";

type Site = { id: string; url: string };
type Term = { id: number; name: string; suggested?: boolean };
type Link = { id: string; title: string; url: string };
type Image = { id: number; url: string; alt: string };
export type SelectedMetadata = {
  image?: Image;
  categories?: Term[];
  tags?: Term[];
  links?: Link[];
};
type Options = {
  site: Site;
  revisionId: string;
  categories: Term[];
  tags: Term[];
  links: Link[];
  errors: Partial<Record<"categories" | "tags", string>>;
};

export function MetadataPreview({ metadata }: { metadata?: SelectedMetadata }) {
  if (!metadata || !Object.keys(metadata).length) return null;
  return (
    <div className="publication-stack publication-metadata-preview">
      {metadata.image && (
        <img
          src={metadata.image.url}
          alt={metadata.image.alt}
          referrerPolicy="no-referrer"
          loading="lazy"
        />
      )}
      {metadata.image && <p>Mô tả ảnh: {metadata.image.alt}</p>}
      {!!metadata.categories?.length && (
        <p>
          Chuyên mục: {metadata.categories.map((item) => item.name).join(", ")}
        </p>
      )}
      {!!metadata.tags?.length && (
        <p>Thẻ: {metadata.tags.map((item) => item.name).join(", ")}</p>
      )}
      {!!metadata.links?.length && (
        <section aria-label="Đọc thêm">
          <h3>Đọc thêm</h3>
          <ul>
            {metadata.links.map((item) => (
              <li key={item.id}>
                <a href={item.url} target="_blank" rel="noreferrer">
                  {item.title}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function LinkOptions({
  options,
  value,
  onChange,
  disabled,
}: {
  options: Link[];
  value: SelectedMetadata;
  onChange: (value: SelectedMetadata) => void;
  disabled: boolean;
}) {
  const selected = value.links ?? [];
  return (
    <fieldset className="publication-stack" disabled={disabled}>
      <legend>Liên kết nội bộ</legend>
      {!options.length && <p>Không có URL phù hợp trong nguồn bài này.</p>}
      {options.map((item) => {
        const checked = selected.some((link) => link.id === item.id);
        return (
          <label className="publication-metadata-check" key={item.id}>
            <input
              type="checkbox"
              checked={checked}
              disabled={!checked && selected.length >= 3}
              onChange={() =>
                onChange({
                  ...value,
                  links: checked
                    ? selected.filter((link) => link.id !== item.id)
                    : [...selected, item],
                })
              }
            />
            {item.title}
          </label>
        );
      })}
    </fieldset>
  );
}

export function PublicationMetadata({
  base,
  site,
  revisionId,
  value,
  onChange,
  disabled,
}: {
  base: string;
  site: Site;
  revisionId: string;
  value: SelectedMetadata;
  onChange: (value: SelectedMetadata) => void;
  disabled: boolean;
}) {
  const [options, setOptions] = useState<Options>();
  const [id, setId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const match = (other: Site) => other.id === site.id && other.url === site.url;
  const request = async (image = false) => {
    setLoading(true);
    setError("");
    try {
      if (image) {
        const result = await api<{ site: Site; image: Image }>(
          `${base}/publication-options?image_id=${encodeURIComponent(id.trim())}`,
        );
        if (!match(result.site))
          throw new Error("Website đã đổi. Chọn lại ảnh.");
        onChange({ ...value, image: result.image });
      } else {
        const result = await api<Options>(`${base}/publication-options`);
        if (!match(result.site) || result.revisionId !== revisionId)
          throw new Error("Website hoặc bản bài đã đổi. Tải lại lựa chọn.");
        setOptions(result);
        onChange({
          ...value,
          categories: undefined,
          tags: undefined,
          links: undefined,
        });
      }
    } catch (issue) {
      setError(
        issue instanceof Error
          ? issue.message
          : "Không đọc được dữ liệu WordPress.",
      );
    } finally {
      setLoading(false);
    }
  };
  const termFields = ["categories", "tags"] as const;
  return (
    <details>
      <summary>Ảnh, chuyên mục, thẻ và liên kết (tùy chọn)</summary>
      <div className="publication-stack">
        <label>
          ID ảnh có sẵn trong thư viện WordPress
          <input
            inputMode="numeric"
            maxLength={15}
            value={id}
            disabled={disabled || loading}
            onChange={(e) => setId(e.target.value)}
          />
        </label>
        <div className="publication-actions">
          <button
            type="button"
            className="button button-secondary"
            disabled={disabled || loading || !/^[1-9][0-9]*$/.test(id.trim())}
            onClick={() => void request(true)}
          >
            Xem và chọn ảnh
          </button>
          {value.image && (
            <button
              type="button"
              className="button button-secondary"
              disabled={disabled || loading}
              onClick={() => onChange({ ...value, image: undefined })}
            >
              Bỏ lựa chọn ảnh
            </button>
          )}
        </div>
        <button
          type="button"
          className="button button-secondary"
          disabled={disabled || loading}
          onClick={() => void request()}
        >
          {options ? "Tải lại gợi ý" : "Tải chuyên mục, thẻ và liên kết"}
        </button>
        {error && <p role="alert">{error}</p>}
        {options &&
          termFields.map((field) => {
            const selected = value[field] ?? [];
            const items = [...options[field]].sort(
              (a, b) => Number(!!b.suggested) - Number(!!a.suggested),
            );
            return (
              <fieldset
                key={field}
                className="publication-stack"
                disabled={disabled || loading}
              >
                <legend>{field === "categories" ? "Chuyên mục" : "Thẻ"}</legend>
                {options.errors[field] && (
                  <p role="status">{options.errors[field]}</p>
                )}
                {!items.length && !options.errors[field] && (
                  <p>Không có mục để chọn.</p>
                )}
                {items.map((item) => {
                  const checked = selected.some((term) => term.id === item.id);
                  return (
                    <label className="publication-metadata-check" key={item.id}>
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={!checked && selected.length >= 12}
                        onChange={() =>
                          onChange({
                            ...value,
                            [field]: checked
                              ? selected.filter((term) => term.id !== item.id)
                              : [...selected, item],
                          })
                        }
                      />
                      {item.name}
                      {item.suggested && " (gợi ý)"}
                    </label>
                  );
                })}
              </fieldset>
            );
          })}
        {options && (
          <LinkOptions
            options={options.links}
            value={value}
            onChange={onChange}
            disabled={disabled || loading}
          />
        )}
      </div>
    </details>
  );
}
