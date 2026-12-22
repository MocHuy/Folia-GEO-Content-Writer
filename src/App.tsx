import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  CalendarDays,
  Check,
  CircleHelp,
  FileText,
  FlaskConical,
  Loader2,
  MessageSquareText,
  Sparkles,
  UserRound,
} from "lucide-react";
import { ToastHost, notifyToast } from "./components/ToastHost";
import type { AdminPage, Article, NavigationPage, Page } from "./types";
import { Modal, timeLabel } from "./components";
import { useWorkspace } from "./app/useWorkspace";
import Home from "./features/public/Home";
import WorkspaceHome from "./features/dashboard/WorkspaceHome";
import Articles, { type ArticleListState } from "./features/articles/Articles";
import ArticleDetail, {
  type ArticleSidebarActions,
  type ArticleSidebarState,
} from "./features/articles/ArticleDetail";
import CreateArticlePage from "./features/articles/CreateArticlePage";
import WorkspaceSidebar from "./features/dashboard/WorkspaceSidebar";
import { useNewsroomSetup } from "./features/dashboard/useNewsroomSetup";
import { useNewsroomCalendars } from "./features/articles/useNewsroomCalendars";
import { articleRole, type Newsroom } from "./features/newsrooms/types";
import { roleLabels, type User } from "./auth";
import Login from "./features/public/Login";
import { api, ApiError, post, setActiveNewsroom } from "./api";
import { newsroomDisplayName } from "./app/newsroomIdentity";

const SampleArticle = lazy(() => import("./features/public/SampleArticle"));
const UserGuide = lazy(() => import("./features/dashboard/UserGuide"));
const ContentCalendar = lazy(() =>
  import("./features/articles/ContentCalendar").then((m) => ({ default: m.ContentCalendar })),
);
const CalendarTopicPage = lazy(() => import("./features/articles/CalendarTopicPage"));
const Knowledge = lazy(() => import("./pages/Knowledge"));
const Brand = lazy(() => import("./pages/Brand"));
const BrandWorkflow = lazy(() => import("./pages/BrandWorkflow"));
const PromptDedup = lazy(() => import("./pages/PromptDedup"));
const Profile = lazy(() => import("./features/dashboard/Profile"));
const Collaboration = lazy(() => import("./pages/Collaboration"));
const PreviewPage = import.meta.env.DEV
  ? lazy(() => import("./features/preview/PreviewPage"))
  : null;
const AdminWorkspace = lazy(() => import("./features/admin/AdminWorkspace"));

const pages: {
  id: Page;
  name: string;
  icon: typeof FileText;
  group: string;
  description?: string;
}[] = [
  { id: "articles", name: "Bài viết", icon: FileText, group: "Công việc" },
  { id: "knowledge", name: "Kho tri thức", icon: BookOpen, group: "Công việc" },
  { id: "brand-workflow", name: "Thương hiệu", icon: Sparkles, group: "Công việc" },
  { id: "prompt-dedup", name: "Câu hỏi khách hàng", icon: FlaskConical, group: "Công việc" },
  { id: "brand-visibility", name: "Đo độ hiện diện", icon: FlaskConical, group: "Công việc" },
  {
    id: "preview",
    name: "Xem trước giao diện",
    icon: Sparkles,
    group: "Xem trước đề xuất",
    description: "3 vai trò & 8 UC nghiệp vụ",
  },
  {
    id: "profile",
    name: "Hồ sơ",
    icon: UserRound as unknown as typeof FileText,
    group: "Cá nhân",
    description: "Tài khoản và không gian làm việc",
  },
];
type DeskTool = "brand" | "wordpress";
type Route = { page: NavigationPage | "sample" | "login" | "register"; id?: string; newsroomId?: string; panel?: DeskTool; createNewsroom?: boolean; editorialCaseId?: string; calendarMemory?: boolean; brandReview?: boolean; brandCaseId?: string; usageLog?: boolean; factCheckReader?: boolean; acceptance?: string; calendarPlanId?: string; homeCalendarId?: string };

function isAdminPage(page: string): page is AdminPage {
  return page === "users" || page === "agents" || page === "usage" || page === "operations" || page === "errors" || page === "evaluations";
}

function routeFromHash(): Route {
  const segments = window.location.hash
    .slice(1)
    .replace(/^\/+/, "")
    .split("/");
  const [requested, second, third, fourth, fifth] = segments;
  if (requested === "register" && second) return { page: "register", id: second };
  if (requested === "admin") return {
    page: isAdminPage(second) ? second : "users",
    usageLog: second === "usage" && third === "nhat-ky",
    id: second === "evaluations" && (/^UC-(0[1-9]|1[01])$/.test(third) || third === "safety") ? third : undefined,
    editorialCaseId: second === "evaluations" && third === "UC-05" && fourth === "bai" &&
      /^uc05-\d+$/.test(fifth) ? fifth : undefined,
    factCheckReader: second === "evaluations" && third === "UC-04" && fourth === "bai",
    calendarMemory: second === "evaluations" && third === "UC-09" && fourth === "ghi-nho",
    brandReview: second === "evaluations" && (third === "UC-01" || third === "UC-07") && fourth === "doi-chieu",
    brandCaseId: fourth === "doi-chieu" && /^[iv]\d+$/.test(fifth) ? fifth : undefined,
    acceptance: second === "evaluations" && (third === "UC-01" || third === "UC-07") && fourth === "nghiem-thu"
      ? (/^(trial|web)-[\w.-]+$/.test(fifth || "") ? [fifth, ...(/^[a-z0-9-]+$/.test(segments[5] || "") ? [segments[5]] : [])].join("/") : "")
      : undefined,
  };
  if (requested === "users" || requested === "operations") return { page: requested };
  if (requested === "newsrooms" && second === "new") return { page: "newsrooms", createNewsroom: true };
  const newsroomId = requested === "newsrooms" ? second : undefined;
  if (!requested) return { page: "home" };
  if (requested === "home" && second === "calendar" && /^[a-f0-9]{32}$/.test(third || ""))
    return { page: "home", homeCalendarId: third };
  if (newsroomId && third === "calendar" && /^[a-f0-9]{32}$/.test(fourth || ""))
    return { page: "articles", newsroomId, calendarPlanId: fourth };
  if (!newsroomId && (requested === "home" || requested === "sample" || requested === "login" || requested === "register" || requested === "newsrooms" || requested === "collaboration"))
    return { page: requested };
  const section = newsroomId ? segments[2] : requested;
  if (section === "activity") return { page: "home" };
  if (section === "brand" || section === "wordpress") return { page: "articles", newsroomId, panel: section };
  const page = section === "desk" ? "articles" : section;
  return {
    page: (pages.some((item) => item.id === page) ? page : "articles") as Page,
    id: page === "articles" ? segments[newsroomId ? 3 : 1] : undefined,
    newsroomId,
  };
}

function newsroomHash(newsroomId: string, page = "articles") {
  return page === "articles" ? `newsrooms/${newsroomId}` : `newsrooms/${newsroomId}/${page}`;
}

function readSession(key: string) {
  try { return sessionStorage.getItem(key); }
  catch { return null; }
}
const initialList: ArticleListState = {
  query: "",
  filter: "all",
  sort: "newest",
  mode: "all",
};
function savedList(key: string, role?: User["role"]) {
  const defaults = { ...initialList, ...(role === "reviewer" ? { filter: "review", sort: "oldest" } : {}) };
  try {
    return {
      ...defaults,
      ...JSON.parse(readSession(key) || "{}"),
    } as ArticleListState;
  } catch {
    return defaults;
  }
}

export default function App() {
  const [route, setRoute] = useState(routeFromHash);
  const deskPage = route.page === "articles" || route.page === "knowledge" || route.page === "brand-workflow" || route.page === "prompt-dedup" ||
    route.page === "brand-visibility" ||
    route.page === "preview" || (route.page === "profile" && !!route.newsroomId);
  const viewingNewsrooms = route.page === "newsrooms";
  const [account, setUser] = useState<User | null>(null);
  const isAdmin = account?.role === "admin";
  const [newsrooms, setNewsrooms] = useState<{
    username: string;
    rooms: Newsroom[];
    checkedRoomId?: string;
    error?: string;
  } | null>(null);
  const [newsroomAttempt, setNewsroomAttempt] = useState(0);
  const memberships = newsrooms?.username === account?.username ? newsrooms : null;
  const selectionKey = `folio.newsroom.${account?.username}`;
  const rememberedRoomId = account && !isAdmin ? readSession(selectionKey) : null;
  const requestedRoomId = isAdmin ? null : route.newsroomId ?? (deskPage ? rememberedRoomId : null);
  const selectedRoom = memberships?.rooms.find((item) => item.id === requestedRoomId);
  const workspaceRoom = selectedRoom ?? (!deskPage
    ? memberships?.rooms.find((item) => item.id === rememberedRoomId) ?? memberships?.rooms[0]
    : undefined);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const workspaceEnabled = !isAdmin && deskPage && !!account && !!memberships &&
    (!!selectedRoom || (!route.newsroomId && account.role !== "member"));
  const [previewArticleId, setPreviewArticleId] = useState<string | undefined>(undefined);
  const homeProfileOpenRef = useRef(false);
  const onHomeProfileOpenChange = useCallback((open: boolean) => {
    homeProfileOpenRef.current = open;
  }, []);
  const activeArticleId =
    route.page === "articles" && !route.calendarPlanId
      ? (route.id && route.id !== "new" ? route.id : previewArticleId)
      : undefined;
  const { data, error, connected, updatedAt, refresh, revalidate } =
    useWorkspace(workspaceEnabled || !!workspaceRoom, account?.username, workspaceRoom?.id, activeArticleId);
  const room = selectedRoom && data?.membership?.id === selectedRoom.id
    ? { ...selectedRoom, ...data.membership }
    : selectedRoom;
  const user = account && room ? { ...account, role: articleRole(room.role), canPublish: room.canPublish } : account;
  useLayoutEffect(() => {
    setActiveNewsroom(workspaceRoom?.id || "");
  }, [workspaceRoom?.id]);
  useEffect(() => {
    if (!selectedRoom) return;
    try { sessionStorage.setItem(selectionKey, selectedRoom.id); }
    catch { /* Session storage may be unavailable. */ }
  }, [selectedRoom?.id, selectionKey]);
  useEffect(() => {
    let active = true;
    api<User>("/auth/me")
      .then((value) => { if (active) setUser(value); })
      .catch(() => { if (active) setUser(null); })
      .finally(() => { if (active) setCheckingAuth(false); });
    const expired = () => {
      setActiveNewsroom("");
      setNewsrooms(null);
      setUser(null);
    };
    window.addEventListener("folio:session-expired", expired);
    return () => { active = false; window.removeEventListener("folio:session-expired", expired); };
  }, []);
  useEffect(() => {
    if (!account || isAdmin) return;
    let active = true;
    api<Newsroom[]>("/newsrooms")
      .then((rooms) => {
        if (active) setNewsrooms({ username: account.username, rooms, checkedRoomId: route.newsroomId });
      })
      .catch((cause: Error) => {
        if (active) setNewsrooms((previous) => ({
          username: account.username,
          rooms: previous?.username === account.username ? previous.rooms : [],
          checkedRoomId: route.newsroomId,
          error: cause instanceof ApiError && cause.status === 404
            ? "Máy chủ đang chạy chưa có tính năng tòa soạn. Hãy khởi động lại backend Folia rồi thử lại."
            : cause.message,
        }));
      });
    return () => { active = false; };
  }, [account?.username, isAdmin, route.newsroomId, viewingNewsrooms, newsroomAttempt]);
  const logout = async (keepInvitation = false) => {
    if (dirtyRef.current && !window.confirm("Bạn có thay đổi chưa lưu. Bỏ thay đổi và đăng xuất?")) return;
    try {
      await post("/auth/logout");
      dirtyRef.current = false;
      setActiveNewsroom("");
      setNewsrooms(null);
      setUser(null);
      if (!keepInvitation) navigate("");
    } catch (cause) {
      setToast(cause instanceof Error ? cause.message : "Chưa đăng xuất được. Hãy thử lại.");
    }
  };
  const [helpOpen, setHelpOpen] = useState(false);
  const [calendarOpen, setCalendarOpen] = useState(false);
  const [setupOpen, setSetupOpen] = useState(false);
  const [articleControls, setArticleControls] = useState<ArticleSidebarState | null>(null);
  const articleActionsRef = useRef<ArticleSidebarActions | null>(null);
  const [focusSearch, setFocusSearch] = useState(false);
  const [deskTool, setDeskTool] = useState<DeskTool | null>(null);
  const openTool = deskTool ?? route.panel;
  useEffect(() => {
    if (route.page !== "articles" || !route.id || route.id === "new") {
      setArticleControls(null);
      articleActionsRef.current = null;
    }
    if (route.page !== "articles" || route.id || route.calendarPlanId) {
      setPreviewArticleId(undefined);
    }
    if (
      route.page !== "home" &&
      route.page !== "newsrooms" &&
      !(route.page === "articles" && !route.id && !route.calendarPlanId)
    ) {
      homeProfileOpenRef.current = false;
    }
  }, [route.page, route.id, route.newsroomId, route.calendarPlanId]);
  useEffect(() => {
    if (route.page === "articles" && !route.id && !route.calendarPlanId && (workspaceEnabled || !!workspaceRoom)) {
      void revalidate().catch(() => {});
    }
  }, [route.page, route.id, route.calendarPlanId, workspaceEnabled, workspaceRoom?.id, revalidate]);
  useEffect(() => {
    setPreviewArticleId(undefined);
  }, [workspaceRoom?.id]);
  const [lists, setLists] = useState<Record<string, ArticleListState>>({});
  const [articleNavTick, setArticleNavTick] = useState(0);
  const listKey = room ? `folio.article-list.${user?.username}.${room.id}` : `folio.article-list.${user?.username}`;
  const list = lists[listKey] ?? savedList(listKey, user?.role);
  const updateArticleList = (value: Partial<ArticleListState>) => {
    const next = { ...list, ...value };
    setLists((current) => ({ ...current, [listKey]: next }));
    try { sessionStorage.setItem(listKey, JSON.stringify(next)); }
    catch { /* Session storage may be unavailable. */ }
  };
  const [toast, setToastState] = useState("");
  const setToast = useCallback((message: string) => {
    setToastState(message);
    if (message) notifyToast(message);
  }, []);
  const dirtyRef = useRef(false);
  const currentHash = useRef(window.location.hash);
  const currentRoute = useRef(route);
  const listScroll = useRef<Record<string, number>>({});

  const onDirtyChange = useCallback((dirty: boolean) => {
    dirtyRef.current = dirty;
  }, []);
  const navigate = useCallback((hash: string) => {
    if (window.location.hash === (hash ? `#${hash}` : "")) return true;
    if (
      dirtyRef.current &&
      !window.confirm("Bạn có thay đổi chưa lưu. Bỏ thay đổi và rời trang?")
    )
      return false;
    dirtyRef.current = false;
    window.location.hash = hash;
    return true;
  }, []);
  function newsroomDeleted(roomId: string, storagePending: boolean) {
    const articleListKey = `folio.article-list.${account?.username}.${roomId}`;
    try {
      if (sessionStorage.getItem(selectionKey) === roomId) sessionStorage.removeItem(selectionKey);
      sessionStorage.removeItem(articleListKey);
      sessionStorage.removeItem(`folio.brand-workflow.${account?.username}.${roomId}.set`);
    } catch { /* Session storage may be unavailable. */ }
    setLists(({ [articleListKey]: _removed, ...rest }) => rest);
    delete listScroll.current[roomId];
    setNewsrooms(previous => previous && ({ ...previous, rooms: previous.rooms.filter(item => item.id !== roomId) }));
    setNewsroomAttempt(attempt => attempt + 1);
    setDeskTool(null);
    setSetupOpen(false);
    setCalendarOpen(false);
    dirtyRef.current = false;
    setActiveNewsroom("");
    navigate("home");
    setToast(storagePending
      ? "Đã xóa tòa soạn. Máy chủ sẽ thử dọn tệp còn lại khi khởi động lại."
      : "Đã xóa tòa soạn vĩnh viễn.");
  }
  const navigateDesk = useCallback((page: string) => {
    return navigate(workspaceRoom ? newsroomHash(workspaceRoom.id, page) : page);
  }, [workspaceRoom?.id, navigate]);
  const adminPage = isAdminPage(route.page) ? route.page : "users";
  const evaluationId = adminPage === "evaluations" ? route.id : undefined;
  const evaluationSuffix = route.editorialCaseId ? `/bai/${route.editorialCaseId}` : route.factCheckReader ? "/bai" : route.calendarMemory ? "/ghi-nho" : route.brandReview ? `/doi-chieu${route.brandCaseId ? `/${route.brandCaseId}` : ""}` : route.acceptance != null ? `/nghiem-thu${route.acceptance ? `/${route.acceptance}` : ""}` : "";
  const adminHash = `admin/${adminPage}${route.usageLog ? "/nhat-ky" : ""}${evaluationId ? `/${evaluationId}${evaluationSuffix}` : ""}`;
  useEffect(() => {
    if (route.page === "register" && route.id) return;
    if (isAdmin) navigate(adminHash);
    else if (account && route.page === "operations") navigate("home");
  }, [account, isAdmin, route, adminHash, navigate]);
  const openArticleSearch = useCallback(() => {
    if (workspaceRoom && data?.articles.length === 0) return;
    if ((route.page === "articles" && !route.id) || navigateDesk("articles")) {
      setFocusSearch(true);
    }
  }, [workspaceRoom, data?.articles.length, route.page, route.id, navigateDesk]);
  useEffect(() => {
    if (!focusSearch || route.page !== "articles" || route.id || !data) return;
    document.querySelector<HTMLInputElement>('#main-content [aria-label="Tìm bài viết"]')?.focus();
    setFocusSearch(false);
  }, [data, focusSearch, route.page, route.id]);
  const wasConnectedRef = useRef(true);
  useEffect(() => {
    if (!workspaceEnabled || !data) {
      wasConnectedRef.current = true;
      return;
    }
    if (!connected && wasConnectedRef.current) {
      notifyToast({
        message: updatedAt
          ? `Mất kết nối máy chủ (lần tải gần nhất ${timeLabel(updatedAt)}).`
          : "Mất kết nối máy chủ. Các thao tác ghi cần kết nối.",
        tone: "warn",
        duration: 7000,
        undoLabel: "Thử lại",
        undoneMessage: "Đang thử kết nối lại…",
        system: true,
        onUndo: () => {
          void refresh().catch((e: Error) => setToast(e.message));
        },
      });
    } else if (connected && !wasConnectedRef.current) {
      notifyToast({
        message: "Đã kết nối lại máy chủ.",
        tone: "ok",
        system: true,
      });
    }
    wasConnectedRef.current = connected;
  }, [connected, data, workspaceEnabled, updatedAt, refresh, setToast]);
  useEffect(() => {
    const change = () => {
      if (
        dirtyRef.current &&
        !window.confirm("Bạn có thay đổi chưa lưu. Bỏ thay đổi và rời trang?")
      ) {
        history.replaceState(
          null,
          "",
          currentHash.current ||
          window.location.pathname + window.location.search,
        );
        return;
      }
      dirtyRef.current = false;
      if (currentRoute.current.page === "articles" && !currentRoute.current.id)
        listScroll.current[currentRoute.current.newsroomId || "legacy"] = window.scrollY;
      const next = routeFromHash();
      setDeskTool(null);
      currentRoute.current = next;
      currentHash.current = window.location.hash;
      setRoute(next);
      requestAnimationFrame(() =>
        window.scrollTo({
          top: next.page === "articles" && !next.id ? listScroll.current[next.newsroomId || "legacy"] || 0 : 0,
        }),
      );
    };
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (dirtyRef.current) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("hashchange", change);
    window.addEventListener("beforeunload", beforeUnload);
    return () => {
      window.removeEventListener("hashchange", change);
      window.removeEventListener("beforeunload", beforeUnload);
    };
  }, []);
  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if (event.defaultPrevented || document.querySelector('[role="dialog"][aria-modal="true"]')) return;
      const editing = (event.target as HTMLElement).closest(
        "input, textarea, select, [contenteditable]",
      );
      if (!isAdmin && (workspaceEnabled || (route.page === "profile" && user?.role !== "member" && !!user)) &&
        (event.metaKey || event.ctrlKey) && event.key === "k") {
        event.preventDefault();
        openArticleSearch();
      }
      if (
        workspaceEnabled &&
        (user?.role === "writer" || user?.role === "owner") &&
        !editing &&
        !event.ctrlKey &&
        !event.metaKey &&
        event.key === "n" &&
        !helpOpen &&
        !document.querySelector('[role="dialog"]')
      ) {
        event.preventDefault();
        if (room) navigate("home");
        else navigateDesk("articles/new");
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [workspaceEnabled, isAdmin, helpOpen, navigate, navigateDesk, openArticleSearch, room, route.page, user]);
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(""), 5000);
      return () => clearTimeout(timer);
    }
  }, [toast]);
  const onCreated = (article: Article) => {
    dirtyRef.current = false;
    navigateDesk(`articles/${article.id}`);
    void refresh().catch((err: Error) =>
      setToast(`Bài đã lưu nhưng chưa tải lại được: ${err.message}`),
    );
  };
  const sidebarRoom =
    room ??
    workspaceRoom ??
    memberships?.rooms.find((item) => item.id === readSession(selectionKey)) ??
    memberships?.rooms[0];
  const setup = useNewsroomSetup(
    !checkingAuth && user && !isAdmin ? sidebarRoom?.id : null,
    sidebarRoom?.id === workspaceRoom?.id ? data : null,
  );
  const {
    calendars: allRoomCalendars,
    startedCalendars,
    runningCount: runningCalendarCount,
    loading: calendarsLoading,
  } = useNewsroomCalendars(!checkingAuth && user && !isAdmin ? sidebarRoom?.id : null, {
    enabled: !checkingAuth && !!user && !isAdmin && !!sidebarRoom?.id,
    pollRunning:
      route.page === "articles" &&
      !route.id &&
      !route.calendarPlanId &&
      list.filter === "group_calendar",
  });
  const hasArticlesOrCalendars = Boolean(
    data?.articles.length || startedCalendars.length > 0,
  );
  const hideEmptyArticleList =
    route.page === "articles" &&
    !route.id &&
    !route.panel &&
    !route.calendarPlanId &&
    !!room &&
    data?.articles.length === 0 &&
    !calendarsLoading &&
    startedCalendars.length === 0;
  useEffect(() => {
    if (hideEmptyArticleList) window.location.replace("#home");
  }, [hideEmptyArticleList]);
  if (checkingAuth)
    return <main className="login-page"><div className="login-panel" role="status">Đang kiểm tra phiên đăng nhập…</div></main>;
  if (user && route.page === "register" && route.id) {
    return <main className="login-page">
      <section className="login-panel">
        <p className="login-kicker">Lời mời cộng tác</p>
        <h1>Chọn tài khoản</h1>
        <p className="login-subtitle">Bạn đang đăng nhập bằng @{user.username}. Đăng xuất để tạo tài khoản cho email được mời.</p>
        <button className="button button-primary" onClick={() => void logout(true)}>Đăng xuất và mở lời mời</button>
        <button className="button button-secondary" onClick={() => navigate("home")}>Về trang chủ</button>
        {toast && <p role="alert">{toast}</p>}
      </section>
    </main>;
  }
  if (!user) {
    if (route.page === "home" || route.page === "sample") {
      return <Home sample={route.page === "sample"} navigate={navigate} />;
    }
    return <Login key={route.id && route.page === "register" ? route.id : "auth"} invitation={route.page === "register" ? route.id : undefined} initialRegister={route.page === "register"} onHome={() => navigate("")} onLogin={(value) => {
      setActiveNewsroom("");
      setNewsrooms(null);
      setUser(value);
      if (value.role === "admin") navigate(adminHash);
      else if (route.page === "login" || route.page === "register") navigate("home");
    }} />;
  }
  if (isAdmin) {
    return <Suspense fallback={<main className="app-loading" role="status">Đang tải khu quản trị…</main>}>
      <AdminWorkspace page={adminPage} usageLog={route.usageLog} evaluationId={evaluationId} editorialCaseId={route.editorialCaseId}
        factCheckReader={route.factCheckReader} calendarMemory={route.calendarMemory} brandReview={route.brandReview} brandCaseId={route.brandCaseId} acceptance={route.acceptance} username={user.username}
        navigate={navigate} onLogout={() => void logout()} toast={toast} />
    </Suspense>;
  }
  const page = route.page === "login" || route.page === "register" || route.page === "operations" ? "home" : route.page;
  const retryNewsrooms = () => setNewsroomAttempt((attempt) => attempt + 1);
  const checkingRoom = deskPage && (!memberships || (!!route.newsroomId && !room && memberships.checkedRoomId !== route.newsroomId));
  const missingRoom = !!route.newsroomId && !room;
  const openCalendarList = () => {
    const targetRoomId = room?.id ?? sidebarRoom?.id;
    const targetKey = targetRoomId ? `folio.article-list.${user.username}.${targetRoomId}` : listKey;
    const current = lists[targetKey] ?? savedList(targetKey, user.role);
    const next = { ...current, filter: "group_calendar" };
    setLists((prev) => ({ ...prev, [targetKey]: next }));
    setArticleNavTick((n) => n + 1);
    try { sessionStorage.setItem(targetKey, JSON.stringify(next)); }
    catch { /* Session storage may be unavailable. */ }
    if (room || workspaceEnabled) navigateDesk("articles");
    else if (sidebarRoom) openNewsroom(sidebarRoom);
  };
  const openNewsroom = (selected: Newsroom, articleId?: string) => {
    if (!navigate(newsroomHash(selected.id, articleId ? `articles/${articleId}` : "articles"))) return;
    if (selected.role !== "owner" && !memberships?.rooms.some(item => item.id === selected.id)) {
      setToast(`Chào mừng bạn đến với ${selected.name}! Vai trò của bạn là ${roleLabels[selected.role].toLowerCase()}.`);
    }
    setNewsrooms({
      username: user.username,
      rooms: [...(memberships?.rooms ?? []).filter((item) => item.id !== selected.id), selected],
    });
  };
  const article = data?.articles.find((item) => item.id === route.id);
  const canManageRoomBrand = !!room && (user.role === "admin" || room.role === "owner");
  const availablePages = pages.filter((page) => page.id !== "preview" || import.meta.env.DEV);
  const allowedPage = availablePages.some((page) => page.id === route.page) &&
    !(route.page === "articles" && route.id === "new" && (user.role !== "writer" && user.role !== "owner"));
  const reviewCount =
    user.role === "reviewer" && data?.articles
      ? data.articles.filter((a) => a.status === "review").length
      : undefined;
  const workspaceName = workspaceRoom ? newsroomDisplayName(workspaceRoom.name, data?.brand.name) : data?.brand.name;
  const isFirstTimeOnboarding =
    !isAdmin &&
    !!memberships &&
    !memberships.error &&
    memberships.rooms.length === 0 &&
    (page === "home" || page === "newsrooms");
  const sidebarRole = sidebarRoom ? articleRole(sidebarRoom.role) : user.role;
  const canCreateInRoom = !!sidebarRoom && (sidebarRole === "writer" || sidebarRole === "owner");
  const canCreateInSidebar = canCreateInRoom || (workspaceEnabled && (user.role === "writer" || user.role === "owner"));

  return (
    <div className={`app-shell full-layout${isFirstTimeOnboarding ? "" : " has-sidebar"}`}>
      <a
        className="skip-link"
        href="#main-content"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main-content")?.focus();
        }}
      >
        Đến nội dung chính
      </a>

      {!isFirstTimeOnboarding && (
        <WorkspaceSidebar
          username={user.accountCode || user.username}
          accountName={user.displayName}
          userRole={sidebarRole}
          rooms={memberships?.rooms ?? (sidebarRoom ? [sidebarRoom] : [])}
          activeRoom={sidebarRoom}
          activeBrandName={room && sidebarRoom?.id === room.id ? data?.brand.name : undefined}
          activePage={page}
          articles={sidebarRoom ? (sidebarRoom.id === workspaceRoom?.id ? data?.articles : undefined) : workspaceEnabled ? data?.articles : undefined}
          articleFilter={(room ? list : savedList(sidebarRoom ? `folio.article-list.${user.username}.${sidebarRoom.id}` : listKey, user.role)).filter}
          calendarCount={startedCalendars.length}
          hasRunningCalendar={runningCalendarCount > 0}
          sourceCount={data ? data.sourceMembershipCount ?? 0 : undefined}
          reviewBadge={reviewCount}
          setupCompleted={setup.completed}
          setupTotal={setup.total}
          hasWorkspace={!!sidebarRoom || workspaceEnabled}
          showArticles={sidebarRoom ? sidebarRoom.id === workspaceRoom?.id && hasArticlesOrCalendars : workspaceEnabled}
          canCreateArticle={canCreateInSidebar}
          canManageBrand={sidebarRoom?.role === "owner"}
          articleControls={articleControls}
          onSelectHome={() => navigate("home")}
          onSelectRoom={(selected) => openNewsroom(selected)}
          onCreateNewsroom={() => navigate("newsrooms/new")}
          onSelectArticles={() => {
            if (room || workspaceEnabled) navigateDesk("articles");
            else if (sidebarRoom) openNewsroom(sidebarRoom);
          }}
          onSelectArticleFilter={(nextFilter) => {
            const targetRoomId = room?.id ?? sidebarRoom?.id;
            const targetKey = targetRoomId ? `folio.article-list.${user.username}.${targetRoomId}` : listKey;
            const current = lists[targetKey] ?? savedList(targetKey, user.role);
            const next = { ...current, filter: nextFilter };
            setLists((prev) => ({ ...prev, [targetKey]: next }));
            setArticleNavTick((n) => n + 1);
            try { sessionStorage.setItem(targetKey, JSON.stringify(next)); }
            catch { /* Session storage may be unavailable. */ }
            if (room || workspaceEnabled) navigateDesk("articles");
            else if (sidebarRoom) openNewsroom(sidebarRoom);
          }}
          onOpenArticle={(articleId) => {
            if (room || workspaceEnabled) navigateDesk(`articles/${articleId}`);
            else if (sidebarRoom) openNewsroom(sidebarRoom, articleId);
          }}
          onSelectBrand={() => {
            if (room || workspaceEnabled) navigateDesk("brand-workflow");
            else if (sidebarRoom) navigate(newsroomHash(sidebarRoom.id, "brand-workflow"));
          }}
          onArticleDocument={() => articleActionsRef.current?.selectDocument()}
          onArticlePublish={() => articleActionsRef.current?.selectPublish()}
          onArticleRestored={async () => { await articleActionsRef.current?.restored(); }}
          onSelectQuestions={() => {
            if (room || workspaceEnabled) navigateDesk("prompt-dedup");
            else if (sidebarRoom) navigate(newsroomHash(sidebarRoom.id, "prompt-dedup"));
          }}
          onSelectVisibility={() => {
            if (room || workspaceEnabled) navigateDesk("brand-visibility");
            else if (sidebarRoom) navigate(newsroomHash(sidebarRoom.id, "brand-visibility"));
          }}
          onOpenSources={() => {
            if (room || workspaceEnabled) navigateDesk("knowledge");
            else if (sidebarRoom) navigate(newsroomHash(sidebarRoom.id, "knowledge"));
          }}
          onOpenBrand={() => {
            if (workspaceRoom || workspaceEnabled) setDeskTool("brand");
            else if (sidebarRoom) navigate(newsroomHash(sidebarRoom.id, "brand"));
          }}
          onOpenSetupGuide={() => setSetupOpen(true)}
          onOpenProfile={() => navigateDesk("profile")}
          onOpenHelp={() => setHelpOpen(true)}
          onLogout={() => void logout()}
          onAcceptInvitation={(accepted) => {
            openNewsroom(accepted);
            retryNewsrooms();
          }}
          connected={connected}
          lastSyncedAt={updatedAt}
          onRetryConnection={() => {
            void refresh().catch((e: Error) => setToast(e.message));
          }}
        />
      )}

      <div className="main-shell">
        <main
          id="main-content"
          tabIndex={-1}
          className={`main-content page-${page}${isFirstTimeOnboarding ? " page-onboarding" : ""} ${route.id && route.id !== "new" ? "page-detail" : ""}`}
        >
          {isAdminPage(page) ? (
            <section className="newsrooms-panel newsrooms-panel-notice" role="alert">
              <h1>Trang dành cho quản trị viên</h1>
              <button className="button button-secondary" onClick={() => navigate("home")}>Về trang chủ</button>
            </section>
          ) : page === "home" || page === "newsrooms" ? (
            <WorkspaceHome
              key={`${user.username}:${route.homeCalendarId || ""}`}
              initialCalendarId={route.homeCalendarId}
              username={user.username}
              accountName={user.displayName}
              rooms={memberships?.rooms}
              activeRoomId={workspaceRoom?.id}
              workspace={data}
              workspaceError={error}
              workspaceConnected={connected}
              onArticleCreated={onCreated}
              loadError={memberships?.error}
              creating={!!route.createNewsroom}
              onCreatingChange={(creating) => navigate(creating ? "newsrooms/new" : "home")}
              onChoose={openNewsroom}
              onRetry={retryNewsrooms}
              navigate={navigate}
              onProfileOpenChange={onHomeProfileOpenChange}
              calendarCount={startedCalendars.length}
              runningCalendarCount={runningCalendarCount}
              onOpenCalendarList={openCalendarList}
            />
          ) : page === "sample" ? (
            <Suspense fallback={<div className="app-loading" role="status">Đang tải bài mẫu…</div>}>
              <SampleArticle inWorkspace navigate={navigate} />
            </Suspense>
          ) : page === "collaboration" ? (
            <Suspense fallback={<div className="app-loading" role="status">Đang tải…</div>}>
              <Collaboration username={user.username} onChoose={openNewsroom} />
            </Suspense>
          ) : checkingRoom ? (
            <div className="app-loading" role="status">Đang tải tòa soạn…</div>
          ) : missingRoom ? (
            <section className="newsrooms-panel newsrooms-panel-notice" role="alert">
              <h1>Không mở được tòa soạn</h1>
              <p>{memberships?.error || "Tòa soạn không có trong danh sách của tài khoản này."}</p>
              <button className="button button-secondary" onClick={() => navigate("newsrooms")}>Về danh sách tòa soạn</button>
            </section>
          ) : page === "profile" ? (
            <Suspense fallback={<div className="app-loading" role="status">Đang tải hồ sơ…</div>}>
              <Profile user={user} newsroomRole={room?.role} brand={data?.brand}
                onLogout={() => void logout()} onAccountUpdated={setUser} />
            </Suspense>
          ) : !workspaceEnabled ? (
            <section className="newsrooms-panel newsrooms-panel-notice">
              <h1>Mở một tòa soạn để xem bài viết</h1>
              <button className="button button-primary" onClick={() => navigate("newsrooms")}>Mở tòa soạn</button>
            </section>
          ) : !data ? (
            <div className="app-loading">
              {error ? (
                <>
                  <CircleHelp size={30} />
                  <h1>Chưa kết nối được workspace</h1>
                  <p>{error}</p>
                  <button
                    className="button button-primary"
                    onClick={() =>
                      void refresh().catch((e: Error) => setToast(e.message))
                    }
                  >
                    Thử kết nối lại
                  </button>
                  <button
                    className="text-link"
                    onClick={() => navigate("home")}
                  >
                    Về trang chủ <ArrowRight size={14} />
                  </button>
                </>
              ) : (
                <>
                  <Loader2 size={28} className="spin" />
                  <p>Đang tải bài viết…</p>
                </>
              )}
            </div>
          ) : hideEmptyArticleList ? (
            <div className="app-loading" role="status">Đang mở Trang chủ…</div>
          ) : (
            <>
              {!allowedPage ? <div className="empty" role="alert">
                <h2>Không có quyền truy cập</h2>
                <p>Vai trò {roleLabels[user.role].toLowerCase()} không sử dụng trang này.</p>
                <button className="button button-secondary" onClick={() => navigateDesk("articles")}>Về bài viết</button>
              </div> : <Suspense fallback={<div className="app-loading" role="status">Đang tải…</div>}>
                {route.page === "knowledge" && <Knowledge sources={data.sources} research={data.research} refresh={refresh} readOnly={user.role === "reviewer"} canEditPolicy={['owner', 'editor_in_chief'].includes(room?.role || '')} />}
              {/* One BrandWorkflow element for the three brand pages keeps its state across them. */}
              {(route.page === "brand-workflow" || route.page === "brand-visibility" ||
                (route.page === "prompt-dedup" && canManageRoomBrand)) && (room && canManageRoomBrand
                ? <BrandWorkflow key={room.id} resumeKey={"folio.brand-workflow." + user.username + "." + room.id}
                    isAdmin={user.role === "admin"}
                    view={route.page === "brand-visibility" ? "measure" : route.page === "prompt-dedup" ? "questions" : "profile"}
                    onNavigate={view => navigateDesk(view === "measure" ? "brand-visibility" : view === "questions" ? "prompt-dedup" : "brand-workflow")}
                    onApplied={refresh} onDirtyChange={onDirtyChange}
                    onOpenSources={() => navigateDesk("knowledge")} onOpenArticles={() => navigateDesk("articles")} />
                : <p role="alert">Bạn cần quyền chủ tòa soạn để quản lý hồ sơ và bộ câu hỏi.</p>)}
                {route.calendarPlanId && room && <CalendarTopicPage key={`${room.id}:${route.calendarPlanId}`}
                  planId={route.calendarPlanId} newsroomId={room.id} aiConfigured={!!data.ai?.configured}
                  canEdit={room.role !== "reviewer"} connected={connected}
                  onCancel={() => navigate(`home/calendar/${route.calendarPlanId}`)}
                  onOpenArticle={id => navigateDesk(`articles/${id}`)}
                  onStarted={openCalendarList} />}
                {route.page === "articles" && !route.calendarPlanId &&
                  (route.id === "new" ? (
                    <CreateArticlePage
                      data={data}
                      connected={connected}
                      onCreated={onCreated}
                      navigate={navigateDesk}
                      onOpenSources={() => navigateDesk("knowledge")}
                      onOpenQuestions={() => navigateDesk("prompt-dedup")}
                      onOpenCalendar={() => setCalendarOpen(true)}
                      onDirtyChange={onDirtyChange}
                    />
                  ) : route.id ? (
                    article ? (
                      article.summaryOnly ? (
                        <div className="app-loading" role="status">
                          <Loader2 size={24} className="spin" />
                          <p>Đang tải bài viết…</p>
                        </div>
                      ) : (
                      <ArticleDetail
                        role={user.role}
                        username={user.username}
                        canPublish={room ? room.role === "owner" || (room.role === "reviewer" && room.canPublish) : undefined}
                        newsroomId={room?.id}
                        key={`${listKey}:${article.id}`}
                        article={article}
                        brandName={data.brand.name}
                        sources={[
                          ...(article.evidenceSources || data.sources),
                          ...(article.evidenceHistory || []).filter(source => article.articleSources?.some(m => m.sourceId === source.id && m.removedAt)),
                        ]}
                        refresh={refresh}
                        notify={setToast}
                        connected={connected}
                        aiConfigured={!!data.ai?.configured}
                        researchConfigured={!!data.research?.configured}
                        onOpenSettings={() => setDeskTool("wordpress")}
                        onBack={() => navigateDesk("articles")}
                        onDirtyChange={onDirtyChange}
                        onSidebarStateChange={setArticleControls}
                        sidebarActionsRef={articleActionsRef}
                      />
                      )
                    ) : (
                      <div className="empty">
                        <h2>Không tìm thấy bài viết</h2>
                        <p>
                          Bài này không còn trong tòa soạn đang mở.
                        </p>
                        <button
                          className="button button-secondary"
                          onClick={() => navigateDesk("articles")}
                        >
                          Về bài viết
                        </button>
                      </div>
                    )
                  ) : route.panel && room && data.articles.length === 0 ? null : (
                    <Articles
                      key={listKey}
                      newsroomName={room ? workspaceName : undefined}
                      brand={data.brand}
                      sourceCount={data.sourceMembershipCount ?? data.sources.length}
                      initialPanelOpen={homeProfileOpenRef.current}
                      selectedArticleId={previewArticleId}
                      onSelectArticle={setPreviewArticleId}
                      deleteFromNewsroom={room?.role === "owner" && room.owner === account?.username
                        ? { id: room.id, refresh, notify: setToast }
                        : undefined}
                      newsroomId={room?.id}
                      onWorkspaceRefresh={refresh}
                      connected={connected}
                      calendars={startedCalendars}
                      allCalendars={allRoomCalendars}
                      calendarsLoading={calendarsLoading}
                      onOpenCalendar={canCreateInSidebar ? () => setCalendarOpen(true) : undefined}
                      navResetKey={articleNavTick}
                      role={user.role}
                      articles={data.articles}
                      onCreate={() => (room ? navigate("home") : navigateDesk("articles/new"))}
                      openArticle={(id) => navigateDesk(`articles/${id}`)}
                      state={list}
                      onStateChange={updateArticleList}
                      onSample={() => navigate("sample")}
                    />
                  ))}
                {route.page === "prompt-dedup" && !canManageRoomBrand && <PromptDedup readOnly={user.role === 'reviewer'} />}
                {route.page === "preview" && PreviewPage && user.role !== "member" && (
                  <Suspense fallback={<p role="status">Đang tải giao diện xem trước…</p>}>
                    <PreviewPage key={user.role} initialRole={user.role === "owner" ? "writer" : user.role} navigate={navigateDesk} />
                  </Suspense>
                )}
              </Suspense>}
            </>
          )}
        </main>
      </div>

      {sidebarRoom && setupOpen && canCreateInRoom && !setup.allDone && (
        <Modal
          open
          title="Hoàn thiện 3 bước khởi đầu"
          description="Cần tối thiểu 30 câu hỏi khách hàng để mở khóa tạo bài viết. Các bước dưới đây giúp tòa soạn sẵn sàng xuất bản chuẩn GEO."
          onOpenChange={setSetupOpen}
        >
          <ol className="newsroom-start-steps">
            <li className={setup.questionsDone ? "is-done" : undefined}>
              <span className="newsroom-start-marker" aria-hidden="true">
                {setup.questionsDone ? <Check size={13} strokeWidth={2.5} /> : "1"}
              </span>
              <div className="newsroom-start-copy">
                <strong>Tạo danh sách câu hỏi khách hàng ({setup.promptCount}/30)</strong>
                <p>Sinh đủ 30 câu hỏi khách hay hỏi AI để mở khóa tạo bài viết trúng ý.</p>
              </div>
              <div className="newsroom-start-actions">
                <button
                  type="button"
                  className="button button-secondary"
                  onClick={() => {
                    setSetupOpen(false);
                    if (room) navigateDesk("prompt-dedup");
                    else navigate(newsroomHash(sidebarRoom.id, "prompt-dedup"));
                  }}
                >
                  <MessageSquareText size={14} aria-hidden="true" /> {setup.questionsDone ? "Xem câu hỏi" : "Tạo câu hỏi"}
                </button>
              </div>
            </li>

            <li className={setup.knowledgeDone ? "is-done" : undefined}>
              <span className="newsroom-start-marker" aria-hidden="true">
                {setup.knowledgeDone ? <Check size={13} strokeWidth={2.5} /> : "2"}
              </span>
              <div className="newsroom-start-copy">
                <strong>Dựng kho tri thức có trích dẫn</strong>
                <p>Thêm trang web chính thức hoặc tài liệu để kiểm chứng số liệu.</p>
              </div>
              <div className="newsroom-start-actions">
                <button
                  type="button"
                  className="button button-secondary"
                  onClick={() => {
                    setSetupOpen(false);
                    if (room) navigateDesk("knowledge");
                    else navigate(newsroomHash(sidebarRoom.id, "knowledge"));
                  }}
                >
                  <BookOpen size={14} aria-hidden="true" /> Kho tri thức
                </button>
              </div>
            </li>

            <li className={setup.calendarDone ? "is-done" : undefined}>
              <span className="newsroom-start-marker" aria-hidden="true">
                {setup.calendarDone ? <Check size={13} strokeWidth={2.5} /> : "3"}
              </span>
              <div className="newsroom-start-copy">
                <strong>Lập lịch nội dung 4 tuần</strong>
                <p>Gom câu hỏi thành kế hoạch nhiều bài viết có liên kết nội bộ.</p>
              </div>
              <div className="newsroom-start-actions">
                <button
                  type="button"
                  className="button button-secondary"
                  onClick={() => {
                    setSetupOpen(false);
                    if (workspaceRoom) setCalendarOpen(true);
                    else {
                      setCalendarOpen(true);
                      openNewsroom(sidebarRoom);
                    }
                  }}
                >
                  <CalendarDays size={14} aria-hidden="true" /> Lập lịch
                </button>
              </div>
            </li>

          </ol>
        </Modal>
      )}
      {data && canCreateInSidebar && (
        <Modal
          open={calendarOpen}
          title="Lập lịch nội dung"
          description="Chọn bộ câu hỏi khách hàng để lập lịch 4 tuần. Khi bắt đầu, hệ thống tạo từng bài và đưa sang chờ duyệt."
          onOpenChange={setCalendarOpen}
        >
          {calendarOpen && (
            <Suspense fallback={<p role="status">Đang tải lịch nội dung…</p>}>
            <ContentCalendar
              newsroomId={room?.id}
              aiConfigured={data.mode === "ai-enabled"}
              onCancel={() => setCalendarOpen(false)}
              onReview={id => {
                if (!room) return;
                setCalendarOpen(false);
                navigate(`newsrooms/${room.id}/calendar/${id}`);
              }}
              openPrompts={() => {
                setCalendarOpen(false);
                navigateDesk("prompt-dedup");
              }}
            />
            </Suspense>
          )}
        </Modal>
      )}
      {data && openTool && (
        <Modal
          open
          wide
          title="Cài đặt tòa soạn"
          description={workspaceName || data.brand.name}
          onOpenChange={(open) => {
            if (open) return;
            if (dirtyRef.current) {
              if (!window.confirm("Bỏ thay đổi hồ sơ chưa lưu?")) return;
              dirtyRef.current = false;
            }
            setDeskTool(null);
            if (route.panel) navigateDesk("articles");
          }}
        >
          <Suspense fallback={<p role="status">Đang tải cài đặt…</p>}>
            <Brand
              onEditProfile={() => { setDeskTool(null); navigateDesk("brand-workflow"); }}
              newsroom={sidebarRoom ? { id: sidebarRoom.id, name: sidebarRoom.name, owner: sidebarRoom.owner, role: sidebarRoom.role, articleCount: data.articles.length, sourceCount: data.sourceMembershipCount ?? 0 } : undefined}
              onDeleted={sidebarRoom?.owner === account?.username ? newsroomDeleted : undefined}
              brand={data.brand}
              readOnly={user.role !== "admin" && sidebarRoom?.role !== "owner"}
              showConnection={openTool === "wordpress"}
              refresh={refresh}
              notify={setToast}
              onDirtyChange={onDirtyChange}
            />
          </Suspense>
        </Modal>
      )}
      <Modal
        open={helpOpen}
        onOpenChange={setHelpOpen}
        title="Sử dụng Folia"
        className="help-dialog"
      >
        {helpOpen && (
          <Suspense fallback={<p role="status">Đang tải hướng dẫn…</p>}>
            <UserGuide canCreateArticle={workspaceEnabled && (user.role === "writer" || user.role === "owner")}
              onCreateArticle={() => {
                setHelpOpen(false);
                if (room) navigate("home");
                else navigateDesk("articles/new");
              }}/>
          </Suspense>
        )}
      </Modal>
      <ToastHost />
    </div>
  );
}
