import { useEffect, useRef, useState, type CSSProperties } from "react";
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
import { ApiError, api, post, sessionExpiryHandler } from "../../api";
import BrandMark, { BrandName } from "../../BrandMark";
import type { BrandProfile } from "../brand-brief/types";
import { startBackgroundPromptJob } from "../prompt-generation/backgroundPromptJob";
import type { Newsroom } from "../newsrooms/types";
import { newsroomWebsite } from "../../app/newsroomIdentity";
import { InvitationNotifications } from "../newsrooms/members/InvitationNotifications";
import {
  BrandReviewStep,
  MAX_ONBOARDING_COMPETITORS,
  MAX_ONBOARDING_PERSONAS,
  MAX_ONBOARDING_TOPICS,
  MIN_ONBOARDING_PERSONAS,
  PersonasStep,
  TopicsStep,
  type OnboardingBrandState,
  type OnboardingPersonaRow,
} from "./OnboardingPlanSteps";
import "./onboarding.css";
import OnboardingHero from "./OnboardingHero";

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

interface NewsroomPlanSuggestion {
  personas: { name: string; need: string }[];
  competitors?: ({ name: string; aliases?: string[] } | string)[];
  origin: "fixture" | "provider";
}

interface NewsroomTopicsSuggestion {
  topics: string[];
  origin: "fixture" | "provider";
}

interface SinglePersonaSuggestion {
  persona: { name: string; need: string };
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

type Step = 1 | 2 | 3 | 4;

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

function roomApi<T>(roomId: string, path: string, options: RequestInit = {}) {
  return api<T>(path, {
    ...options,
    headers: {
      "X-Folio-Newsroom": roomId,
      ...options.headers,
    },
  });
}

function emptyPersonaRows(startKey: number): OnboardingPersonaRow[] {
  return [
    { key: startKey, name: "", need: "" },
    { key: startKey + 1, name: "", need: "" },
  ];
}

function extractErrorMessage(cause: unknown, fallback: string) {
  if (cause instanceof ApiError) {
    if (cause.payload && typeof cause.payload === "object" && "error" in cause.payload) {
      const inner = (cause.payload as { error?: unknown }).error;
      if (typeof inner === "string" && inner.trim()) return inner;
      if (inner && typeof inner === "object" && "message" in inner) {
        const msg = (inner as { message?: unknown }).message;
        if (typeof msg === "string" && msg.trim()) return msg;
      }
    }
    if (cause.message.trim()) return cause.message;
  }
  if (cause instanceof Error && cause.message.trim()) return cause.message;
  return fallback;
}

/** A persona counts as AI-suggested only while both its name and need are unchanged. */
function personaKey(name: string, need: string) {
  return `${name.trim()}\n${need.trim()}`;
}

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
  const [brand, setBrand] = useState<OnboardingBrandState>({
    name: "",
    description: "",
    audience: "",
    voice: "",
    tagline: "",
    forbidden: "",
  });
  const [editingBrand, setEditingBrand] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [suggestion, setSuggestion] = useState<NewsroomSuggestion>();
  const [error, setError] = useState("");
  const [createdRoom, setCreatedRoom] = useState<Newsroom | null>(null);
  const [creatingRoom, setCreatingRoom] = useState(false);
  const [deckIndex, setDeckIndex] = useState(0);
  const [deckPaused, setDeckPaused] = useState(false);
  const [scan, setScan] = useState<ScanProgress>({
    phase: "connecting",
    checkedPages: [],
  });
  const [sourcesExpanded, setSourcesExpanded] = useState(false);

  // Step 3: Personas and competitors (AI-suggested summary with edit mode)
  const nextPersonaKey = useRef(2);
  const [personaRows, setPersonaRows] = useState<OnboardingPersonaRow[]>(() =>
    emptyPersonaRows(0),
  );
  const [editingPersonas, setEditingPersonas] = useState(false);
  const [competitors, setCompetitors] = useState<string[]>([]);
  // What the AI proposed, so the profile can cite entries the user kept unchanged as AI suggestions.
  const [aiPersonas, setAiPersonas] = useState<string[]>([]);
  const [aiCompetitors, setAiCompetitors] = useState<string[]>([]);
  const [suggestingPersonaKey, setSuggestingPersonaKey] = useState<number | null>(null);
  const [planLoading, setPlanLoading] = useState(false);
  const [planError, setPlanError] = useState("");
  const [planFingerprint, setPlanFingerprint] = useState("");

  // Step 4: Topics (AI suggestions fetched on entering Step 4 + manual Enter-to-tag, cap 3)
  const [suggestedTopics, setSuggestedTopics] = useState<string[]>([]);
  const [selectedSuggested, setSelectedSuggested] = useState<string[]>([]);
  const [customTopics, setCustomTopics] = useState<string[]>([]);
  const [topicDraft, setTopicDraft] = useState("");
  const [topicError, setTopicError] = useState("");
  const [topicsLoading, setTopicsLoading] = useState(false);
  const [topicsLoadError, setTopicsLoadError] = useState("");
  const [topicsFingerprint, setTopicsFingerprint] = useState("");
  const [launchedTopicsCount, setLaunchedTopicsCount] = useState(0);

  const websiteInputRef = useRef<HTMLInputElement>(null);
  const planTicket = useRef(0);
  const topicsTicket = useRef(0);
  const busy = scanning || planLoading || topicsLoading || suggestingPersonaKey !== null || creatingRoom;

  const canSuggest = !!website.trim();
  const parsedWebsite = newsroomWebsite(website);
  const previewTitle = brand.name.trim() || name.trim() || parsedWebsite?.hostname || "";
  const pillLabel = brand.name.trim() || parsedWebsite?.hostname || "";
  const baseUrl = import.meta.env.BASE_URL;

  const incompletePersonas = personaRows.filter(
    (row) => !row.name.trim() || !row.need.trim(),
  ).length;
  const allTopics = [...selectedSuggested, ...customTopics];
  const currentBrandKey = JSON.stringify({
    name: name.trim(),
    brandName: brand.name.trim(),
    description: brand.description.trim(),
    audience: brand.audience.trim(),
    voice: brand.voice.trim(),
    tagline: brand.tagline.trim(),
    forbidden: brand.forbidden.trim(),
  });

  const currentTopicsKey = JSON.stringify({
    brand: currentBrandKey,
    personas: personaRows.map((r) => [r.name.trim(), r.need.trim()]),
    competitors,
  });

  useEffect(() => {
    if (deckPaused) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => {
      setDeckIndex((current) => (current + 1) % DECK_TOTAL);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [deckPaused]);

  useEffect(() => {
    if (!createdRoom) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const timer = window.setTimeout(
      () => {
        onCreated(createdRoom);
      },
      reduced ? 300 : 1200,
    );
    return () => window.clearTimeout(timer);
  }, [createdRoom, onCreated]);

  async function runSuggest() {
    if (!canSuggest || busy) return;
    setError("");
    setSuggestion(undefined);
    setSourcesExpanded(false);
    setEditingBrand(false);
    setPlanFingerprint("");
    setTopicsFingerprint("");
    setScan({ phase: "connecting", checkedPages: [] });
    setScanning(true);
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
    } catch (cause) {
      setError(extractErrorMessage(cause, "Không phác thảo được hồ sơ thương hiệu."));
      setStep(1);
    } finally {
      setScanning(false);
    }
  }

  function guessBrandFromHost(host: string) {
    const clean = host.toLowerCase().replace(/^www\./, "");
    const first = clean.split(".")[0] || "";
    if (!first) return "";
    return first.charAt(0).toUpperCase() + first.slice(1);
  }

  function continueManuallyFromStep1() {
    const guessed = parsedWebsite ? guessBrandFromHost(parsedWebsite.hostname) : "";
    if (guessed) {
      if (!name.trim()) setName(guessed);
      setBrand((current) => ({
        ...current,
        name: current.name.trim() ? current.name : guessed,
      }));
    }
    setError("");
    setEditingBrand(true);
    setStep(2);
  }

  function handleStep1Continue() {
    if (!canSuggest) {
      setError("Vui lòng nhập địa chỉ website thương hiệu để Folia phác thảo hồ sơ.");
      websiteInputRef.current?.focus();
      return;
    }
    void runSuggest();
  }

  function validateStep2() {
    if (!name.trim()) return "Vui lòng nhập tên tòa soạn.";
    if (brand.name.trim().length < 2) return "Tên thương hiệu cần ít nhất 2 ký tự.";
    if (brand.description.trim().length < 10) return "Giới thiệu thương hiệu cần ít nhất 10 ký tự.";
    if (brand.voice.trim().length < 5) return "Giọng văn cần ít nhất 5 ký tự.";
    if (brand.audience.trim().length < 5) return "Độc giả mục tiêu cần ít nhất 5 ký tự.";
    return "";
  }

  async function fetchPlanSuggestions(force = false) {
    if (!force && planFingerprint === currentBrandKey && personaRows.some((r) => r.name.trim())) {
      setStep(3);
      return;
    }
    const ticket = ++planTicket.current;
    setPlanLoading(true);
    setPlanError("");
    setStep(3);
    try {
      const plan = await post<NewsroomPlanSuggestion>("/newsrooms/suggest-plan", {
        name: name.trim(),
        brand: { ...brand, website: website.trim() },
      });
      if (ticket !== planTicket.current) return;
      const incomingPersonas = (plan.personas || [])
        .filter((row) => row.name?.trim() && row.need?.trim())
        .slice(0, MAX_ONBOARDING_PERSONAS);
      if (incomingPersonas.length >= MIN_ONBOARDING_PERSONAS) {
        const start = nextPersonaKey.current;
        nextPersonaKey.current += incomingPersonas.length;
        setAiPersonas(incomingPersonas.map((row) => personaKey(row.name, row.need)));
        setPersonaRows(
          incomingPersonas.map((row, idx) => ({
            key: start + idx,
            name: row.name.trim(),
            need: row.need.trim(),
          })),
        );
        setEditingPersonas(false);
      } else {
        const start = nextPersonaKey.current;
        nextPersonaKey.current += 2;
        setPersonaRows(emptyPersonaRows(start));
        setEditingPersonas(true);
      }
      const nextCompetitors = (plan.competitors || [])
        .map((item) => (typeof item === "string" ? item : item?.name || "").trim())
        .filter(Boolean)
        .slice(0, MAX_ONBOARDING_COMPETITORS);
      setCompetitors(nextCompetitors);
      setAiCompetitors(nextCompetitors);
      setPlanFingerprint(currentBrandKey);
    } catch (cause) {
      if (ticket !== planTicket.current) return;
      setPlanError(
        extractErrorMessage(
          cause,
          "Chưa gợi ý được chân dung và đối thủ bằng AI. Bạn vẫn có thể tự nhập bên dưới.",
        ),
      );
      setEditingPersonas(true);
    } finally {
      if (ticket === planTicket.current) setPlanLoading(false);
    }
  }

  function handleStep2Continue() {
    const issue = validateStep2();
    if (issue) {
      setError(issue);
      setEditingBrand(true);
      return;
    }
    setError("");
    setEditingBrand(false);
    void fetchPlanSuggestions(false);
  }

  function editPersona(key: number, field: "name" | "need", value: string) {
    setPersonaRows((rows) =>
      rows.map((row) => (row.key === key ? { ...row, [field]: value } : row)),
    );
  }

  function addPersona() {
    setPersonaRows((rows) => {
      if (rows.length >= MAX_ONBOARDING_PERSONAS) return rows;
      const key = nextPersonaKey.current++;
      return [...rows, { key, name: "", need: "" }];
    });
  }

  function removePersona(key: number) {
    setPersonaRows((rows) =>
      rows.length <= MIN_ONBOARDING_PERSONAS ? rows : rows.filter((row) => row.key !== key),
    );
  }

  async function handleSuggestSinglePersona(targetKey: number) {
    if (suggestingPersonaKey !== null || planLoading) return;
    setSuggestingPersonaKey(targetKey);
    setPlanError("");
    try {
      const existingPersonas = personaRows
        .filter((row) => row.key !== targetKey && (row.name.trim() || row.need.trim()))
        .map(({ name: pName, need }) => ({ name: pName.trim(), need: need.trim() }));
      const result = await post<SinglePersonaSuggestion>("/newsrooms/suggest-persona", {
        brand: { ...brand, website: website.trim() },
        existingPersonas,
      });
      setAiPersonas((keys) => [...keys, personaKey(result.persona.name, result.persona.need)]);
      setPersonaRows((rows) =>
        rows.map((row) =>
          row.key === targetKey
            ? { ...row, name: result.persona.name.trim(), need: result.persona.need.trim() }
            : row,
        ),
      );
    } catch (cause) {
      setPlanError(
        extractErrorMessage(cause, "Chưa gợi ý được chân dung mới. Bạn có thể tự điền."),
      );
    } finally {
      setSuggestingPersonaKey(null);
    }
  }

  function addCompetitor(value: string) {
    const clean = value.trim().replace(/\s+/g, " ");
    if (!clean) return;
    setCompetitors((current) => {
      if (current.length >= MAX_ONBOARDING_COMPETITORS) return current;
      if (current.some((item) => item.toLowerCase() === clean.toLowerCase())) return current;
      return [...current, clean];
    });
  }

  function removeCompetitor(value: string) {
    setCompetitors((current) => current.filter((item) => item !== value));
  }

  async function fetchTopicSuggestions(force = false) {
    if (!force && topicsFingerprint === currentTopicsKey && suggestedTopics.length > 0) {
      setStep(4);
      return;
    }
    const ticket = ++topicsTicket.current;
    setTopicsLoading(true);
    setTopicsLoadError("");
    setTopicError("");
    setStep(4);
    try {
      const result = await post<NewsroomTopicsSuggestion>("/newsrooms/suggest-topics", {
        name: name.trim(),
        brand: { ...brand, website: website.trim() },
        personas: personaRows.map(({ name: pName, need }) => ({
          name: pName.trim(),
          need: need.trim(),
        })),
        competitors,
      });
      if (ticket !== topicsTicket.current) return;
      const nextSuggested = (result.topics || [])
        .map((t) => t.trim())
        .filter(Boolean)
        .slice(0, MAX_ONBOARDING_TOPICS);
      setSuggestedTopics(nextSuggested);
      setSelectedSuggested((current) => current.filter((t) => nextSuggested.includes(t)));
      setTopicsFingerprint(currentTopicsKey);
    } catch (cause) {
      if (ticket !== topicsTicket.current) return;
      setTopicsLoadError(
        extractErrorMessage(
          cause,
          "Chưa gợi ý được chủ đề bằng AI. Bạn vẫn có thể tự nhập chủ đề bên dưới.",
        ),
      );
      setSuggestedTopics([]);
      setSelectedSuggested([]);
    } finally {
      if (ticket === topicsTicket.current) setTopicsLoading(false);
    }
  }

  function handleStep3Continue() {
    if (planLoading || suggestingPersonaKey !== null || incompletePersonas > 0) return;
    setEditingPersonas(false);
    setTopicError("");
    void fetchTopicSuggestions(false);
  }

  function toggleSuggestedTopic(topic: string) {
    setTopicError("");
    if (selectedSuggested.includes(topic)) {
      setSelectedSuggested((current) => current.filter((item) => item !== topic));
      return;
    }
    if (selectedSuggested.length + customTopics.length >= MAX_ONBOARDING_TOPICS) return;
    setSelectedSuggested((current) => [...current, topic]);
  }

  function commitTopicDraft(): string[] | null {
    const clean = topicDraft.trim().replace(/\s+/g, " ");
    if (!clean) return null;
    if (selectedSuggested.length + customTopics.length >= MAX_ONBOARDING_TOPICS) {
      setTopicError("Đã đủ 3/3 chủ đề, hãy xóa bớt nếu muốn đổi.");
      return null;
    }
    if (Array.from(clean).length > 160) {
      setTopicError("Mỗi chủ đề tối đa 160 ký tự.");
      return null;
    }
    const lower = clean.toLowerCase();
    if (allTopics.some((item) => item.toLowerCase() === lower)) {
      setTopicError("Chủ đề này đã có trong danh sách.");
      return null;
    }
    const matchedSuggestion = suggestedTopics.find((item) => item.toLowerCase() === lower);
    if (matchedSuggestion) {
      const nextSelected = [...selectedSuggested, matchedSuggestion];
      setSelectedSuggested(nextSelected);
      setTopicDraft("");
      setTopicError("");
      return [...nextSelected, ...customTopics];
    }
    const nextCustom = [...customTopics, clean];
    setCustomTopics(nextCustom);
    setTopicDraft("");
    setTopicError("");
    return [...selectedSuggested, ...nextCustom];
  }

  function removeCustomTopic(topic: string) {
    setTopicError("");
    setCustomTopics((current) => current.filter((item) => item !== topic));
  }

  async function handleCreateAndLaunch() {
    if (creatingRoom || createdRoom) return;
    let topicsToUse = allTopics;
    if (topicDraft.trim() && allTopics.length < MAX_ONBOARDING_TOPICS) {
      const committed = commitTopicDraft();
      if (!committed) return;
      topicsToUse = committed;
    }
    if (topicsToUse.length < 1 || topicsToUse.length > MAX_ONBOARDING_TOPICS) {
      setTopicError("Chọn hoặc nhập từ 1 đến 3 chủ đề trước khi tiếp tục.");
      return;
    }
    setTopicError("");
    setCreatingRoom(true);
    try {
      const room = await post<Newsroom>("/newsrooms", {
        name: name.trim(),
        brand: { ...brand, website: website.trim() },
      });
      const snapshot = await roomApi<{ brandHash: string }>(
        room.id,
        "/brand-profiles/from-workspace",
      );
      const createdProfile = await roomApi<{ profile: BrandProfile }>(
        room.id,
        "/brand-profiles/from-workspace",
        {
          method: "POST",
          body: JSON.stringify({
            expectedBrandHash: snapshot.brandHash,
            personas: personaRows.map(({ name: pName, need }) => ({
              name: pName.trim(),
              need: need.trim(),
            })),
            ...(competitors.length > 0
              ? { competitors: competitors.map((cName) => ({ name: cName, aliases: [] })) }
              : {}),
            ...(topicsToUse.length > 0 ? { topics: topicsToUse } : {}),
            suggested: {
              personas: personaRows
                .filter((row) => aiPersonas.includes(personaKey(row.name, row.need)))
                .map((row) => row.name.trim()),
              competitors: competitors.filter((cName) => aiCompetitors.includes(cName)),
            },
          }),
        },
      );
      void startBackgroundPromptJob({
        roomId: room.id,
        profile: createdProfile.profile,
        topics: topicsToUse,
        activate: true,
      });
      setLaunchedTopicsCount(topicsToUse.length);
      setCreatedRoom(room);
    } catch (cause) {
      setTopicError(
        extractErrorMessage(cause, "Chưa tạo được tòa soạn. Vui lòng thử lại."),
      );
      setCreatingRoom(false);
    }
  }

  const canJumpBack = !busy;

  const step1Summary =
    parsedWebsite?.hostname ||
    (brand.voice.trim() ? brand.voice.trim() : "Đã nhập");

  const discoveredSources =
    suggestion?.sources && suggestion.sources.length > 0
      ? suggestion.sources
      : suggestion?.sourceUrl
        ? [
            {
              url: suggestion.sourceUrl,
              title: parsedWebsite?.hostname || suggestion.sourceUrl,
              path: "/",
            },
          ]
        : [];

  const step2Summary = [
    name.trim() || brand.name.trim() || "Đã phác thảo",
    discoveredSources.length > 0 ? `Đã đọc ${discoveredSources.length} trang` : "",
  ]
    .filter(Boolean)
    .join(", ");

  const step3Summary = `${personaRows.filter((r) => r.name.trim() && r.need.trim()).length} chân dung`;

  const activeGuide = deckIndex > 0 ? GUIDE_SLIDES[deckIndex - 1] : null;
  const completedPersonasCount = personaRows.filter((r) => r.name.trim() && r.need.trim()).length;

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
            {createdRoom.name} đã sẵn sàng, đang sinh bộ câu hỏi cho {launchedTopicsCount} chủ đề ở nền…
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className={`onboarding-split u419${isFirstTime ? " is-fullbleed" : ""}`}>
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
              disabled={busy}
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
          </div>
        </div>

        <div className="onboarding-left-body">
          {isFirstTime && <InvitationNotifications onAccept={onCreated} prominent />}
          <OnboardingHero
            className="onboarding-head"
            id="onboarding-title"
            eyebrow={isFirstTime ? "Thiết lập tòa soạn đầu tiên" : "Tạo tòa soạn mới"}
            lines={isFirstTime
              ? ["Bắt đầu với", "thương hiệu của bạn"]
              : ["Khởi tạo một", "tòa soạn mới"]}
            description="Nhập địa chỉ website, Folia sẽ phác thảo hồ sơ, chân dung khách hàng, chủ đề và tự động sinh bộ câu hỏi ở nền ngay khi vào tòa soạn."
          />

          <ol className="onboarding-steps">
            {/* Step 1: Thông tin ban đầu */}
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
                      if (!canJumpBack) return;
                      setError("");
                      setStep(1);
                    }}
                    disabled={!canJumpBack}
                  >
                    <span className="onboarding-compact-label">Thông tin ban đầu</span>
                    <span className="onboarding-compact-value">{step1Summary}</span>
                    {canJumpBack && (
                      <ChevronRight
                        size={14}
                        className="onboarding-compact-chevron"
                        aria-hidden="true"
                      />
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
                                handleStep1Continue();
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
                        <div className="onboarding-step1-error" role="alert">
                          <p className="error-inline">{error}</p>
                          <button
                            type="button"
                            className="button button-secondary onboarding-manual-btn"
                            onClick={continueManuallyFromStep1}
                          >
                            Nhập hồ sơ thủ công
                            <ArrowRight size={14} aria-hidden="true" />
                          </button>
                        </div>
                      )}
                    </div>
                  </>
                )}
              </div>
            </li>

            {/* Step 2: Hồ sơ thương hiệu */}
            <li
              className={`onboarding-step${
                step === 2
                  ? " is-active"
                  : step > 2
                    ? " is-done is-compact"
                    : " is-pending is-compact"
              }`}
            >
              <span className="onboarding-marker" aria-hidden="true">
                {step === 2 && scanning ? (
                  <Loader2 size={12} className="onboarding-spin" />
                ) : step > 2 ? (
                  <Check size={12} strokeWidth={2.5} />
                ) : (
                  "2"
                )}
              </span>
              <div className="onboarding-step-body">
                {step > 2 ? (
                  <button
                    type="button"
                    className="onboarding-compact-row"
                    onClick={() => {
                      if (!canJumpBack) return;
                      setError("");
                      setStep(2);
                    }}
                    disabled={!canJumpBack}
                  >
                    <span className="onboarding-compact-label">Hồ sơ thương hiệu</span>
                    <span className="onboarding-compact-value">{step2Summary}</span>
                    {canJumpBack && (
                      <ChevronRight
                        size={14}
                        className="onboarding-compact-chevron"
                        aria-hidden="true"
                      />
                    )}
                  </button>
                ) : (
                  <>
                    <div className="onboarding-step-head">
                      <h3>Hồ sơ thương hiệu</h3>
                      {step === 2 && !scanning && discoveredSources.length > 0 && (
                        <button
                          type="button"
                          className="onboarding-sources-toggle"
                          onClick={() => setSourcesExpanded((open) => !open)}
                          aria-expanded={sourcesExpanded}
                        >
                          <span>Đã đọc {discoveredSources.length} trang</span>
                          <ChevronRight
                            size={13}
                            className={`onboarding-compact-chevron${sourcesExpanded ? " is-open" : ""}`}
                            aria-hidden="true"
                          />
                        </button>
                      )}
                    </div>

                    {step === 2 && scanning && (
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
                                      <Loader2
                                        size={12}
                                        className="onboarding-spin"
                                        aria-hidden="true"
                                      />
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

                    {step === 2 && !scanning && (
                      <>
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
                        <BrandReviewStep
                          name={name}
                          website={website}
                          brand={brand}
                          editing={editingBrand}
                          busy={busy}
                          error={error}
                          onNameChange={(val) => {
                            setName(val);
                            if (error) setError("");
                          }}
                          onWebsiteChange={setWebsite}
                          onBrandChange={(next) => {
                            setBrand(next);
                            if (error) setError("");
                          }}
                          onToggleEdit={setEditingBrand}
                        />
                      </>
                    )}
                  </>
                )}
              </div>
            </li>

            {/* Step 3: Chân dung khách hàng */}
            <li
              className={`onboarding-step${
                step === 3
                  ? " is-active"
                  : step > 3
                    ? " is-done is-compact"
                    : " is-pending is-compact"
              }`}
            >
              <span className="onboarding-marker" aria-hidden="true">
                {step === 3 && planLoading ? (
                  <Loader2 size={12} className="onboarding-spin" />
                ) : step > 3 ? (
                  <Check size={12} strokeWidth={2.5} />
                ) : (
                  "3"
                )}
              </span>
              <div className="onboarding-step-body">
                {step > 3 ? (
                  <button
                    type="button"
                    className="onboarding-compact-row"
                    onClick={() => {
                      if (!canJumpBack) return;
                      setStep(3);
                    }}
                    disabled={!canJumpBack}
                  >
                    <span className="onboarding-compact-label">Chân dung khách hàng</span>
                    <span className="onboarding-compact-value">{step3Summary}</span>
                    {canJumpBack && (
                      <ChevronRight
                        size={14}
                        className="onboarding-compact-chevron"
                        aria-hidden="true"
                      />
                    )}
                  </button>
                ) : (
                  <>
                    <div className="onboarding-step-head">
                      <h3>Chân dung khách hàng</h3>
                    </div>
                    {step === 3 && (
                      <PersonasStep
                        rows={personaRows}
                        competitors={competitors}
                        editing={editingPersonas}
                        loading={planLoading}
                        busy={busy}
                        planError={planError}
                        suggestingPersonaKey={suggestingPersonaKey}
                        onToggleEdit={setEditingPersonas}
                        onEdit={editPersona}
                        onAdd={addPersona}
                        onRemove={removePersona}
                        onSuggestPersona={(key) => void handleSuggestSinglePersona(key)}
                        onAddCompetitor={addCompetitor}
                        onRemoveCompetitor={removeCompetitor}
                        onRegenerate={() => void fetchPlanSuggestions(true)}
                      />
                    )}
                  </>
                )}
              </div>
            </li>

            {/* Step 4: Chủ đề trọng tâm */}
            <li
              className={`onboarding-step${
                step === 4 ? " is-active" : " is-pending is-compact"
              }`}
            >
              <span className="onboarding-marker" aria-hidden="true">
                {topicsLoading || creatingRoom ? <Loader2 size={12} className="onboarding-spin" /> : "4"}
              </span>
              <div className="onboarding-step-body">
                <div className="onboarding-step-head">
                  <h3>Chủ đề trọng tâm</h3>
                </div>
                {step === 4 && (
                  <TopicsStep
                    suggestedTopics={suggestedTopics}
                    selectedSuggested={selectedSuggested}
                    customTopics={customTopics}
                    draft={topicDraft}
                    loading={topicsLoading}
                    loadError={topicsLoadError}
                    error={topicError}
                    busy={busy}
                    onToggleSuggested={toggleSuggestedTopic}
                    onDraftChange={(val) => {
                      setTopicDraft(val);
                      if (topicError) setTopicError("");
                    }}
                    onCommitDraft={() => {
                      commitTopicDraft();
                    }}
                    onRemoveCustom={removeCustomTopic}
                    onRegenerate={() => void fetchTopicSuggestions(true)}
                  />
                )}
              </div>
            </li>
          </ol>
        </div>

        <footer className="onboarding-left-foot u419-rv" style={{ "--d": ".66s" } as CSSProperties}>
          <div className="onboarding-foot-links">
            {isFirstTime && step === 1 && (
              <>
                <button
                  type="button"
                  className="text-link"
                  onClick={() => navigate("profile")}
                >
                  Xem tên tài khoản
                </button>
                <button
                  type="button"
                  className="text-link u419-s"
                  onClick={() => navigate("sample")}
                >
                  <i aria-hidden="true"><BookOpen size={13} /></i> Xem bài mẫu
                </button>
              </>
            )}
            {step === 3 && !planLoading && (
              <button
                type="button"
                className="button button-secondary u419-s"
                disabled={busy}
                onClick={() => setStep(2)}
              >
                <ArrowLeft size={14} aria-hidden="true" />
                Quay lại
              </button>
            )}
            {step === 4 && (
              <button
                type="button"
                className="button button-secondary u419-s"
                disabled={busy}
                onClick={() => setStep(3)}
              >
                <ArrowLeft size={14} aria-hidden="true" />
                Quay lại
              </button>
            )}
          </div>

          <div className="onboarding-foot-cta">
            {step === 1 && (
              <button
                type="button"
                className="button button-primary u419-p"
                onClick={handleStep1Continue}
              >
                Tiếp tục
                <ArrowRight size={15} className="u419-arrow" aria-hidden="true" />
              </button>
            )}
            {step === 2 && scanning && (
              <button type="button" className="button button-primary u419-p" disabled>
                <Loader2 size={14} className="onboarding-spin" aria-hidden="true" />
                Đang phác thảo…
              </button>
            )}
            {step === 2 && !scanning && (
              <button
                type="button"
                className="button button-primary u419-p"
                disabled={busy}
                onClick={handleStep2Continue}
              >
                Tiếp tục
                <ArrowRight size={15} className="u419-arrow" aria-hidden="true" />
              </button>
            )}
            {step === 3 && (
              <button
                type="button"
                className="button button-primary u419-p"
                disabled={planLoading || suggestingPersonaKey !== null || incompletePersonas > 0}
                onClick={handleStep3Continue}
              >
                {planLoading ? (
                  <>
                    <Loader2 size={14} className="onboarding-spin" aria-hidden="true" />
                    Đang gợi ý…
                  </>
                ) : (
                  <>
                    Tiếp tục
                    <ArrowRight size={15} className="u419-arrow" aria-hidden="true" />
                  </>
                )}
              </button>
            )}
            {step === 4 && !creatingRoom && (
              <p className="onboarding-topic-hint onboarding-launch-note">
                Khi bấm, hồ sơ thương hiệu v1 được lưu và kích hoạt cho tòa soạn, rồi AI sinh và lọc trùng 30 câu hỏi
                (có gọi model). Giữ trang mở đến khi xong.
              </p>
            )}
            {step === 4 && (
              <button
                type="button"
                className="button button-primary u419-p"
                disabled={topicsLoading || creatingRoom || (allTopics.length === 0 && !topicDraft.trim())}
                onClick={() => void handleCreateAndLaunch()}
              >
                {topicsLoading ? (
                  <>
                    <Loader2 size={14} className="onboarding-spin" aria-hidden="true" />
                    Đang gợi ý…
                  </>
                ) : creatingRoom ? (
                  <>
                    <Loader2 size={14} className="onboarding-spin" aria-hidden="true" />
                    Đang tạo tòa soạn…
                  </>
                ) : (
                  <>
                    Tạo tòa soạn và bắt đầu
                    <ArrowRight size={15} className="u419-arrow" aria-hidden="true" />
                  </>
                )}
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
          <OnboardingHero
            className="onboarding-right-head"
            heading="h3"
            lines={scanning ? ["Folia sẽ đồng hành", "cùng bạn"] : ["Khởi đầu tòa soạn", "của bạn"]}
            description={scanning
              ? "Trong lúc phác thảo hồ sơ thương hiệu, bạn có thể xem nhanh những việc sẽ làm ngay khi vào tòa soạn."
              : "Xem trước hồ sơ thương hiệu và các bước biên tập ngay khi vào không gian làm việc."}
          />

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
                    className={`onboarding-preview-desc${
                      brand.description.trim() ? "" : " is-placeholder"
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
                    {completedPersonasCount > 0 && (
                      <div>
                        <dt>Chân dung khách hàng</dt>
                        <dd>{completedPersonasCount} chân dung đã sẵn sàng</dd>
                      </div>
                    )}
                    {allTopics.length > 0 && (
                      <div>
                        <dt>Chủ đề trọng tâm ({allTopics.length}/3)</dt>
                        <dd>{allTopics.join(", ")}</dd>
                      </div>
                    )}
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
