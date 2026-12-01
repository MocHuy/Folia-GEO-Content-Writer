import { useState, type FormEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  Globe2,
  Loader2,
} from "lucide-react";
import { post } from "../../api";
import type { Newsroom } from "../newsrooms/types";
import { newsroomWebsite } from "../../app/newsroomIdentity";
import "./onboarding.css";

interface NewsroomSuggestion {
  name: string;
  brand: { name: string; description: string; audience: string; voice: string };
  sourceUrl: string;
  origin: "fixture" | "provider";
}

const VOICE_PRESETS = [
  "Gần gũi, nhẹ nhàng",
  "Chuyên sâu, rõ ràng",
  "Trẻ trung, súc tích",
];

type Step = 1 | 2 | 3;

export default function NewsroomOnboarding({
  isFirstTime,
  onCancel,
  onCreated,
  navigate,
}: {
  isFirstTime: boolean;
  onCancel?: () => void;
  onCreated: (room: Newsroom) => void;
  navigate: (hash: string) => void;
}) {
  const [step, setStep] = useState<Step>(1);
  const [website, setWebsite] = useState("");
  const [name, setName] = useState("");
  const [brand, setBrand] = useState({
    name: "",
    description: "",
    audience: "",
    voice: "",
    tagline: "",
    forbidden: "",
  });
  const [suggestion, setSuggestion] = useState<NewsroomSuggestion>();
  const [manualMode, setManualMode] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const canSuggest = !!website.trim();
  const parsedWebsite = newsroomWebsite(website);
  const previewTitle = brand.name.trim() || name.trim() || parsedWebsite?.hostname || "";

  async function runSuggest() {
    if (!canSuggest || step === 2 || busy) return;
    setError("");
    setManualMode(false);
    setSuggestion(undefined);
    setStep(2);
    try {
      const result = await post<NewsroomSuggestion>("/newsrooms/suggest", {
        name,
        brandName: brand.name,
        description: brand.description,
        audience: brand.audience,
        voice: brand.voice,
        website,
      });
      setName(result.name);
      setBrand((current) => ({ ...current, ...result.brand }));
      setSuggestion(result);
      setStep(3);
    } catch (cause) {
      setError((cause as Error).message);
      setStep(1);
    }
  }

  function startManual() {
    setError("");
    setSuggestion(undefined);
    setManualMode(true);
    setStep(3);
  }

  function handleContinue() {
    if (canSuggest) {
      void runSuggest();
    } else {
      startManual();
    }
  }

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      const room = await post<Newsroom>("/newsrooms", {
        name,
        brand: { ...brand, website },
      });
      onCreated(room);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const step1Summary =
    parsedWebsite?.hostname ||
    (brand.description.trim().length > 48
      ? `${brand.description.trim().slice(0, 48)}…`
      : brand.description.trim()) ||
    "Điền thủ công";

  return (
    <div className="onboarding-layout">
      <section className="onboarding-rail-panel" aria-labelledby="onboarding-title">
        {onCancel && (
          <button
            type="button"
            className="onboarding-back"
            onClick={onCancel}
            disabled={step === 2 || busy}
          >
            <ArrowLeft size={14} aria-hidden="true" /> Quay lại trang chủ
          </button>
        )}

        <header className="onboarding-head">
          <p className="onboarding-eyebrow">
            {isFirstTime ? "Thiết lập tòa soạn đầu tiên" : "Tạo tòa soạn mới"}
          </p>
          <h2 id="onboarding-title">
            {isFirstTime ? "Bắt đầu với thương hiệu của bạn" : "Khởi tạo một tòa soạn mới"}
          </h2>
          <p className="onboarding-lead">
            Nhập địa chỉ website — Folia sẽ phác thảo hồ sơ thương hiệu để mọi bài
            viết đều có giọng văn và căn cứ nhất quán.
          </p>
        </header>

        <ol className="onboarding-steps">
          {/* Step 1 */}
          <li className={`onboarding-step${step === 1 ? " is-active" : " is-done"}`}>
            <span className="onboarding-marker" aria-hidden="true">
              {step > 1 ? <Check size={13} strokeWidth={2.4} /> : "1"}
            </span>
            <div className="onboarding-step-body">
              <div className="onboarding-step-head">
                <h3>Thông tin ban đầu</h3>
                {step === 3 && (
                  <button
                    type="button"
                    className="text-link onboarding-edit-step"
                    onClick={() => {
                      setError("");
                      setStep(1);
                    }}
                    disabled={busy}
                  >
                    Sửa
                  </button>
                )}
              </div>

              {step > 1 ? (
                <p className="onboarding-step-summary">{step1Summary}</p>
              ) : (
                <div className="onboarding-step-content">
                  <label className="onboarding-field">
                    <span>Website thương hiệu <small>(tuỳ chọn)</small></span>
                    <div className="onboarding-input-icon">
                      <Globe2 size={15} aria-hidden="true" />
                      <input
                        type="url"
                        value={website}
                        onChange={(event) => setWebsite(event.target.value)}
                        onKeyDown={(event) => {
                          if (event.key === "Enter") {
                            event.preventDefault();
                            handleContinue();
                          }
                        }}
                        placeholder="https://hientrablog.wordpress.com"
                        maxLength={500}
                        autoFocus
                      />
                    </div>
                  </label>

                  <div className="onboarding-presets" aria-label="Gợi ý giọng văn nhanh">
                    <span className="onboarding-presets-label">Giọng văn:</span>
                    {VOICE_PRESETS.map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        className={`onboarding-chip${brand.voice === preset ? " is-selected" : ""}`}
                        onClick={() =>
                          setBrand({
                            ...brand,
                            voice: brand.voice === preset ? "" : preset,
                          })
                        }
                      >
                        {preset}
                      </button>
                    ))}
                  </div>

                  {error && (
                    <p className="error-inline" role="alert">
                      {error}
                    </p>
                  )}

                  <div className="onboarding-step-actions">
                    <button
                      type="button"
                      className="button button-primary"
                      onClick={handleContinue}
                    >
                      Tiếp tục
                      <ArrowRight size={15} aria-hidden="true" />
                    </button>
                  </div>
                </div>
              )}
            </div>
          </li>

          {/* Step 2 */}
          <li
            className={`onboarding-step${step === 2 ? " is-active" : step > 2 ? " is-done" : " is-pending"
              }`}
          >
            <span className="onboarding-marker" aria-hidden="true">
              {step === 2 ? (
                <Loader2 size={13} className="onboarding-spin" />
              ) : step > 2 ? (
                <Check size={13} strokeWidth={2.4} />
              ) : (
                "2"
              )}
            </span>
            <div className="onboarding-step-body">
              <div className="onboarding-step-head">
                <h3>Phác thảo hồ sơ thương hiệu</h3>
              </div>

              {step === 2 && (
                <div className="onboarding-progress-card" role="status">
                  <p>
                    {parsedWebsite
                      ? `Đang đọc thông tin từ ${parsedWebsite.hostname} và phác thảo giọng văn, độc giả…`
                      : "Đang phân tích mô tả để phác thảo tên tòa soạn, giọng văn và độc giả…"}
                  </p>
                </div>
              )}

              {step === 3 && (
                <p className="onboarding-step-summary">
                  {manualMode
                    ? "Tự điền trực tiếp"
                    : suggestion?.origin === "fixture"
                      ? "Gợi ý từ dữ liệu mẫu — bạn có thể chỉnh lại trước khi tạo"
                      : "Đã điền gợi ý vào hồ sơ — bạn có thể chỉnh lại trước khi tạo"}
                  {suggestion?.sourceUrl && (
                    <>
                      {" · "}
                      <a href={suggestion.sourceUrl} target="_blank" rel="noreferrer">
                        Website đã tham khảo
                      </a>
                    </>
                  )}
                </p>
              )}
            </div>
          </li>

          {/* Step 3 */}
          <li className={`onboarding-step${step === 3 ? " is-active" : " is-pending"}`}>
            <span className="onboarding-marker" aria-hidden="true">
              3
            </span>
            <div className="onboarding-step-body">
              <div className="onboarding-step-head">
                <h3>Xem lại &amp; tạo tòa soạn</h3>
              </div>

              {step === 3 && (
                <form className="onboarding-review-form" onSubmit={handleCreate}>
                  <fieldset disabled={busy}>
                    <legend className="sr-only">Xác nhận hồ sơ thương hiệu</legend>
                    <div className="onboarding-form-row">
                      <label className="onboarding-field">
                        <span>Tên tòa soạn</span>
                        <input
                          value={name}
                          onChange={(event) => setName(event.target.value)}
                          placeholder="Ví dụ: Bàn biên tập Hiên Trà"
                          maxLength={80}
                          required
                        />
                      </label>
                      <label className="onboarding-field">
                        <span>Tên thương hiệu</span>
                        <input
                          value={brand.name}
                          onChange={(event) =>
                            setBrand({ ...brand, name: event.target.value })
                          }
                          placeholder="Ví dụ: Hiên Trà"
                          minLength={2}
                          maxLength={80}
                          required
                        />
                      </label>
                    </div>

                    <label className="onboarding-field">
                      <span>Giới thiệu thương hiệu</span>
                      <textarea
                        rows={2}
                        minLength={10}
                        maxLength={2000}
                        value={brand.description}
                        onChange={(event) =>
                          setBrand({ ...brand, description: event.target.value })
                        }
                        required
                      />
                    </label>

                    <div className="onboarding-form-row">
                      <label className="onboarding-field">
                        <span>Giọng văn</span>
                        <input
                          value={brand.voice}
                          onChange={(event) =>
                            setBrand({ ...brand, voice: event.target.value })
                          }
                          placeholder="Ví dụ: Gần gũi, nhẹ nhàng"
                          minLength={5}
                          maxLength={1000}
                          required
                        />
                      </label>
                      <label className="onboarding-field">
                        <span>Website <small>(tuỳ chọn)</small></span>
                        <input
                          type="url"
                          value={website}
                          onChange={(event) => setWebsite(event.target.value)}
                          placeholder="https://..."
                          maxLength={500}
                        />
                      </label>
                    </div>

                    <label className="onboarding-field">
                      <span>Độc giả mục tiêu</span>
                      <textarea
                        rows={2}
                        minLength={5}
                        maxLength={1000}
                        value={brand.audience}
                        onChange={(event) =>
                          setBrand({ ...brand, audience: event.target.value })
                        }
                        placeholder="Ví dụ: Người trẻ thích tự pha trà thảo mộc tại nhà."
                        required
                      />
                    </label>

                    <details className="newsroom-brand-fields">
                      <summary>Thông tin bổ sung (thông điệp, từ tránh dùng)</summary>
                      <label className="onboarding-field">
                        <span>Thông điệp thương hiệu</span>
                        <input
                          maxLength={160}
                          value={brand.tagline}
                          onChange={(event) =>
                            setBrand({ ...brand, tagline: event.target.value })
                          }
                        />
                      </label>
                      <label className="onboarding-field">
                        <span>Từ và khẳng định không sử dụng</span>
                        <input
                          maxLength={500}
                          value={brand.forbidden}
                          onChange={(event) =>
                            setBrand({ ...brand, forbidden: event.target.value })
                          }
                        />
                      </label>
                    </details>

                    {error && (
                      <p className="error-inline" role="alert">
                        {error}
                      </p>
                    )}

                    <div className="onboarding-step-actions">
                      <button
                        type="submit"
                        className="button button-primary"
                        disabled={busy}
                      >
                        {busy ? "Đang tạo tòa soạn…" : "Tạo tòa soạn & bắt đầu"}
                        <ArrowRight size={15} aria-hidden="true" />
                      </button>
                    </div>
                  </fieldset>
                </form>
              )}
            </div>
          </li>
        </ol>

        {isFirstTime && (
          <footer className="onboarding-collab-foot">
            <p>
              Được mời vào tòa soạn có sẵn? Chia sẻ tên tài khoản trong Hồ sơ để
              chủ tòa soạn gửi lời mời.
            </p>
            <div className="onboarding-collab-links">
              <button
                type="button"
                className="text-link"
                onClick={() => navigate("profile")}
              >
                Xem tên tài khoản
              </button>
              <span aria-hidden="true">·</span>
              <button
                type="button"
                className="text-link"
                onClick={() => navigate("sample")}
              >
                <BookOpen size={13} aria-hidden="true" /> Xem bài mẫu
              </button>
            </div>
          </footer>
        )}
      </section>

      <aside className="onboarding-preview-panel" aria-label="Xem trước hồ sơ thương hiệu">
        <div className="onboarding-preview-top">
          <span>Bản xem trước hồ sơ</span>
          <span className="onboarding-preview-rule" aria-hidden="true" />
        </div>

        <div className="onboarding-preview-card">
          <span className="onboarding-preview-badge">Chủ tòa soạn</span>
          <h3 className={previewTitle ? "" : "is-placeholder"}>
            {previewTitle || "Tòa soạn của bạn"}
          </h3>
          {parsedWebsite && (
            <p className="onboarding-preview-url">
              <Globe2 size={13} aria-hidden="true" /> {parsedWebsite.hostname}
            </p>
          )}
          <p className={`onboarding-preview-desc${brand.description.trim() ? "" : " is-placeholder"}`}>
            {brand.description.trim() ||
              "Giới thiệu ngắn về thương hiệu sẽ hiện ở đây sau bước phác thảo hoặc khi bạn nhập."}
          </p>

          <dl className="onboarding-preview-meta">
            <div>
              <dt>Giọng văn</dt>
              <dd className={brand.voice.trim() ? "" : "is-placeholder"}>
                {brand.voice.trim() || "Chưa thiết lập"}
              </dd>
            </div>
            <div>
              <dt>Độc giả mục tiêu</dt>
              <dd className={brand.audience.trim() ? "" : "is-placeholder"}>
                {brand.audience.trim() || "Chưa thiết lập"}
              </dd>
            </div>
          </dl>
        </div>

        <ol className="onboarding-next-list" aria-label="Sau khi tạo tòa soạn">
          <li>
            <span>01</span>
            <div>
              <strong>Lưu nguồn tài liệu</strong>
              <p>Dựng kho tri thức có trích dẫn cho từng chủ đề.</p>
            </div>
          </li>
          <li>
            <span>02</span>
            <div>
              <strong>Viết bài chuẩn GEO</strong>
              <p>Lập dàn ý và soạn thảo theo đúng giọng thương hiệu.</p>
            </div>
          </li>
          <li>
            <span>03</span>
            <div>
              <strong>Kiểm chứng &amp; duyệt xuất bản</strong>
              <p>Đối chiếu số liệu và xác nhận rõ ràng trước khi đăng.</p>
            </div>
          </li>
        </ol>
      </aside>
    </div>
  );
}
