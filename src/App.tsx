import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Building2,
  Check,
  CircleHelp,
  FileText,
  FlaskConical,
  House,
  Loader2,
  Maximize2,
  Minimize2,
  Search,
  Settings2,
  Sparkles,
  UserRound,
  X,
} from "lucide-react";
import type { AdminPage, Article, NavigationPage, Page } from "./types";
import { Modal, timeLabel } from "./components";
import { useWorkspace } from "./app/useWorkspace";
import Home from "./features/public/Home";
import SampleArticle from "./features/public/SampleArticle";
import WorkspaceHome from "./features/dashboard/WorkspaceHome";
import BrandMark, { BrandName } from "./BrandMark";
import Articles, { type ArticleListState } from "./features/articles/Articles";
import ArticleDetail from "./features/articles/ArticleDetail";
import CreateArticlePage from "./features/articles/CreateArticlePage";
import Knowledge from "./pages/Knowledge";
import Brand from "./pages/Brand";
import BrandWorkflow from "./pages/BrandWorkflow";
import PromptDedup from "./pages/PromptDedup";
import Profile from "./features/dashboard/Profile";
import Newsrooms from "./features/dashboard/Newsrooms";
import { InvitationNotifications } from "./features/newsrooms/members/InvitationNotifications";
import { ManageNewsroomMembers } from "./features/newsrooms/members/NewsroomMembers";
import { articleRole, type Newsroom } from "./features/newsrooms/types";
import Collaboration from "./pages/Collaboration";
import { roleLabels, type User } from "./auth";
import Login from "./features/public/Login";
import { api, ApiError, post, setActiveNewsroom } from "./api";
import { newsroomDisplayName } from "./app/newsroomIdentity";
import WorkspaceNavigation, { type WorkspaceNavItem } from "./WorkspaceNavigation";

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
  { id: "brand-workflow", name: "Thương hiệu", icon: Sparkles, group: "Công việc" },
  { id: "prompt-dedup", name: "Lọc trùng prompt", icon: FlaskConical, group: "Công cụ" },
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
type DeskTool = "brand" | "knowledge" | "wordpress";
type Route = { page: NavigationPage | "sample" | "login" | "register"; id?: string; newsroomId?: string; panel?: DeskTool; createNewsroom?: boolean; editorialCaseId?: string; calendarMemory?: boolean; brandReview?: boolean; brandCaseId?: string };

function isAdminPage(page: string): page is AdminPage {
  return page === "users" || page === "agents" || page === "errors" || page === "evaluations";
}

function routeFromHash(): Route {
  const segments = window.location.hash
    .slice(1)
    .replace(/^\/+/, "")
    .split("/");
  const [requested, second, third, fourth, fifth] = segments;
  if (requested === "admin") return {
    page: isAdminPage(second) ? second : "users",
    id: second === "evaluations" && (/^UC-(0[1-9]|1[01])$/.test(third) || third === "safety") ? third : undefined,
    editorialCaseId: second === "evaluations" && third === "UC-05" && fourth === "bai" &&
      /^uc05-\d+$/.test(fifth) ? fifth : undefined,
    calendarMemory: second === "evaluations" && third === "UC-09" && fourth === "ghi-nho",
    brandReview: second === "evaluations" && (third === "UC-01" || third === "UC-07") && fourth === "doi-chieu",
    brandCaseId: fourth === "doi-chieu" && /^[iv]\d+$/.test(fifth) ? fifth : undefined,
  };
  if (requested === "users") return { page: "users" };
  if (requested === "newsrooms" && second === "new") return { page: "newsrooms", createNewsroom: true };
  const newsroomId = requested === "newsrooms" ? second : undefined;
  if (!requested) return { page: "home" };
  if (!newsroomId && (requested === "home" || requested === "sample" || requested === "login" || requested === "register" || requested === "newsrooms" || requested === "collaboration"))
    return { page: requested };
  const section = newsroomId ? segments[2] : requested;
  if (section === "activity") return { page: "home" };
  if (section === "brand" || section === "knowledge") return { page: "articles", newsroomId, panel: section };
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
  const deskPage = route.page === "articles" || route.page === "brand-workflow" || route.page === "prompt-dedup" ||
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
  const requestedRoomId = isAdmin ? null : route.newsroomId ?? (deskPage && account ? readSession(selectionKey) : null);
  const selectedRoom = memberships?.rooms.find((item) => item.id === requestedRoomId);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const workspaceEnabled = !isAdmin && deskPage && !!account && !!memberships &&
    (!!selectedRoom || (!route.newsroomId && account.role !== "member"));
  const { data, error, connected, updatedAt, refresh } =
    useWorkspace(workspaceEnabled, account?.username, selectedRoom?.id);
  const room = selectedRoom && data?.membership?.id === selectedRoom.id
    ? { ...selectedRoom, ...data.membership }
    : selectedRoom;
  const user = account && room ? { ...account, role: articleRole(room.role), canPublish: room.canPublish } : account;
  useLayoutEffect(() => {
    setActiveNewsroom(selectedRoom?.id || "");
  }, [selectedRoom?.id]);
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
  const logout = async () => {
    if (dirtyRef.current && !window.confirm("Bạn có thay đổi chưa lưu. Bỏ thay đổi và đăng xuất?")) return;
    try {
      await post("/auth/logout");
      dirtyRef.current = false;
      setActiveNewsroom("");
      setNewsrooms(null);
      setUser(null);
      navigate("");
    } catch (cause) {
      setToast(cause instanceof Error ? cause.message : "Chưa đăng xuất được. Hãy thử lại.");
    }
  };
  const [helpOpen, setHelpOpen] = useState(false);
  const [focusSearch, setFocusSearch] = useState(false);
  const [deskTool, setDeskTool] = useState<DeskTool | null>(null);
  const openTool = deskTool ?? route.panel;
  const [isFullscreen, setIsFullscreen] = useState(() => !!document.fullscreenElement);
  const [lists, setLists] = useState<Record<string, ArticleListState>>({});
  const listKey = room ? `folio.article-list.${user?.username}.${room.id}` : `folio.article-list.${user?.username}`;
  const list = lists[listKey] ?? savedList(listKey, user?.role);
  const [toast, setToast] = useState("");
  const dirtyRef = useRef(false);
  const currentHash = useRef(window.location.hash);
  const currentRoute = useRef(route);
  const listScroll = useRef<Record<string, number>>({});

  useEffect(() => {
    const handleFs = () => setIsFullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", handleFs);
    return () => document.removeEventListener("fullscreenchange", handleFs);
  }, []);

  const toggleFullscreen = useCallback(() => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    } else {
      document.exitFullscreen().catch(() => {});
    }
  }, []);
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
  const navigateDesk = useCallback((page: string) => {
    return navigate(room ? newsroomHash(room.id, page) : page);
  }, [room?.id, navigate]);
  const adminPage = isAdminPage(route.page) ? route.page : "users";
  const evaluationId = adminPage === "evaluations" ? route.id : undefined;
  const evaluationSuffix = route.editorialCaseId ? `/bai/${route.editorialCaseId}` : route.calendarMemory ? "/ghi-nho" : route.brandReview ? `/doi-chieu${route.brandCaseId ? `/${route.brandCaseId}` : ""}` : "";
  const adminHash = `admin/${adminPage}${evaluationId ? `/${evaluationId}` : ""}${evaluationSuffix}`;
  useEffect(() => {
    if (isAdmin) navigate(adminHash);
  }, [isAdmin, route, adminHash, navigate]);
  const openArticleSearch = useCallback(() => {
    if ((route.page === "articles" && !route.id) || navigateDesk("articles")) {
      setFocusSearch(true);
    }
  }, [route.page, route.id, navigateDesk]);
  useEffect(() => {
    if (!focusSearch || route.page !== "articles" || route.id || !data) return;
    document.querySelector<HTMLInputElement>('#main-content [aria-label="Tìm bài viết"]')?.focus();
    setFocusSearch(false);
  }, [data, focusSearch, route.page, route.id]);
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
      if (event.key === "Escape") setHelpOpen(false);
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
        navigateDesk("articles/new");
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [workspaceEnabled, isAdmin, helpOpen, navigateDesk, openArticleSearch, route.page, user]);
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
  if (checkingAuth)
    return <main className="login-page"><div className="login-panel" role="status">Đang kiểm tra phiên đăng nhập…</div></main>;
  if (!user) {
    if (route.page === "home" || route.page === "sample") {
      return <Home sample={route.page === "sample"} navigate={navigate} />;
    }
    return <Login initialRegister={route.page === "register"} onHome={() => navigate("")} onLogin={(value) => {
      setActiveNewsroom("");
      setNewsrooms(null);
      setUser(value);
      if (value.role === "admin") navigate(adminHash);
      else if (route.page === "login" || route.page === "register") navigate("home");
    }} />;
  }
  if (isAdmin) {
    return <Suspense fallback={<main className="app-loading" role="status">Đang tải khu quản trị…</main>}>
      <AdminWorkspace page={adminPage} evaluationId={evaluationId} editorialCaseId={route.editorialCaseId}
        calendarMemory={route.calendarMemory} brandReview={route.brandReview} brandCaseId={route.brandCaseId} username={user.username}
        navigate={navigate} onLogout={() => void logout()} toast={toast} />
    </Suspense>;
  }
  const page = route.page === "login" || route.page === "register" ? "home" : route.page;
  const retryNewsrooms = () => setNewsroomAttempt((attempt) => attempt + 1);
  const checkingRoom = deskPage && (!memberships || (!!route.newsroomId && !room && memberships.checkedRoomId !== route.newsroomId));
  const missingRoom = !!route.newsroomId && !room;
  const openNewsroom = (selected: Newsroom, articleId?: string) => {
    if (!navigate(newsroomHash(selected.id, articleId ? `articles/${articleId}` : "articles"))) return;
    setNewsrooms({
      username: user.username,
      rooms: [...(memberships?.rooms ?? []).filter((item) => item.id !== selected.id), selected],
    });
  };
  const article = data?.articles.find((item) => item.id === route.id);
  const availablePages = pages.filter((page) => page.id !== "preview" || import.meta.env.DEV);
  const current = availablePages.find((item) => item.id === route.page) || pages[0];
  const allowedPage = availablePages.some((page) => page.id === route.page) &&
    !(route.page === "articles" && route.id === "new" && (user.role !== "writer" && user.role !== "owner"));
  const articlePageName = user.role === "reviewer" ? "Hàng chờ duyệt" : "Bài viết";

  const navTabs: WorkspaceNavItem[] = [
    { id: "home", name: "Trang chủ", icon: House },
    { id: "newsrooms", name: "Tòa soạn", icon: Building2 },
    { id: "profile", name: "Hồ sơ", icon: UserRound },
  ];
  if (workspaceEnabled) for (const p of availablePages) {
    if (p.id === "brand-workflow" || p.id === "profile" || p.id === "preview" || p.id === "prompt-dedup" || (route.newsroomId && p.id === "articles")) continue;
    let badge: number | undefined;
    let badgeLabel: string | undefined;
    if (p.id === "articles" && user.role === "reviewer" && data?.articles) {
      const count = data.articles.filter((a) => a.status === "review").length;
      if (count > 0) {
        badge = count;
        badgeLabel = `${count} bài chờ duyệt`;
      }
    }
    const shortLabel =
      p.id === "articles"
        ? user.role === "reviewer"
          ? "Chờ duyệt"
          : "Bài viết"
        : p.name;
    navTabs.push({
      id: p.id,
      name: p.id === "articles" ? articlePageName : p.name,
      shortLabel,
      icon: p.icon,
      badge,
      badgeLabel,
      secondary: p.id !== "articles",
    });
  }
  const pageTitle = page === "sample" ? "Bài mẫu" : page === "articles"
    ? (route.newsroomId ? "Bài viết" : articlePageName)
    : current.name;
  const activeNav = page === "sample" ? undefined : route.newsroomId ? "newsrooms" : page;
  const workspaceName = room ? newsroomDisplayName(room.name, data?.brand.name) : data?.brand.name;
  return (
    <div className="app-shell full-layout">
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

      <div className="main-shell">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="topbar-brand"
              onClick={() => navigate("home")}
              aria-label="Folia — về trang chủ"
            >
              <BrandMark />
              <span className="brand-text">
                <BrandName />
              </span>
            </button>
          </div>
          <WorkspaceNavigation
            tabs={navTabs}
            activeId={activeNav}
            onSelect={(pageId) => {
              if (pageId === "home" || pageId === "newsrooms" || pageId === "collaboration") navigate(pageId);
              else navigateDesk(pageId);
            }}
          />

          <div className="topbar-right">
            {workspaceEnabled && (!room || (data?.articles.length && (route.page !== "articles" || route.id))) ? <button
              className="topbar-search-trigger"
              onClick={openArticleSearch}
              title="Tìm kiếm bài viết (Ctrl K)"
            >
              <Search size={14} />
              <span>Tìm bài viết...</span>
              <kbd>Ctrl K</kbd>
            </button> : null}

            {data && <button className="icon-button" onClick={() => setHelpOpen(true)} aria-label="Hướng dẫn sử dụng Folia" title="Hướng dẫn sử dụng Folia">
              <CircleHelp size={17} />
            </button>}

            <InvitationNotifications key={user.username} onAccept={(accepted) => {
              openNewsroom(accepted);
              retryNewsrooms();
            }} />

            <button
              className="topbar-user-pill"
              onClick={() => navigateDesk("profile")}
              title={`Hồ sơ: ${user.username} (${roleLabels[room?.role ?? user.role]})`}
              aria-label="Xem hồ sơ cá nhân"
            >
              <span className="topbar-user-avatar" aria-hidden="true">
                {user.username.slice(0, 1).toUpperCase()}
              </span>
              <span className="topbar-user-name">
                {user.username.charAt(0).toUpperCase() + user.username.slice(1)}
              </span>
            </button>

            <button
              className="topbar-fullscreen-btn"
              onClick={toggleFullscreen}
              title={isFullscreen ? "Thu nhỏ (Esc)" : "Toàn màn hình (F11)"}
              aria-label={isFullscreen ? "Thoát toàn màn hình" : "Chế độ toàn màn hình"}
            >
              {isFullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
            </button>
          </div>
        </header>
        {((deskPage && (!route.id || route.id === "new")) || page === "sample") && (
          <nav className="topbar-breadcrumb" aria-label="Đường dẫn điều hướng">
            {room && workspaceName && <>
              <button className="breadcrumb-item breadcrumb-ancestor breadcrumb-newsrooms" onClick={() => navigate("newsrooms")}>
                Tòa soạn
              </button>
              <span className="breadcrumb-separator breadcrumb-newsrooms" aria-hidden="true">/</span>
              <button
                className="breadcrumb-item breadcrumb-workspace"
                onClick={() => navigate(newsroomHash(room.id))}
                title={workspaceName}
              >
                <span>{workspaceName}</span>
              </button>
              <span className="breadcrumb-separator" aria-hidden="true">/</span>
            </>}

            {route.id ? (
              <button
                className="breadcrumb-item breadcrumb-ancestor"
                onClick={() => navigateDesk("articles")}
                title="Quay lại danh sách bài viết"
              >
                {pageTitle}
              </button>
            ) : (
              <span className="breadcrumb-item breadcrumb-current">
                {pageTitle}
              </span>
            )}

            {route.id === "new" && (
              <>
                <span className="breadcrumb-separator" aria-hidden="true">/</span>
                <span
                  className="breadcrumb-item breadcrumb-article"
                  aria-current="page"
                >
                  Tạo bài viết mới
                </span>
              </>
            )}
          </nav>
        )}
        <main
          id="main-content"
          tabIndex={-1}
          className={`main-content page-${page} ${route.id && route.id !== "new" ? "page-detail" : ""}`}
        >
          {isAdminPage(page) ? (
            <section className="newsrooms-panel" role="alert">
              <h1>Trang dành cho quản trị viên</h1>
              <button className="button button-secondary" onClick={() => navigate("home")}>Về trang chủ</button>
            </section>
          ) : page === "home" ? (
            <WorkspaceHome
              key={user.username} rooms={memberships?.rooms}
              activeRoomId={readSession(selectionKey)} loadError={memberships?.error}
              onRetry={retryNewsrooms} navigate={navigate}
            />
          ) : page === "sample" ? (
            <SampleArticle inWorkspace navigate={navigate} />
          ) : page === "newsrooms" ? (
            <Newsrooms
              rooms={memberships?.rooms}
              listError={memberships?.error}
              creating={!!route.createNewsroom}
              onCreatingChange={(creating) => navigate(creating ? "newsrooms/new" : "newsrooms")}
              onRetry={retryNewsrooms}
              onChoose={openNewsroom}
            />
          ) : page === "collaboration" ? (
            <Collaboration username={user.username} onChoose={openNewsroom} />
          ) : checkingRoom ? (
            <div className="app-loading" role="status">Đang tải tòa soạn…</div>
          ) : missingRoom ? (
            <section className="newsrooms-panel" role="alert">
              <h1>Không mở được tòa soạn</h1>
              <p>{memberships?.error || "Tòa soạn không có trong danh sách của tài khoản này."}</p>
              <button className="button button-secondary" onClick={() => navigate("newsrooms")}>Về danh sách tòa soạn</button>
            </section>
          ) : page === "profile" ? (
            <Profile user={user} newsroomRole={room?.role} brand={data?.brand}
              onLogout={() => void logout()} onOpenHelp={() => setHelpOpen(true)} />
          ) : !workspaceEnabled ? (
            <section className="newsrooms-panel">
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
          ) : (
            <>
              {!connected && (
                <div className="warning-banner" role="alert">
                  <span>
                    Mất kết nối máy chủ. Dữ liệu lần tải gần nhất
                    {updatedAt ? ` lúc ${timeLabel(updatedAt)}` : ""}; các thao
                    tác ghi cần kết nối.
                  </span>
                  <button
                    className="text-link"
                    onClick={() =>
                      void refresh().catch((e: Error) => setToast(e.message))
                    }
                  >
                    Thử lại
                  </button>
                </div>
              )}
              {!allowedPage ? <div className="empty" role="alert">
                <h2>Không có quyền truy cập</h2>
                <p>Vai trò {roleLabels[user.role].toLowerCase()} không sử dụng trang này.</p>
                <button className="button button-secondary" onClick={() => navigateDesk("articles")}>Về bài viết</button>
              </div> : <>
              {room && (user.role === "admin" || room.role === "owner") &&
                (route.page === "brand-workflow" || (route.page === "articles" && !route.id)) &&
                <nav className="brand-workflow-nav" aria-label="Công việc tòa soạn">
                  <a href={`#${newsroomHash(room.id)}`} aria-current={route.page === "articles" ? "page" : undefined}>Bài viết</a>
                  <a href={`#${newsroomHash(room.id, "brand-workflow")}`} aria-current={route.page === "brand-workflow" ? "page" : undefined}>Thương hiệu</a>
                </nav>}
              {route.page === "brand-workflow" && (room && (user.role === "admin" || room.role === "owner")
                ? <BrandWorkflow key={room.id} resumeKey={"folio.brand-workflow." + user.username + "." + room.id} onApplied={refresh} />
                : <p role="alert">Bạn cần quyền chủ tòa soạn để quản lý hồ sơ và bộ câu hỏi.</p>)}
              {route.page === "articles" &&
                (route.id === "new" ? (
                  <CreateArticlePage
                    data={data}
                    connected={connected}
                    onCreated={onCreated}
                    navigate={navigateDesk}
                    onOpenSources={() => setDeskTool("knowledge")}
                    onDirtyChange={onDirtyChange}
                  />
                ) : route.id ? (
                  article ? (
                    <ArticleDetail
                      role={user.role}
                      canPublish={room ? room.canPublish : undefined}
                      newsroomId={room?.id}
                      key={`${listKey}:${article.id}`}
                      article={article}
                      sources={article.evidenceSources || data.sources}
                      refresh={refresh}
                      notify={setToast}
                      connected={connected}
                      aiConfigured={!!data.ai?.configured}
                      researchConfigured={!!data.research?.configured}
                      librarySourceCount={data.sources.filter((source) => source.origin === "web").length}
                      onOpenSources={() => setDeskTool("knowledge")}
                      onOpenSettings={() => setDeskTool("wordpress")}
                      onDirtyChange={onDirtyChange}
                    />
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
                ) : (
                  <Articles
                    key={listKey}
                    newsroomName={room ? workspaceName : undefined}
                    brand={room ? data.brand : undefined}
                    aiConfigured={data.mode === "ai-enabled"}
                    openPrompts={() => navigateDesk("prompt-dedup")}
                    role={user.role}
                    articles={data.articles}
                    onCreate={() => navigateDesk("articles/new")}
                    openArticle={(id) => navigateDesk(`articles/${id}`)}
                    state={list}
                    onStateChange={(value) => {
                      const next = { ...list, ...value };
                      setLists((current) => ({ ...current, [listKey]: next }));
                      try { sessionStorage.setItem(listKey, JSON.stringify(next)); }
                      catch { /* Session storage may be unavailable. */ }
                    }}
                    onSample={() => navigate("sample")}
                    tools={<>
                      {room?.role === "owner" && <ManageNewsroomMembers newsroom={room} />}
                      <button className="button button-secondary" onClick={() => setDeskTool("knowledge")}>
                        <BookOpen size={15} /> Nguồn tài liệu <small>{data.sources.length}</small>
                      </button>
                      <button className="button button-secondary" onClick={() => setDeskTool("brand")}>
                        <Settings2 size={15} /> Cài đặt tòa soạn
                      </button>
                    </>}
                  />
                ))}
              {route.page === "prompt-dedup" && <PromptDedup readOnly={user.role === 'reviewer'} />}
              {route.page === "preview" && PreviewPage && user.role !== "member" && (
                <Suspense fallback={<p role="status">Đang tải giao diện xem trước…</p>}>
                  <PreviewPage key={user.role} initialRole={user.role === "owner" ? "writer" : user.role} navigate={navigateDesk} />
                </Suspense>
              )}
              </>}
            </>
          )}
        </main>
      </div>

      {data && openTool && (
        <Modal
          open
          wide
          title={openTool === "knowledge" ? "Nguồn tài liệu" : "Cài đặt tòa soạn"}
          description={workspaceName || data.brand.name}
          onOpenChange={(open) => {
            if (open) return;
            if (openTool !== "knowledge" && dirtyRef.current) {
              if (!window.confirm("Bỏ thay đổi hồ sơ chưa lưu?")) return;
              dirtyRef.current = false;
            }
            setDeskTool(null);
            if (route.panel) navigateDesk("articles");
          }}
        >
          {openTool === "knowledge" ? (
            <Knowledge sources={data.sources} research={data.research} refresh={refresh} readOnly={user.role === "reviewer"} />
          ) : (
            <Brand
              onEditProfile={() => { setDeskTool(null); navigateDesk("brand-workflow"); }}
              newsroom={room ? { name: room.name, owner: room.owner, role: room.role, articleCount: data.articles.length, sourceCount: data.sources.length } : undefined}
              brand={data.brand}
              readOnly={user.role !== "admin" && room?.role !== "owner"}
              showConnection={openTool === "wordpress" || route.panel === "brand"}
              refresh={refresh}
              notify={setToast}
              onDirtyChange={onDirtyChange}
            />
          )}
        </Modal>
      )}
      <Modal
        open={helpOpen}
        onOpenChange={setHelpOpen}
        title="Sử dụng Folia"
        description="Tìm tòa soạn, cộng tác và làm việc với bài viết."
      >
        <div className="help-content">
          <ol>
            <li><strong>Tòa soạn.</strong> Tạo không gian mới hoặc mở tòa soạn bạn đã tham gia.</li>
            <li><strong>Cộng tác.</strong> Xem các bài đang làm cùng thành viên khác.</li>
            <li>
              <strong>Tạo bài viết.</strong> Nhập chủ đề và nguồn nghiên cứu để Folia tạo bản thảo.
            </li>
            <li>
              <strong>Đọc và đối chiếu.</strong> Mở câu cần xử lý để xem bằng
              chứng và nguồn tương ứng.
            </li>
            <li>
              <strong>Sửa và kiểm lại.</strong> Mở Dàn ý và nội dung để sửa bài, hoặc bôi đen một đoạn và gửi nhận xét cho AI.
            </li>
            <li>
              <strong>Duyệt bản đủ điều kiện.</strong> Bài lên trang thử nghiệm
              local hoặc tiếp tục luồng xuất bản WordPress khi đủ điều kiện.
            </li>
          </ol>
          <div className="help-shortcuts">
            {(user.role === "writer" || user.role === "owner") && <span>
              <kbd>N</kbd>Tạo bài
            </span>}
            <span>
              <kbd>Ctrl K</kbd>Tìm bài
            </span>
            <span>
              <kbd>Esc</kbd>Đóng hộp thoại
            </span>
          </div>
          {workspaceEnabled && (user.role === "writer" || user.role === "owner") && <button
            className="button button-primary full-width"
            onClick={() => {
              setHelpOpen(false);
              navigateDesk("articles/new");
            }}
          >
            Tạo bài viết <ArrowRight size={16} />
          </button>}
        </div>
      </Modal>
      {toast && (
        <div role="status" className="toast">
          <Check size={17} />
          <span>{toast}</span>
          <button
            className="icon-button"
            onClick={() => setToast("")}
            aria-label="Đóng thông báo"
          >
            <X size={15} />
          </button>
        </div>
      )}
    </div>
  );
}
