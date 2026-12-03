import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  ChevronRight,
  FileText,
  Globe2,
  Library,
  Loader2,
  ShieldCheck,
} from "lucide-react";
import { post, sessionExpiryHandler } from "../../api";
import BrandMark, { BrandName } from "../../BrandMark";
import type { Newsroom } from "../newsrooms/types";
import { newsroomWebsite } from "../../app/newsroomIdentity";
import { InvitationNotifications } from "../newsrooms/members/InvitationNotifications";
import "./onboarding.css";

interface DiscoveredSource {
  url: string;
  title: string;
  path: string;
}

interface NewsroomSuggestion {
  name: string;
  brand: { name: string; description: string; audience: string; voice: string };
  sourceUrl: string;
  sources?: DiscoveredSource[];
  origin: "fixture" | "provider";
}

interface ScanProgress {
  phase: "connecting" | "reading" | "drafting";
  mappedCount?: number;
  checkingPath?: string;
  checkedPages: DiscoveredSource[];
}

const VOICE_PRESETS = [
  "Gần gũi, nhẹ nhàng",
  "Chuyên sâu, rõ ràng",
  "Trẻ trung, súc tích",
];

type Step = 1 | 2 | 3;

const DECK_TOTAL = 4;

const GUIDE_SLIDES = [
  {
    id: "knowledge",
    step: "01",
    badge: "Kho tri thức",
    icon: Library,
    title: "Lưu nguồn tài liệu có trích dẫn",
    summary:
      "Tập hợp trang sản phẩm, tài liệu nội bộ và bài tham khảo đáng tin cậy để mọi khẳng định trong bài đều có nguồn đối chiếu.",
    items: [
      { label: "Trang giới thiệu và sản phẩm chính thức", status: "Sẵn sàng" },
      { label: "Tài liệu nội bộ và ghi chú biên tập", status: "Trích dẫn rõ" },
      { label: "Danh sách tên miền cho phép tham khảo", status: "Kiểm soát nguồn" },
    ],
  },
  {
    id: "geo",
    step: "02",
    badge: "Soạn thảo GEO",
    icon: FileText,
    title: "Viết bài theo đúng giọng thương hiệu",
    summary:
      "Lập dàn ý trả lời trực diện câu hỏi của độc giả và công cụ tìm kiếm AI, giữ nhất quán giọng văn và tránh từ ngữ không mong muốn.",
    items: [
      { label: "Dàn ý cấu trúc rõ ràng theo chủ đề", status: "Chuẩn GEO" },
      { label: "Áp dụng giọng văn và độc giả mục tiêu", status: "Nhất quán" },
      { label: "Tự động lọc từ và khẳng định tránh dùng", status: "An toàn" },
    ],
  },
  {
    id: "verify",
    step: "03",
    badge: "Kiểm chứng và duyệt",
    icon: ShieldCheck,
    title: "Đối chiếu số liệu trước khi xuất bản",
    summary:
      "Kiểm tra từng thông tin quan trọng với kho nguồn đã lưu và chỉ gửi bản thảo khi người phụ trách xác nhận duyệt.",
    items: [
      { label: "Gắn nguồn gốc cho số liệu và khẳng định", status: "Có căn cứ" },
      { label: "Cảnh báo chi tiết chưa tìm thấy trong nguồn", status: "Rà soát" },
      { label: "Quy trình gửi duyệt và xác nhận xuất bản", status: "Chủ động" },
    ],
  },
] as const;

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
  const [createdRoom, setCreatedRoom] = useState<Newsroom | null>(null);
  const [deckIndex, setDeckIndex] = useState(0);
  const [deckPaused, setDeckPaused] = useState(false);
  const [scan, setScan] = useState<ScanProgress>({
    phase: "connecting",
    checkedPages: [],
  });
  const [sourcesExpanded, setSourcesExpanded] = useState(false);
  const websiteInputRef = useRef<HTMLInputElement>(null);

  const canSuggest = !!website.trim();
  const parsedWebsite = newsroomWebsite(website);
  const previewTitle = brand.name.trim() || name.trim() || parsedWebsite?.hostname || "";
  const pillLabel = brand.name.trim() || parsedWebsite?.hostname || "";
  const baseUrl = import.meta.env.BASE_URL;

  useEffect(() => {
    if (deckPaused) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => {
      setDeckIndex((current) => (current + 1) % DECK_TOTAL);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [deckPaused]);

  async function runSuggest() {
    if (!canSuggest || step === 2 || busy) return;
    setError("");
    setManualMode(false);
    setSuggestion(undefined);
    setSourcesExpanded(false);
    setScan({ phase: "connecting", checkedPages: [] });
    setStep(2);

    const payload = {
      name,
      brandName: brand.name,
      description: brand.description,
      audience: brand.audience,
      voice: brand.voice,
      website: parsedWebsite?.href || website,
    };

    const expireSession = sessionExpiryHandler();
    try {
      const response = await fetch("/api/newsrooms/suggest/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (response.status === 401) {
        expireSession();
        throw new Error("Phiên đăng nhập đã hết hạn.");
      }

      if (!response.ok || !response.body) {
        const result = await post<NewsroomSuggestion>("/newsrooms/suggest", payload);
        setName(result.name);
        setBrand((current) => ({ ...current, ...result.brand }));
        setSuggestion(result);
        setDeckIndex(0);
        setStep(3);
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let finalResult: NewsroomSuggestion | undefined;
      let streamError = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";

        for (const block of blocks) {
          let eventName = "message";
          const dataLines: string[] = [];
          for (const line of block.split("\n")) {
            if (line.startsWith("event:")) eventName = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) continue;
          let parsed: Record<string, unknown>;
          try {
            parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
          } catch {
            continue;
          }

          if (eventName === "mapped") {
            const mappedCount = Number(parsed.mappedCount) || 1;
            const mainSource: DiscoveredSource = {
              url: String(parsed.url || ""),
              title: String(parsed.title || parsed.host || ""),
              path: String(parsed.path || "/"),
            };
            setScan({
              phase: "reading",
              mappedCount,
              checkedPages: mainSource.url ? [mainSource] : [],
            });
          } else if (eventName === "checking") {
            setScan((current) => ({
              ...current,
              phase: "reading",
              checkingPath: String(parsed.path || "/"),
            }));
          } else if (eventName === "checked") {
            const pageSource: DiscoveredSource = {
              url: String(parsed.url || ""),
              title: String(parsed.title || ""),
              path: String(parsed.path || "/"),
            };
            setScan((current) => ({
              ...current,
              phase: "reading",
              checkingPath: undefined,
              checkedPages: current.checkedPages.some((item) => item.url === pageSource.url)
                ? current.checkedPages
                : [...current.checkedPages, pageSource],
            }));
          } else if (eventName === "drafting") {
            setScan((current) => ({
              ...current,
              phase: "drafting",
              checkingPath: undefined,
            }));
          } else if (eventName === "done") {
            finalResult = parsed as unknown as NewsroomSuggestion;
          } else if (eventName === "error") {
            streamError = String(parsed.error || "Không phác thảo được hồ sơ thương hiệu.");
          }
        }
      }

      if (streamError) {
        throw new Error(streamError);
      }
      if (!finalResult) {
        throw new Error("Không nhận được kết quả phác thảo từ máy chủ.");
      }

      setName(finalResult.name);
      setBrand((current) => ({ ...current, ...finalResult.brand }));
      setSuggestion(finalResult);
      setDeckIndex(0);
      setStep(3);
    } catch (cause) {
      setError((cause as Error).message);
      setStep(1);
    }
  }

  function handleContinue() {
    if (!canSuggest) {
      setError("Vui lòng nhập địa chỉ website thương hiệu để Folia phác thảo hồ sơ.");
      websiteInputRef.current?.focus();
      return;
    }
    void runSuggest();
  }

  useEffect(() => {
    if (!createdRoom) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = window.setTimeout(() => {
      onCreated(createdRoom);
    }, reduced ? 300 : 1350);
    return () => window.clearTimeout(timer);
  }, [createdRoom, onCreated]);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (busy || createdRoom) return;
    setError("");
    setBusy(true);
    try {
      const room = await post<Newsroom>("/newsrooms", {
        name,
        brand: { ...brand, website },
      });
      setCreatedRoom(room);
    } catch (cause) {
      setError((cause as Error).message);
      setBusy(false);
    }
  }

  const step1Summary =
    parsedWebsite?.hostname ||
    (brand.voice.trim() ? brand.voice.trim() : "Điền thủ công");

  const discoveredSources =
    suggestion?.sources && suggestion.sources.length > 0
      ? suggestion.sources
      : suggestion?.sourceUrl
        ? [{ url: suggestion.sourceUrl, title: parsedWebsite?.hostname || suggestion.sourceUrl, path: "/" }]
        : [];

  const step2Summary = manualMode
    ? "Điền trực tiếp"
    : discoveredSources.length > 0
      ? `Đã đọc ${discoveredSources.length} trang`
      : suggestion?.origin === "fixture"
        ? "Gợi ý từ dữ liệu mẫu"
        : "Đã phác thảo từ website";

  const activeGuide = deckIndex > 0 ? GUIDE_SLIDES[deckIndex - 1] : null;

  if (createdRoom) {
    return (
      <div className="onboarding-welcome-splash" role="status" aria-live="polite">
        <div className="onboarding-welcome-inner">
          <div className="onboarding-welcome-brand">
            <BrandMark />
            <BrandName />
          </div>
          <h2 className="onboarding-welcome-title">Chào mừng đến với Folia</h2>
          <p className="onboarding-welcome-sub">
            {createdRoom.name} đã sẵn sàng
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className={`onboarding-split${isFirstTime ? " is-fullbleed" : ""}`}>
      <section className="onboarding-left" aria-labelledby="onboarding-title">
        <div className="onboarding-left-head">
          {isFirstTime ? (
            <button
              type="button"
              className="topbar-brand onboarding-brand-btn"
              onClick={() => navigate("home")}
              aria-label="Folia, về trang chủ"
            >
              <BrandMark />
              <span className="brand-text">
                <BrandName />
              </span>
            </button>
          ) : onCancel ? (
            <button
              type="button"
              className="onboarding-back"
              onClick={onCancel}
              disabled={step === 2 || busy}
            >
              <ArrowLeft size={14} aria-hidden="true" /> Quay lại trang chủ
            </button>
          ) : (
            <span />
          )}

          <div className="onboarding-head-right">
            {pillLabel && (
              <span className="onboarding-brand-pill" title={pillLabel}>
                <Globe2 size={13} aria-hidden="true" />
                <span>{pillLabel}</span>
              </span>
            )}
            {isFirstTime && <InvitationNotifications onAccept={onCreated} hideWhenEmpty />}
          </div>
        </div>

        <div className="onboarding-left-body">
          <header className="onboarding-head">
            <p className="onboarding-eyebrow">
              {isFirstTime ? "Thiết lập tòa soạn đầu tiên" : "Tạo tòa soạn mới"}
            </p>
            <h2 id="onboarding-title">
              {isFirstTime
                ? "Bắt đầu với thương hiệu của bạn"
                : "Khởi tạo một tòa soạn mới"}
            </h2>
            <p className="onboarding-lead">
              Nhập địa chỉ website, Folia sẽ phác thảo hồ sơ thương hiệu để mọi bài
              viết đều có giọng văn và căn cứ nhất quán.
            </p>
          </header>

          <ol className="onboarding-steps">
            {/* Step 1 */}
            <li
              className={`onboarding-step${step === 1 ? " is-active" : " is-done is-compact"}`}
            >
              <span className="onboarding-marker" aria-hidden="true">
                {step > 1 ? <Check size={12} strokeWidth={2.5} /> : "1"}
              </span>
              <div className="onboarding-step-body">
                {step > 1 ? (
                  <button
                    type="button"
                    className="onboarding-compact-row"
                    onClick={() => {
                      if (busy || step === 2) return;
                      setError("");
                      setStep(1);
                    }}
                    disabled={busy || step === 2}
                  >
                    <span className="onboarding-compact-label">Thông tin ban đầu</span>
                    <span className="onboarding-compact-value">{step1Summary}</span>
                    {step === 3 && (
                      <ChevronRight size={14} className="onboarding-compact-chevron" aria-hidden="true" />
                    )}
                  </button>
                ) : (
                  <>
                    <div className="onboarding-step-head">
                      <h3>Thông tin ban đầu</h3>
                    </div>
                    <div className="onboarding-step-content">
                      <label className="onboarding-field">
                        <span>Website thương hiệu</span>
                        <div className="onboarding-input-icon">
                          <Globe2 size={15} aria-hidden="true" />
                          <input
                            ref={websiteInputRef}
                            type="text"
                            inputMode="url"
                            value={website}
                            onChange={(event) => {
                              setWebsite(event.target.value);
                              if (error) setError("");
                            }}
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
                    </div>
                  </>
                )}
              </div>
            </li>

            {/* Step 2 */}
            <li
              className={`onboarding-step${step === 2
                  ? " is-active"
                  : step > 2
                    ? " is-done is-compact"
                    : " is-pending is-compact"
                }`}
            >
              <span className="onboarding-marker" aria-hidden="true">
                {step === 2 ? (
                  <Loader2 size={12} className="onboarding-spin" />
                ) : step > 2 ? (
                  <Check size={12} strokeWidth={2.5} />
                ) : (
                  "2"
                )}
              </span>
              <div className="onboarding-step-body">
                {step > 2 ? (
                  <>
                    <button
                      type="button"
                      className="onboarding-compact-row"
                      onClick={() => setSourcesExpanded((open) => !open)}
                      disabled={discoveredSources.length === 0}
                      aria-expanded={sourcesExpanded}
                    >
                      <span className="onboarding-compact-label">Phác thảo hồ sơ</span>
                      <span className="onboarding-compact-value">{step2Summary}</span>
                      {discoveredSources.length > 0 && (
                        <ChevronRight
                          size={14}
                          className={`onboarding-compact-chevron${sourcesExpanded ? " is-open" : ""}`}
                          aria-hidden="true"
                        />
                      )}
                    </button>
                    {sourcesExpanded && discoveredSources.length > 0 && (
                      <ul className="onboarding-sources-drawer">
                        {discoveredSources.map((src) => (
                          <li key={src.url}>
                            <Globe2 size={12} aria-hidden="true" />
                            <a href={src.url} target="_blank" rel="noreferrer" title={src.url}>
                              {src.path === "/" ? parsedWebsite?.hostname || src.url : src.path}
                            </a>
                            {src.title && <small>{src.title}</small>}
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                ) : (
                  <>
                    <div className="onboarding-step-head">
                      <h3>Phác thảo hồ sơ thương hiệu</h3>
                    </div>
                    {step === 2 && (
                      <div className="onboarding-progress-box" role="status" aria-live="polite">
                        <ul className="onboarding-substeps">
                          <li className={scan.phase === "connecting" ? "is-active" : "is-done"}>
                            <span className="onboarding-sub-marker" aria-hidden="true">
                              {scan.phase === "connecting" ? (
                                <Loader2 size={11} className="onboarding-spin" />
                              ) : (
                                <Check size={11} strokeWidth={2.5} />
                              )}
                            </span>
                            <div className="onboarding-sub-content">
                              <span className="onboarding-sub-title">
                                {scan.phase === "connecting"
                                  ? "Đang kết nối website"
                                  : `Lập bản đồ website (${scan.mappedCount ?? 1} trang)`}
                              </span>
                              {scan.phase === "connecting" && parsedWebsite && (
                                <span className="onboarding-sub-url">
                                  <Globe2 size={12} aria-hidden="true" />
                                  {parsedWebsite.hostname}
                                </span>
                              )}
                            </div>
                          </li>

                          <li
                            className={
                              scan.phase === "drafting"
                                ? "is-done"
                                : scan.phase === "reading"
                                  ? "is-active"
                                  : "is-pending"
                            }
                          >
                            <span className="onboarding-sub-marker" aria-hidden="true">
                              {scan.phase === "drafting" ? (
                                <Check size={11} strokeWidth={2.5} />
                              ) : scan.phase === "reading" ? (
                                <Loader2 size={11} className="onboarding-spin" />
                              ) : null}
                            </span>
                            <div className="onboarding-sub-content">
                              <span className="onboarding-sub-title">
                                {scan.phase === "drafting"
                                  ? `Đã đọc ${scan.checkedPages.length} trang chính`
                                  : "Đọc các trang chính của website"}
                              </span>
                              {(scan.checkedPages.length > 0 || scan.checkingPath) && (
                                <ul className="onboarding-check-list">
                                  {scan.checkedPages.map((item) => (
                                    <li key={item.url} className="is-checked">
                                      <Globe2 size={12} aria-hidden="true" />
                                      <span>
                                        {item.path === "/"
                                          ? parsedWebsite?.hostname || item.url
                                          : item.path}
                                      </span>
                                    </li>
                                  ))}
                                  {scan.checkingPath && (
                                    <li className="is-checking">
                                      <Loader2 size={12} className="onboarding-spin" aria-hidden="true" />
                                      <span>Đang đọc {scan.checkingPath}</span>
                                    </li>
                                  )}
                                </ul>
                              )}
                            </div>
                          </li>

                          <li className={scan.phase === "drafting" ? "is-active" : "is-pending"}>
                            <span className="onboarding-sub-marker" aria-hidden="true">
                              {scan.phase === "drafting" ? (
                                <Loader2 size={11} className="onboarding-spin" />
                              ) : null}
                            </span>
                            <div className="onboarding-sub-content">
                              <span className="onboarding-sub-title">
                                Phác thảo hồ sơ thương hiệu
                              </span>
                            </div>
                          </li>
                        </ul>
                      </div>
                    )}
                  </>
                )}
              </div>
            </li>

            {/* Step 3 */}
            <li
              className={`onboarding-step${step === 3 ? " is-active" : " is-pending is-compact"
                }`}
            >
              <span className="onboarding-marker" aria-hidden="true">
                3
              </span>
              <div className="onboarding-step-body">
                <div className="onboarding-step-head">
                  <h3>Xem lại và tạo tòa soạn</h3>
                </div>

                {step === 3 && (
                  <form
                    id="onboarding-create-form"
                    className="onboarding-review-form"
                    onSubmit={handleCreate}
                  >
                    <fieldset disabled={busy} className="onboarding-review-card">
                      <legend className="sr-only">Xác nhận hồ sơ thương hiệu</legend>
                      <div className="onboarding-review-group">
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
                          <span>
                            Website <small>(tuỳ chọn)</small>
                          </span>
                          <div className="onboarding-input-icon">
                            <Globe2 size={14} aria-hidden="true" />
                            <input
                              type="url"
                              value={website}
                              onChange={(event) => setWebsite(event.target.value)}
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
                            onChange={(event) =>
                              setBrand({ ...brand, description: event.target.value })
                            }
                            required
                          />
                        </div>

                        <div className="onboarding-field">
                          <label htmlFor="onboarding-brand-voice">Giọng văn</label>
                          <textarea
                            id="onboarding-brand-voice"
                            rows={2}
                            value={brand.voice}
                            onChange={(event) =>
                              setBrand({ ...brand, voice: event.target.value })
                            }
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
                            onChange={(event) =>
                              setBrand({ ...brand, audience: event.target.value })
                            }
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
                        </div>
                      </details>

                      {error && (
                        <p className="error-inline" role="alert">
                          {error}
                        </p>
                      )}
                    </fieldset>
                  </form>
                )}
              </div>
            </li>
          </ol>
        </div>

        <footer className="onboarding-left-foot">
          <div className="onboarding-foot-links">
            {isFirstTime && (
              <>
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
              </>
            )}
          </div>

          <div className="onboarding-foot-cta">
            {step === 1 && (
              <button
                type="button"
                className="button button-primary"
                onClick={handleContinue}
              >
                Tiếp tục
                <ArrowRight size={15} aria-hidden="true" />
              </button>
            )}
            {step === 2 && (
              <button type="button" className="button button-primary" disabled>
                <Loader2 size={14} className="onboarding-spin" aria-hidden="true" />
                Đang phác thảo…
              </button>
            )}
            {step === 3 && (
              <button
                type="submit"
                form="onboarding-create-form"
                className="button button-primary"
                disabled={busy}
              >
                {busy ? "Đang tạo tòa soạn…" : "Tạo tòa soạn và bắt đầu"}
                <ArrowRight size={15} aria-hidden="true" />
              </button>
            )}
          </div>
        </footer>
      </section>

      <aside className="onboarding-right" aria-label="Xem trước hồ sơ thương hiệu và quy trình">
        <img
          className="onboarding-right-bg"
          src={`${baseUrl}images/folia-geo-editorial.webp`}
          alt=""
          aria-hidden="true"
        />
        <div className="onboarding-right-wash" aria-hidden="true" />

        <div className="onboarding-right-inner">
          <header className="onboarding-right-head">
            <h3>
              {step === 2
                ? "Folia sẽ đồng hành cùng bạn"
                : "Khởi đầu tòa soạn của bạn"}
            </h3>
            <p>
              {step === 2
                ? "Trong lúc phác thảo hồ sơ thương hiệu, bạn có thể xem nhanh những việc sẽ làm ngay khi vào tòa soạn."
                : "Xem trước hồ sơ thương hiệu và các bước biên tập ngay khi vào không gian làm việc."}
            </p>
          </header>

          <div
            className="onboarding-deck-bar"
            onMouseEnter={() => setDeckPaused(true)}
            onMouseLeave={() => setDeckPaused(false)}
          >
            <div className="onboarding-deck-dots" role="tablist" aria-label="Chọn thẻ xem trước">
              {[0, 1, 2, 3].map((idx) => (
                <button
                  key={idx}
                  type="button"
                  role="tab"
                  aria-selected={deckIndex === idx}
                  aria-label={`Thẻ ${idx + 1}/${DECK_TOTAL}`}
                  className={`onboarding-deck-dot${deckIndex === idx ? " is-active" : ""}`}
                  onClick={() => setDeckIndex(idx)}
                />
              ))}
            </div>
            <div className="onboarding-deck-nav" role="group" aria-label="Chuyển thẻ xem trước">
              <span className="onboarding-deck-count">
                {deckIndex + 1}/{DECK_TOTAL}
              </span>
              <button
                type="button"
                className="onboarding-deck-btn"
                aria-label="Thẻ trước"
                onClick={() =>
                  setDeckIndex((current) => (current - 1 + DECK_TOTAL) % DECK_TOTAL)
                }
              >
                <ArrowLeft size={14} aria-hidden="true" />
              </button>
              <button
                type="button"
                className="onboarding-deck-btn"
                aria-label="Thẻ tiếp theo"
                onClick={() => setDeckIndex((current) => (current + 1) % DECK_TOTAL)}
              >
                <ArrowRight size={14} aria-hidden="true" />
              </button>
            </div>
          </div>

          <div
            className="onboarding-deck"
            onMouseEnter={() => setDeckPaused(true)}
            onMouseLeave={() => setDeckPaused(false)}
            onFocus={() => setDeckPaused(true)}
            onBlur={() => setDeckPaused(false)}
          >
            <div className="onboarding-deck-card" key={deckIndex}>
              {deckIndex === 0 ? (
                <>
                  <div className="onboarding-preview-head-row">
                    <span className="onboarding-preview-badge">Chủ tòa soạn</span>
                    {parsedWebsite && (
                      <span className="onboarding-preview-url">
                        <Globe2 size={13} aria-hidden="true" /> {parsedWebsite.hostname}
                      </span>
                    )}
                  </div>
                  <h4 className={previewTitle ? "" : "is-placeholder"}>
                    {previewTitle || "Tòa soạn của bạn"}
                  </h4>
                  <p
                    className={`onboarding-preview-desc${brand.description.trim() ? "" : " is-placeholder"
                      }`}
                  >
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
                </>
              ) : (
                activeGuide && (
                  <>
                    <div className="onboarding-guide-top">
                      <span className="onboarding-guide-step">{activeGuide.step}</span>
                      <span className="onboarding-preview-badge">
                        <activeGuide.icon size={12} aria-hidden="true" />{" "}
                        {activeGuide.badge}
                      </span>
                    </div>
                    <h4>{activeGuide.title}</h4>
                    <p className="onboarding-preview-desc">{activeGuide.summary}</p>
                    <ul className="onboarding-guide-list">
                      {activeGuide.items.map((item) => (
                        <li key={item.label}>
                          <Check size={14} aria-hidden="true" />
                          <span>{item.label}</span>
                          <small>{item.status}</small>
                        </li>
                      ))}
                    </ul>
                  </>
                )
              )}
            </div>
          </div>
        </div>
      </aside>
    </div>
  );
}
