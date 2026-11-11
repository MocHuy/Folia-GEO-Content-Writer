import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import {
  Activity as ActivityIcon,
  ArrowRight,
  BookOpen,
  Check,
  CircleHelp,
  FileText,
  FlaskConical,
  Loader2,
  Maximize2,
  Minimize2,
  Search,
  Settings2,
  Sparkles,
  UserRound,
  Users as UsersIcon,
  X,
} from "lucide-react";
import type { Article, Page } from "./types";
import { Modal, timeLabel } from "./components";
import { useWorkspace } from "./app/useWorkspace";
import Home from "./pages/Home";
import BrandMark from "./BrandMark";
import Articles from "./pages/Articles";
import type { ArticleListState } from "./pages/Articles";
import ArticleDetail from "./pages/ArticleDetail";
import CreateArticlePage from "./features/articles/CreateArticlePage";
import Knowledge from "./pages/Knowledge";
import Brand from "./pages/Brand";
import Visibility from "./pages/Visibility";
import PromptDedup from "./pages/PromptDedup";
import Activity from "./pages/Activity";
import Users from "./pages/Users";
import Profile from "./pages/Profile";
import { roleLabels } from "./auth";
import Login, { type User } from "./Login";
import { api, post } from "./api";
import NotchedBottomBar from "./NotchedBottomBar";

const PreviewPage = import.meta.env.DEV
  ? lazy(() => import("./features/preview/PreviewPage"))
  : null;

const pages: {
  id: Page;
  name: string;
  icon: typeof FileText;
  group: string;
  description?: string;
}[] = [
  { id: "articles", name: "Bài viết", icon: FileText, group: "Công việc" },
  { id: "prompt-dedup", name: "Lọc trùng prompt", icon: FlaskConical, group: "Công cụ" },
  {
    id: "knowledge",
    name: "Nguồn tài liệu",
    icon: BookOpen,
    group: "Công việc",
  },
  { id: "brand", name: "Thương hiệu", icon: Settings2, group: "Công việc" },
  {
    id: "visibility",
    name: "Thử nghiệm từ khóa",
    icon: FlaskConical,
    group: "Công cụ",
    description: "So khớp từ khóa · Không đo AI visibility",
  },
  {
    id: "activity",
    name: "Nhật ký hoạt động",
    icon: ActivityIcon,
    group: "Công cụ",
    description: "Sự kiện và quyết định",
  },
  {
    id: "users",
    name: "Người dùng",
    icon: UsersIcon,
    group: "Quản trị",
  },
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
function routeFromHash() {
  const [requested, id] = window.location.hash
    .slice(1)
    .replace(/^\/+/, "")
    .split("/");
  const page = requested === "desk" ? "articles" : requested;
  if (page === "home" || page === "sample")
    return { page: page === "sample" ? "sample" : "home", id: undefined };
  return {
    page: (pages.some((item) => item.id === page) ? page : "articles") as Page,
    id: page === "articles" ? id : undefined,
  };
}
const initialList: ArticleListState = {
  query: "",
  filter: "all",
  sort: "newest",
  mode: "all",
};
function savedList(user?: User) {
  const defaults = { ...initialList, ...(user?.role === "reviewer" ? { filter: "review", sort: "oldest" } : {}) };
  try {
    return {
      ...defaults,
      ...JSON.parse(user ? sessionStorage.getItem(`folio.article-list.${user.username}`) || "{}" : "{}"),
    } as ArticleListState;
  } catch {
    return defaults;
  }
}

export default function App() {
  const [route, setRoute] = useState(routeFromHash);
  const publicPage = route.page === "home" || route.page === "sample";
  const [user, setUser] = useState<User | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const { data, error, connected, updatedAt, refresh } =
    useWorkspace(!publicPage && !!user, user?.username);
  useEffect(() => {
    let active = true;
    api<User>("/auth/me")
      .then((value) => { if (active) { setList(savedList(value)); setUser(value); } })
      .catch(() => { if (active) setUser(null); })
      .finally(() => { if (active) setCheckingAuth(false); });
    const expired = () => setUser(null);
    window.addEventListener("folio:session-expired", expired);
    return () => { active = false; window.removeEventListener("folio:session-expired", expired); };
  }, []);
  const logout = async () => {
    if (dirtyRef.current && !window.confirm("Bạn có thay đổi chưa lưu. Bỏ thay đổi và đăng xuất?")) return;
    try {
      await post("/auth/logout");
      dirtyRef.current = false;
      setUser(null);
    } catch (cause) {
      setToast(cause instanceof Error ? cause.message : "Chưa đăng xuất được. Hãy thử lại.");
    }
  };
  const [helpOpen, setHelpOpen] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(() => !!document.fullscreenElement);
  const [list, setList] = useState<ArticleListState>(() => savedList());
  const [toast, setToast] = useState("");
  const dirtyRef = useRef(false);
  const currentHash = useRef(window.location.hash);
  const currentRoute = useRef(route);
  const listScroll = useRef(0);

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
    if (window.location.hash === `#${hash}`) return true;
    if (
      dirtyRef.current &&
      !window.confirm("Bạn có thay đổi chưa lưu. Bỏ thay đổi và rời trang?")
    )
      return false;
    dirtyRef.current = false;
    window.location.hash = hash;
    return true;
  }, []);
  useEffect(() => {
    try {
      if (user) sessionStorage.setItem(`folio.article-list.${user.username}`, JSON.stringify(list));
    } catch {
      /* Storage may be unavailable. */
    }
  }, [list, user]);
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
        listScroll.current = window.scrollY;
      const next = routeFromHash();
      currentRoute.current = next;
      currentHash.current = window.location.hash;
      setRoute(next);
      requestAnimationFrame(() =>
        window.scrollTo({
          top: next.page === "articles" && !next.id ? listScroll.current : 0,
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
      if ((event.metaKey || event.ctrlKey) && event.key === "k") {
        event.preventDefault();
        if (route.page !== "articles" || route.id) navigate("articles");
        setTimeout(
          () =>
            document
              .querySelector<HTMLInputElement>('[aria-label="Tìm bài viết"]')
              ?.focus(),
          80,
        );
      }
      if (
        !publicPage &&
        user?.role === "writer" &&
        !editing &&
        !event.ctrlKey &&
        !event.metaKey &&
        event.key === "n" &&
        !helpOpen &&
        !document.querySelector('[role="dialog"]')
      ) {
        event.preventDefault();
        navigate("articles/new");
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [route, publicPage, helpOpen, navigate, user]);
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(""), 5000);
      return () => clearTimeout(timer);
    }
  }, [toast]);
  const onCreated = (article: Article) => {
    dirtyRef.current = false;
    navigate(`articles/${article.id}`);
    void refresh().catch((err: Error) =>
      setToast(`Bài đã lưu nhưng chưa tải lại được: ${err.message}`),
    );
  };
  if (publicPage)
    return <Home sample={route.page === "sample"} navigate={navigate} />;
  if (checkingAuth)
    return <main className="login-page"><div className="login-panel" role="status">Đang kiểm tra phiên đăng nhập…</div></main>;
  if (!user) return <Login onLogin={(value) => {
    setList(savedList(value));
    setUser(value);
    navigate("articles");
  }} />;
  const article = data?.articles.find((item) => item.id === route.id);
  const availablePages = pages.filter((page) =>
    (page.id !== "users" || user.role === "admin") &&
    (page.id !== "visibility" || user.role !== "admin") &&
    (page.id !== "preview" || import.meta.env.DEV));
  const current = availablePages.find((item) => item.id === route.page) || pages[0];
  const allowedPage = availablePages.some((page) => page.id === route.page) &&
    !(route.page === "articles" && route.id === "new" && user.role !== "writer");
  const articlePageName = user.role === "reviewer" ? "Hàng chờ duyệt" : "Bài viết";

  const navTabs = availablePages.map((p) => {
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
        : p.id === "knowledge"
          ? "Tài liệu"
          : p.id === "brand"
            ? "Thương hiệu"
            : p.id === "visibility"
              ? "Thử nghiệm"
              : p.id === "prompt-dedup"
                ? "Lọc trùng"
                : p.id === "activity"
                ? "Nhật ký"
                : p.id === "users"
                  ? "Người dùng"
                  : p.id === "profile"
                    ? "Hồ sơ"
                    : p.id === "preview"
                      ? "Xem trước"
                      : p.name;
    return {
      id: p.id,
      name: p.id === "articles" ? articlePageName : p.name,
      shortLabel,
      icon: p.icon,
      badge,
      badgeLabel,
    };
  });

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
              onClick={() => navigate("articles")}
              aria-label="Folio — về bài viết"
            >
              <BrandMark />
              <span className="brand-text">
                <strong>Folio</strong>
                <small>Bàn biên tập</small>
              </span>
            </button>

            <span className="topbar-divider" aria-hidden="true" />

            <nav className="topbar-breadcrumb" aria-label="Đường dẫn điều hướng">
              <button
                className="breadcrumb-item breadcrumb-workspace"
                onClick={() => navigate("articles")}
                title={`Không gian làm việc: ${data?.brand.name || "Hiên Trà"}`}
              >
                <span className="workspace-dot" aria-hidden="true" />
                <span>{data?.brand.name || "Hiên Trà"}</span>
              </button>

              <span className="breadcrumb-separator" aria-hidden="true">/</span>

              {route.id ? (
                <button
                  className="breadcrumb-item breadcrumb-ancestor"
                  onClick={() => navigate("articles")}
                  title="Quay lại danh sách bài viết"
                >
                  {route.page === "articles" ? articlePageName : current.name}
                </button>
              ) : (
                <span className="breadcrumb-item breadcrumb-current">
                  {route.page === "articles" ? articlePageName : current.name}
                </span>
              )}

              {route.id && (
                <>
                  <span className="breadcrumb-separator" aria-hidden="true">/</span>
                  <span
                    className="breadcrumb-item breadcrumb-article"
                    title={
                      route.id === "new"
                        ? "Tạo bài viết mới"
                        : article?.title || "Bản thảo"
                    }
                  >
                    {route.id === "new"
                      ? "Tạo bài viết mới"
                      : article?.title || "Bản thảo"}
                  </span>
                </>
              )}
            </nav>
          </div>

          <div className="topbar-right">
            <button
              className="topbar-search-trigger"
              onClick={() => {
                if (route.page !== "articles" || route.id) navigate("articles");
                setTimeout(() => {
                  document
                    .querySelector<HTMLInputElement>('[aria-label="Tìm bài viết"]')
                    ?.focus();
                }, 80);
              }}
              title="Tìm kiếm bài viết (Ctrl K)"
            >
              <Search size={14} />
              <span>Tìm bài viết...</span>
              <kbd>Ctrl K</kbd>
            </button>

            <button
              className="demo-mode"
              onClick={() => setHelpOpen(true)}
              title="Xem chế độ chạy và trạng thái AI"
            >
              <span />
              {route.page === "preview"
                ? "Xem trước giao diện"
                : data?.ai?.configured
                  ? "AI đã cấu hình"
                  : "Dữ liệu mẫu"}
            </button>

            <button
              className="topbar-user-pill"
              onClick={() => navigate("profile")}
              title={`Hồ sơ: ${user.username} (${roleLabels[user.role]})`}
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
        <main
          id="main-content"
          tabIndex={-1}
          className={`main-content page-${route.page} ${route.id && route.id !== "new" ? "page-detail" : ""}`}
        >
          {!data ? (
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
                    Về trang giới thiệu <ArrowRight size={14} />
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
                <button className="button button-secondary" onClick={() => navigate("articles")}>Về bài viết</button>
              </div> : <>
              {route.page === "articles" &&
                (route.id === "new" ? (
                  <CreateArticlePage
                    data={data}
                    connected={connected}
                    onCreated={onCreated}
                    navigate={navigate}
                    onDirtyChange={onDirtyChange}
                  />
                ) : route.id ? (
                  article ? (
                    <ArticleDetail
                      role={user.role}
                      key={`${user.username}:${article.id}`}
                      article={article}
                      sources={article.evidenceSources || data.sources}
                      back={() => navigate("articles")}
                      refresh={refresh}
                      notify={setToast}
                      connected={connected}
                      aiConfigured={!!data.ai?.configured}
                      onDirtyChange={onDirtyChange}
                    />
                  ) : (
                    <div className="empty">
                      <h2>Không tìm thấy bài viết</h2>
                      <p>
                        Bài có thể chưa tải về hoặc không còn trong workspace.
                      </p>
                      <button
                        className="button button-secondary"
                        onClick={() => navigate("articles")}
                      >
                        Về bài viết
                      </button>
                    </div>
                  )
                ) : (
                  <Articles
                    role={user.role}
                    articles={data.articles}
                    onCreate={() => navigate("articles/new")}
                    openArticle={(id) => navigate(`articles/${id}`)}
                    state={list}
                    onStateChange={(value) =>
                      setList((current) => ({ ...current, ...value }))
                    }
                    onSample={() => navigate("sample")}
                    sourcesCount={data.sources.length}
                  />
                ))}
              {route.page === "knowledge" && (
                <Knowledge sources={data.sources} research={data.research} refresh={refresh} readOnly={user.role === "reviewer"} />
              )}
              {route.page === "prompt-dedup" && <PromptDedup readOnly={user.role === 'reviewer'} />}
              {route.page === "brand" && (
                <Brand
                  key={user.username}
                  readOnly={user.role !== "admin"}
                  brand={data.brand}
                  refresh={refresh}
                  notify={setToast}
                  onDirtyChange={onDirtyChange}
                />
              )}
              {route.page === "visibility" && (
                <Visibility
                  measurements={data.measurements}
                  refresh={refresh}
                  notify={setToast}
                  openArticle={(id) => navigate(`articles/${id}`)}
                />
              )}
              {route.page === "activity" && (
                <Activity
                  articles={data.articles}
                  openArticle={(id) => navigate(`articles/${id}`)}
                />
              )}
              {route.page === "users" && <Users username={user.username} />}
              {route.page === "profile" && data && (
                <Profile
                  user={user}
                  brand={data.brand}
                  onLogout={() => void logout()}
                  onOpenHelp={() => setHelpOpen(true)}
                  onNavigate={navigate}
                />
              )}
              {route.page === "preview" && PreviewPage && (
                <Suspense fallback={<p role="status">Đang tải giao diện xem trước…</p>}>
                  <PreviewPage key={user.role} initialRole={user.role} navigate={navigate} />
                </Suspense>
              )}
              </>}
            </>
          )}
        </main>
      </div>

      <NotchedBottomBar
        tabs={navTabs}
        activeId={route.page as Page}
        onSelect={(pageId) => {
          navigate(pageId);
        }}
      />
      <Modal
        open={helpOpen}
        onOpenChange={setHelpOpen}
        title="Sử dụng Folio"
        description="Demo local · Thương hiệu Hiên Trà hư cấu."
      >
        <div className="help-content">
          <ol>
            <li>
              <strong>Tạo bài viết.</strong> Chủ động chọn dữ liệu mẫu hoặc AI
              đã cấu hình. Mẫu không gọi API.
            </li>
            <li>
              <strong>Đọc và đối chiếu.</strong> Mở câu cần xử lý để xem bằng
              chứng. Nguồn hiện là tài liệu mẫu.
            </li>
            <li>
              <strong>Sửa và kiểm lại.</strong> Chức năng này dành cho bài AI
              khi provider sẵn sàng; báo cáo/duyệt cũ mất hiệu lực sau sửa.
            </li>
            <li>
              <strong>Duyệt bản đủ điều kiện.</strong> Bài lên trang thử nghiệm
              local, không phải WordPress. Mọi điều kiện được kiểm ở server.
            </li>
          </ol>
          <div className="help-limit">
            <FlaskConical size={18} />
            <p>
              Thử nghiệm từ khóa là so khớp tất định. Báo cáo mẫu và điểm minh
              họa không phải chất lượng model hoặc phép đo AI visibility.
            </p>
          </div>
          <div className="help-shortcuts">
            {user.role === "writer" && <span>
              <kbd>N</kbd>Tạo bài
            </span>}
            <span>
              <kbd>Ctrl K</kbd>Tìm bài
            </span>
            <span>
              <kbd>Esc</kbd>Đóng hộp thoại
            </span>
          </div>
          {user.role === "writer" && <button
            className="button button-primary full-width"
            onClick={() => {
              setHelpOpen(false);
              navigate("articles/new");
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
