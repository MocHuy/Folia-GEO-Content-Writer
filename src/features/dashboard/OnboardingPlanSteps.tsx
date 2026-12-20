import { useId, useState, type KeyboardEvent } from "react";
import {
  Check,
  Globe2,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";

export interface OnboardingBrandState {
  name: string;
  description: string;
  audience: string;
  voice: string;
  tagline: string;
  forbidden: string;
}

export interface OnboardingPersonaRow {
  key: number;
  name: string;
  need: string;
}

export type SetupPhase =
  | "idle"
  | "creating_room"
  | "generating_prompts"
  | "deduping_prompts"
  | "done"
  | "needs_review"
  | "error";

export const MAX_ONBOARDING_TOPICS = 3;
export const MIN_ONBOARDING_PERSONAS = 2;
export const MAX_ONBOARDING_PERSONAS = 20;
export const MAX_ONBOARDING_COMPETITORS = 10;

export function BrandReviewStep({
  name,
  website,
  brand,
  editing,
  busy,
  error,
  onNameChange,
  onWebsiteChange,
  onBrandChange,
  onToggleEdit,
}: {
  name: string;
  website: string;
  brand: OnboardingBrandState;
  editing: boolean;
  busy: boolean;
  error: string;
  onNameChange: (value: string) => void;
  onWebsiteChange: (value: string) => void;
  onBrandChange: (next: OnboardingBrandState) => void;
  onToggleEdit: (next: boolean) => void;
}) {
  if (!editing) {
    return (
      <div className="onboarding-summary-card">
        <div className="onboarding-card-bar">
          <span className="onboarding-card-note">
            Hồ sơ đã phác thảo, kiểm tra nhanh trước khi tạo chân dung khách hàng.
          </span>
          <button
            type="button"
            className="button button-secondary onboarding-mini-btn"
            disabled={busy}
            onClick={() => onToggleEdit(true)}
          >
            <Pencil size={13} aria-hidden="true" />
            Chỉnh sửa
          </button>
        </div>

        <dl className="onboarding-summary-grid">
          <div className="onboarding-summary-pair">
            <div className="onboarding-summary-item">
              <dt>Tên tòa soạn</dt>
              <dd>{name.trim() || <span className="onboarding-empty">Chưa có</span>}</dd>
            </div>
            <div className="onboarding-summary-item">
              <dt>Tên thương hiệu</dt>
              <dd>{brand.name.trim() || <span className="onboarding-empty">Chưa có</span>}</dd>
            </div>
          </div>

          <div className="onboarding-summary-item">
            <dt>Website</dt>
            <dd>
              {website.trim() ? (
                <span className="onboarding-summary-url">
                  <Globe2 size={13} aria-hidden="true" />
                  <span>{website.trim()}</span>
                </span>
              ) : (
                <span className="onboarding-empty">Chưa có</span>
              )}
            </dd>
          </div>

          <div className="onboarding-summary-item">
            <dt>Giới thiệu thương hiệu</dt>
            <dd className="onboarding-summary-text">
              {brand.description.trim() || <span className="onboarding-empty">Chưa có</span>}
            </dd>
          </div>

          <div className="onboarding-summary-pair">
            <div className="onboarding-summary-item">
              <dt>Giọng văn</dt>
              <dd>{brand.voice.trim() || <span className="onboarding-empty">Chưa có</span>}</dd>
            </div>
            <div className="onboarding-summary-item">
              <dt>Độc giả mục tiêu</dt>
              <dd>{brand.audience.trim() || <span className="onboarding-empty">Chưa có</span>}</dd>
            </div>
          </div>

          <div className="onboarding-summary-pair onboarding-summary-extra">
            <div className="onboarding-summary-item">
              <dt>Thông điệp thương hiệu</dt>
              <dd>{brand.tagline.trim() || <span className="onboarding-empty">Chưa có</span>}</dd>
            </div>
            <div className="onboarding-summary-item">
              <dt>Từ và khẳng định không sử dụng</dt>
              <dd>{brand.forbidden.trim() || <span className="onboarding-empty">Chưa có</span>}</dd>
            </div>
          </div>
        </dl>

        {error && (
          <p className="error-inline" role="alert">
            {error}
          </p>
        )}
      </div>
    );
  }

  return (
    <fieldset disabled={busy} className="onboarding-review-card">
      <legend className="sr-only">Chỉnh sửa hồ sơ thương hiệu</legend>
      <div className="onboarding-card-bar">
        <span className="onboarding-card-note">Đang chỉnh sửa thông tin cơ bản</span>
        <button
          type="button"
          className="button button-secondary onboarding-mini-btn"
          onClick={() => onToggleEdit(false)}
        >
          <Check size={13} aria-hidden="true" />
          Xong
        </button>
      </div>

      <div className="onboarding-review-group">
        <div className="onboarding-form-row">
          <label className="onboarding-field">
            <span>Tên tòa soạn</span>
            <input
              value={name}
              onChange={(event) => onNameChange(event.target.value)}
              placeholder="Ví dụ: Bàn biên tập Hiên Trà"
              maxLength={80}
              required
            />
          </label>
          <label className="onboarding-field">
            <span>Tên thương hiệu</span>
            <input
              value={brand.name}
              onChange={(event) => onBrandChange({ ...brand, name: event.target.value })}
              placeholder="Ví dụ: Hiên Trà"
              minLength={2}
              maxLength={80}
              required
            />
          </label>
        </div>

        <label className="onboarding-field">
          <span>
            Website <small>(tuỳ chọn)</small>
          </span>
          <div className="onboarding-input-icon">
            <Globe2 size={14} aria-hidden="true" />
            <input
              type="url"
              value={website}
              onChange={(event) => onWebsiteChange(event.target.value)}
              placeholder="https://…"
              maxLength={500}
            />
          </div>
        </label>
      </div>

      <div className="onboarding-review-group">
        <div className="onboarding-field">
          <label htmlFor="onboarding-brand-description">Giới thiệu thương hiệu</label>
          <textarea
            id="onboarding-brand-description"
            rows={3}
            minLength={10}
            maxLength={2000}
            value={brand.description}
            onChange={(event) => onBrandChange({ ...brand, description: event.target.value })}
            required
          />
        </div>

        <div className="onboarding-field">
          <label htmlFor="onboarding-brand-voice">Giọng văn</label>
          <textarea
            id="onboarding-brand-voice"
            rows={2}
            value={brand.voice}
            onChange={(event) => onBrandChange({ ...brand, voice: event.target.value })}
            placeholder="Ví dụ: Gần gũi, nhẹ nhàng"
            minLength={5}
            maxLength={1000}
            required
          />
        </div>

        <div className="onboarding-field">
          <label htmlFor="onboarding-brand-audience">Độc giả mục tiêu</label>
          <textarea
            id="onboarding-brand-audience"
            rows={2}
            minLength={5}
            maxLength={1000}
            value={brand.audience}
            onChange={(event) => onBrandChange({ ...brand, audience: event.target.value })}
            placeholder="Ví dụ: Người trẻ thích tự pha trà thảo mộc tại nhà."
            required
          />
        </div>
      </div>

      <details className="onboarding-extra-fields">
        <summary>Thông tin bổ sung (thông điệp, từ tránh dùng)</summary>
        <div className="onboarding-extra-body">
          <label className="onboarding-field">
            <span>Thông điệp thương hiệu</span>
            <input
              maxLength={160}
              value={brand.tagline}
              onChange={(event) => onBrandChange({ ...brand, tagline: event.target.value })}
            />
          </label>
          <label className="onboarding-field">
            <span>Từ và khẳng định không sử dụng</span>
            <input
              maxLength={500}
              value={brand.forbidden}
              onChange={(event) => onBrandChange({ ...brand, forbidden: event.target.value })}
            />
          </label>
        </div>
      </details>

      {error && (
        <p className="error-inline" role="alert">
          {error}
        </p>
      )}
    </fieldset>
  );
}

export function PersonasStep({
  rows,
  competitors,
  editing,
  loading,
  busy,
  planError,
  suggestingPersonaKey,
  onToggleEdit,
  onEdit,
  onAdd,
  onRemove,
  onSuggestPersona,
  onAddCompetitor,
  onRemoveCompetitor,
  onRegenerate,
}: {
  rows: OnboardingPersonaRow[];
  competitors: string[];
  editing: boolean;
  loading: boolean;
  busy: boolean;
  planError: string;
  suggestingPersonaKey: number | null;
  onToggleEdit: (next: boolean) => void;
  onEdit: (key: number, field: "name" | "need", value: string) => void;
  onAdd: () => void;
  onRemove: (key: number) => void;
  onSuggestPersona: (key: number) => void;
  onAddCompetitor: (name: string) => void;
  onRemoveCompetitor: (name: string) => void;
  onRegenerate: () => void;
}) {
  const id = useId();
  const [competitorDraft, setCompetitorDraft] = useState("");
  const incomplete = rows.filter((row) => !row.name.trim() || !row.need.trim()).length;

  function commitCompetitor() {
    const clean = competitorDraft.trim().replace(/\s+/g, " ");
    if (!clean) return;
    onAddCompetitor(clean);
    setCompetitorDraft("");
  }

  function handleCompetitorKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.preventDefault();
      commitCompetitor();
    }
  }

  if (loading) {
    return (
      <div className="onboarding-progress-box" role="status" aria-live="polite">
        <div className="onboarding-inline-loading">
          <Loader2 size={15} className="onboarding-spin" aria-hidden="true" />
          <span>Đang gợi ý chân dung khách hàng và đối thủ từ hồ sơ thương hiệu…</span>
        </div>
      </div>
    );
  }

  if (!editing) {
    return (
      <div className="onboarding-summary-card">
        <div className="onboarding-card-bar">
          <span className="onboarding-card-note">
            AI đã phác thảo chân dung khách hàng và đối thủ tham chiếu.
          </span>
          <div className="onboarding-card-actions">
            <button
              type="button"
              className="button button-secondary onboarding-mini-btn"
              disabled={busy || loading}
              onClick={onRegenerate}
            >
              <RefreshCw size={12} aria-hidden="true" />
              Gợi ý lại
            </button>
            <button
              type="button"
              className="button button-secondary onboarding-mini-btn"
              disabled={busy}
              onClick={() => onToggleEdit(true)}
            >
              <Pencil size={13} aria-hidden="true" />
              Chỉnh sửa
            </button>
          </div>
        </div>

        {planError && (
          <p className="onboarding-soft-notice" role="status">
            {planError}
          </p>
        )}

        {incomplete > 0 && <p className="onboarding-soft-notice" role="status">
          Còn {incomplete} chân dung thiếu tên hoặc nhu cầu. Bấm Chỉnh sửa để bổ sung trước khi tiếp tục.
        </p>}

        <dl className="onboarding-persona-summary">
          {rows.map((row, index) => (
            <div key={row.key} className="onboarding-persona-summary-item">
              <dt>Chân dung {index + 1}</dt>
              <dd className="onboarding-persona-summary-name">{row.name.trim() || "Chưa nhập tên"}</dd>
              <dd className="onboarding-persona-summary-need">{row.need.trim() || "Chưa nhập nhu cầu"}</dd>
            </div>
          ))}
        </dl>

        <div className="onboarding-summary-extra onboarding-summary-item">
          <dt>Đối thủ cạnh tranh</dt>
          <dd>
            {competitors.length > 0 ? (
              <div className="onboarding-inline-chips">
                {competitors.map((item) => (
                  <span key={item} className="onboarding-readonly-chip">
                    {item}
                  </span>
                ))}
              </div>
            ) : (
              <span className="onboarding-empty">
                Chưa có (bấm Chỉnh sửa để thêm ít nhất 1 đối thủ cho bước sinh câu hỏi)
              </span>
            )}
          </dd>
        </div>

        <div className="onboarding-persona-foot">
          <button
            type="button"
            className="button button-secondary onboarding-mini-btn"
            disabled={busy || rows.length >= MAX_ONBOARDING_PERSONAS}
            onClick={() => {
              onToggleEdit(true);
              onAdd();
            }}
          >
            <Plus size={13} aria-hidden="true" />
            Thêm chân dung
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="onboarding-review-card onboarding-personas-card">
      <div className="onboarding-card-bar">
        <span className="onboarding-card-note">
          Cần ít nhất {MIN_ONBOARDING_PERSONAS} chân dung và 1 đối thủ cạnh tranh.
        </span>
        <div className="onboarding-card-actions">
          <button
            type="button"
            className="button button-secondary onboarding-mini-btn"
            disabled={busy || loading}
            onClick={onRegenerate}
          >
            <RefreshCw size={12} aria-hidden="true" />
            Gợi ý lại
          </button>
          <button
            type="button"
            className="button button-secondary onboarding-mini-btn"
            disabled={busy}
            onClick={() => onToggleEdit(false)}
          >
            <Check size={13} aria-hidden="true" />
            Thoát chỉnh sửa
          </button>
        </div>
      </div>

      {planError && (
        <p className="onboarding-soft-notice" role="status">
          {planError}
        </p>
      )}

      <div className="onboarding-persona-list">
        {rows.map((row, index) => {
          const suggestingThis = suggestingPersonaKey === row.key;
          return (
            <fieldset
              className="onboarding-persona-item"
              key={row.key}
              disabled={busy || suggestingThis}
            >
              <div className="onboarding-persona-head">
                <legend>Chân dung {index + 1}</legend>
                <div className="onboarding-persona-head-actions">
                  <button
                    type="button"
                    className="onboarding-persona-suggest-btn"
                    disabled={busy || suggestingPersonaKey !== null}
                    onClick={() => onSuggestPersona(row.key)}
                  >
                    {suggestingThis ? (
                      <>
                        <Loader2 size={12} className="onboarding-spin" aria-hidden="true" />
                        <span>Đang gợi ý…</span>
                      </>
                    ) : (
                      <>
                        <Sparkles size={12} aria-hidden="true" />
                        <span>Gợi ý</span>
                      </>
                    )}
                  </button>
                  {rows.length > MIN_ONBOARDING_PERSONAS && (
                    <button
                      type="button"
                      className="onboarding-icon-remove"
                      aria-label={`Xóa chân dung ${index + 1}`}
                      onClick={() => onRemove(row.key)}
                    >
                      <Trash2 size={13} aria-hidden="true" />
                      <span>Xóa</span>
                    </button>
                  )}
                </div>
              </div>

              <div className="onboarding-field">
                <label htmlFor={`${id}-name-${row.key}`}>Tên hoặc nhãn chân dung</label>
                <input
                  id={`${id}-name-${row.key}`}
                  maxLength={200}
                  value={row.name}
                  placeholder="Ví dụ: Lan, nhân viên văn phòng"
                  onChange={(event) => onEdit(row.key, "name", event.target.value)}
                  required
                />
              </div>

              <div className="onboarding-field">
                <label htmlFor={`${id}-need-${row.key}`}>Nhu cầu</label>
                <textarea
                  id={`${id}-need-${row.key}`}
                  rows={2}
                  maxLength={2000}
                  value={row.need}
                  placeholder="Ví dụ: Cần sản phẩm dễ dùng hằng ngày, giá hợp lý."
                  onChange={(event) => onEdit(row.key, "need", event.target.value)}
                  required
                />
              </div>
            </fieldset>
          );
        })}
      </div>

      <div className="onboarding-persona-foot">
        <button
          type="button"
          className="button button-secondary onboarding-mini-btn"
          disabled={busy || rows.length >= MAX_ONBOARDING_PERSONAS}
          onClick={onAdd}
        >
          <Plus size={13} aria-hidden="true" />
          Thêm chân dung
        </button>
        {incomplete > 0 && (
          <span className="onboarding-inline-hint">
            Còn {incomplete} chân dung thiếu tên hoặc nhu cầu.
          </span>
        )}
      </div>

      <div className="onboarding-competitors-section">
        <label htmlFor={`${id}-competitor`} className="onboarding-field-title">
          Đối thủ cạnh tranh
        </label>
        <p className="onboarding-topic-hint">
          Tên AI gợi ý là đối thủ giả lập, không phải doanh nghiệp có thật. Thay bằng đối thủ thật nếu bạn muốn đo với họ.
        </p>
        <div className="onboarding-topic-input-row">
          <input
            id={`${id}-competitor`}
            type="text"
            className="onboarding-topic-input"
            value={competitorDraft}
            maxLength={120}
            disabled={busy || competitors.length >= MAX_ONBOARDING_COMPETITORS}
            onChange={(event) => setCompetitorDraft(event.target.value)}
            onKeyDown={handleCompetitorKeyDown}
            placeholder="Nhập tên đối thủ rồi nhấn Enter…"
          />
          <button
            type="button"
            className="button button-secondary onboarding-topic-add"
            disabled={busy || !competitorDraft.trim() || competitors.length >= MAX_ONBOARDING_COMPETITORS}
            onClick={commitCompetitor}
          >
            <Plus size={13} aria-hidden="true" />
            Thêm
          </button>
        </div>
        {competitors.length > 0 ? (
          <ul className="onboarding-custom-topics" aria-label="Danh sách đối thủ cạnh tranh">
            {competitors.map((item) => (
              <li key={item} className="onboarding-topic-tag">
                <span>{item}</span>
                <button
                  type="button"
                  className="onboarding-topic-tag-remove"
                  disabled={busy}
                  aria-label={`Xóa đối thủ ${item}`}
                  onClick={() => onRemoveCompetitor(item)}
                >
                  <X size={12} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="onboarding-topic-hint">
            Cần ít nhất 1 đối thủ để bước sinh câu hỏi tạo đủ nhóm câu điều hướng.
          </p>
        )}
      </div>
    </div>
  );
}

export function TopicsStep({
  suggestedTopics,
  selectedSuggested,
  customTopics,
  draft,
  loading,
  loadError,
  error,
  busy,
  onToggleSuggested,
  onDraftChange,
  onCommitDraft,
  onRemoveCustom,
  onRegenerate,
}: {
  suggestedTopics: string[];
  selectedSuggested: string[];
  customTopics: string[];
  draft: string;
  loading: boolean;
  loadError: string;
  error: string;
  busy: boolean;
  onToggleSuggested: (topic: string) => void;
  onDraftChange: (value: string) => void;
  onCommitDraft: () => void;
  onRemoveCustom: (topic: string) => void;
  onRegenerate: () => void;
}) {
  const inputId = useId();
  const totalSelected = selectedSuggested.length + customTopics.length;
  const isFull = totalSelected >= MAX_ONBOARDING_TOPICS;

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.preventDefault();
      if (!isFull && draft.trim()) {
        onCommitDraft();
      }
    }
  }

  if (loading) {
    return (
      <div className="onboarding-progress-box" role="status" aria-live="polite">
        <div className="onboarding-inline-loading">
          <Loader2 size={15} className="onboarding-spin" aria-hidden="true" />
          <span>Đang gợi ý chủ đề trọng tâm theo chân dung khách hàng…</span>
        </div>
      </div>
    );
  }

  return (
    <div className="onboarding-summary-card onboarding-topic-card">
      <div className="onboarding-card-bar">
        <span className="onboarding-topic-prompt">
          Hãy chọn hoặc nhập chủ đề của bạn
        </span>
        <div className="onboarding-card-actions">
          <button
            type="button"
            className="button button-secondary onboarding-mini-btn"
            disabled={busy || loading}
            onClick={onRegenerate}
          >
            <RefreshCw size={12} aria-hidden="true" />
            Gợi ý lại
          </button>
          <span className={`onboarding-topic-counter${totalSelected > 0 ? " is-ready" : ""}`}>
            {totalSelected}/{MAX_ONBOARDING_TOPICS} chủ đề
          </span>
        </div>
      </div>

      {loadError && (
        <p className="onboarding-soft-notice" role="status">
          {loadError}
        </p>
      )}

      {suggestedTopics.length > 0 && (
        <div className="onboarding-topic-block">
          <span className="onboarding-topic-sublabel">
            <Sparkles size={12} aria-hidden="true" />
            Chọn nhanh từ gợi ý AI
          </span>
          <div className="onboarding-topic-options" role="group" aria-label="Chủ đề AI gợi ý">
            {suggestedTopics.map((topic) => {
              const selected = selectedSuggested.includes(topic);
              const disabled = busy || (!selected && isFull);
              return (
                <button
                  key={topic}
                  type="button"
                  className={`onboarding-topic-option${selected ? " is-selected" : ""}`}
                  aria-pressed={selected}
                  disabled={disabled}
                  onClick={() => onToggleSuggested(topic)}
                >
                  <span className="onboarding-topic-check" aria-hidden="true">
                    {selected && <Check size={11} strokeWidth={3} />}
                  </span>
                  <span className="onboarding-topic-option-text">{topic}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="onboarding-topic-block onboarding-topic-manual">
        <label htmlFor={inputId} className="onboarding-topic-sublabel">
          Hoặc nhập chủ đề riêng
        </label>
        <div className="onboarding-topic-input-row">
          <input
            id={inputId}
            type="text"
            className="onboarding-topic-input"
            value={draft}
            maxLength={160}
            disabled={busy || isFull}
            onChange={(event) => onDraftChange(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              isFull
                ? "Đã đủ 3/3 chủ đề, bỏ bớt để nhập thêm"
                : "Nhập chủ đề rồi nhấn Enter…"
            }
          />
          <button
            type="button"
            className="button button-secondary onboarding-topic-add"
            disabled={busy || isFull || !draft.trim()}
            onClick={onCommitDraft}
          >
            <Plus size={13} aria-hidden="true" />
            Thêm
          </button>
        </div>

        {customTopics.length > 0 && (
          <ul className="onboarding-custom-topics" aria-label="Chủ đề đã nhập thủ công">
            {customTopics.map((topic) => (
              <li key={topic} className="onboarding-topic-tag">
                <span>{topic}</span>
                <button
                  type="button"
                  className="onboarding-topic-tag-remove"
                  disabled={busy}
                  aria-label={`Xóa chủ đề ${topic}`}
                  onClick={() => onRemoveCustom(topic)}
                >
                  <X size={12} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}

        <p className="onboarding-topic-hint">
          {isFull
            ? "Đã chọn đủ 3/3 chủ đề. Bỏ chọn hoặc bấm × để đổi chủ đề khác."
            : "Chọn từ gợi ý ở trên hoặc nhập chủ đề rồi nhấn Enter (tối đa 3 chủ đề)."}
        </p>

        {error && (
          <p className="error-inline" role="alert">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}

export function PromptSetupStep({
  phase,
  topics,
  promptCount,
  error,
  roomCreated,
}: {
  phase: SetupPhase;
  topics: string[];
  promptCount: number;
  error: string;
  roomCreated: boolean;
}) {
  const phaseOrder: Record<SetupPhase, number> = {
    idle: 0,
    creating_room: 1,
    generating_prompts: 2,
    deduping_prompts: 3,
    needs_review: 4,
    done: 4,
    error: 0,
  };
  const currentOrder = phaseOrder[phase];

  function stateOf(stepIndex: number): "done" | "active" | "pending" {
    if (phase === "done" || phase === "needs_review") return "done";
    if (phase === "error") {
      if (stepIndex === 1 && roomCreated) return "done";
      if (stepIndex === 2 && promptCount > 0) return "done";
      return "pending";
    }
    if (currentOrder > stepIndex) return "done";
    if (currentOrder === stepIndex) return "active";
    return "pending";
  }

  const roomState = stateOf(1);
  const genState = stateOf(2);
  const dedupState = stateOf(3);

  return (
    <div className="onboarding-progress-box" role="status" aria-live="polite">
      <ul className="onboarding-substeps">
        <li className={`is-${roomState}`}>
          <span className="onboarding-sub-marker" aria-hidden="true">
            {roomState === "active" ? (
              <Loader2 size={11} className="onboarding-spin" />
            ) : roomState === "done" ? (
              <Check size={11} strokeWidth={2.5} />
            ) : null}
          </span>
          <div className="onboarding-sub-content">
            <span className="onboarding-sub-title">
              {roomState === "done"
                ? "Đã tạo tòa soạn và lưu hồ sơ thương hiệu"
                : "Tạo tòa soạn và lưu hồ sơ thương hiệu"}
            </span>
          </div>
        </li>

        <li className={`is-${genState}`}>
          <span className="onboarding-sub-marker" aria-hidden="true">
            {genState === "active" ? (
              <Loader2 size={11} className="onboarding-spin" />
            ) : genState === "done" ? (
              <Check size={11} strokeWidth={2.5} />
            ) : null}
          </span>
          <div className="onboarding-sub-content">
            <span className="onboarding-sub-title">
              {genState === "done" && promptCount > 0
                ? `Đã sinh ${promptCount} câu hỏi khách hàng`
                : `Sinh bộ câu hỏi mục tiêu cho ${topics.length} chủ đề`}
            </span>
          </div>
        </li>

        <li className={`is-${dedupState}`}>
          <span className="onboarding-sub-marker" aria-hidden="true">
            {dedupState === "active" ? (
              <Loader2 size={11} className="onboarding-spin" />
            ) : dedupState === "done" ? (
              <Check size={11} strokeWidth={2.5} />
            ) : null}
          </span>
          <div className="onboarding-sub-content">
            <span className="onboarding-sub-title">
              {phase === "done"
                ? "Đã kiểm tra quy tắc và lưu bộ câu hỏi"
                : phase === "needs_review"
                  ? "Đã lưu bộ câu hỏi, cần rà soát thêm vài cặp câu trùng trong tòa soạn"
                  : "Kiểm tra quy tắc và lọc trùng ngữ nghĩa"}
            </span>
          </div>
        </li>
      </ul>
      {(genState === "active" || dedupState === "active") && (
        <p className="onboarding-topic-hint">Giữ trang này mở đến khi lọc trùng xong; tải lại trang sẽ làm mất bộ đang sinh.</p>
      )}

      {error && (
        <div className="onboarding-setup-error">
          <p className="error-inline" role="alert">
            {error}
          </p>
          {roomCreated && (
            <p className="onboarding-setup-reassure">
              Tòa soạn và hồ sơ thương hiệu đã được lưu. Bạn có thể thử lại hoặc vào tòa soạn trước rồi sinh câu hỏi sau.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
