import { StrictMode, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import ArticleWorkflow from "../../../src/features/articles/ArticleWorkflow";
import ArticleToc from "../../../src/features/articles/ArticleToc";
import WorkspaceSidebar from "../../../src/features/dashboard/WorkspaceSidebar";
import type { ArticleSidebarState } from "../../../src/features/articles/ArticleDetail";
import type { Newsroom } from "../../../src/features/newsrooms/types";
import type { Article, Trace } from "../../../src/types";
import "../../../src/tokens.css";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/600.css";
import "../../../src/styles.css";
import "../../../src/styles-editorial.css";
import "../../../src/styles-controls.css";
import "../../../src/features/articles/editorial-desk.css";

const noop = () => {};
function Cast() {
  const [completed, setCompleted] = useState(location.hash === "#completed");
  const [parallel, setParallel] = useState(false);
  const [round, setRound] = useState(0);
  const doc = useRef<HTMLDivElement>(null);
  const sidebar = location.search.includes("sidebar");
  const [home, setHome] = useState(() => new URLSearchParams(location.search).has("home"));
  const rooms = [{ id: "fixture", name: "Tòa soạn Sony Việt Nam với tên rất dài để kiểm tra", role: "owner" }] as Newsroom[];
  const trace: Trace[] = [];
  for (let index = 1; index <= round; index++) {
    trace.push({ id: `turn-${index}`, node: "writer-revision", kind: "info", at: "2026-12-09T12:00:00Z" });
    trace.push({ id: `write-${index}`, node: "writer", kind: "completed", at: "2026-12-09T12:00:01Z" });
    trace.push({ id: `check-${index}`, node: "fact-check", kind: "completed", at: "2026-12-09T12:00:02Z" });
  }
  if (parallel) trace.push({ id: "writing", node: "writer", kind: "started", at: "2026-12-09T12:00:03Z" });
  const article = {
    id: "mascot-fixture", engine: "ai", status: completed ? "review" : "checking", stageIndex: 1,
    progress: completed ? 100 : 65, trace,
    content: Array.from({ length: 35 }, (_, index) => ({ id: `section-${index}`, heading: `Mục ${index + 1}: Nội dung bản thảo kiểm thử ngoại tuyến`, level: 2, body: "Nội dung kiểm thử." })),
    createdAt: "2026-12-09T12:00:00Z", updatedAt: "2026-12-09T12:00:02Z",
    activeActivity: { node: "claim-extraction", message: "Đang kiểm chứng bản thảo.", at: "2026-12-09T12:00:00Z" },
  } as Article;
  const sidebarState = { articleId: article.id, revisionKey: "fixture", canRestore: completed, running: !completed, editing: false,
    tab: "document", canPublishTab: false } as ArticleSidebarState;
  const content = <main className="main-content" style={{ padding: 24 }}>
    <p>Kiểm thử giao diện ngoại tuyến</p>
    <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
      <button type="button" onClick={() => setCompleted(true)}>Hoàn tất lượt kiểm thử</button>
      <button type="button" onClick={() => setParallel(true)}>Làm song song</button>
      <button type="button" onClick={() => setRound((value) => value + 1)}>Thêm lượt sửa</button>
    </div>
    <div className="article-desk-grid">
      <div className="article-desk-rail"><aside className="article-workbench-rail">
        <ArticleWorkflow article={article} />
        <ArticleToc sections={article.content} documentRef={doc} />
      </aside></div>
      <div className="article-desk-main prose" ref={doc}>
        {article.content.map((section, index) => <section key={section.id} style={{ marginBottom: 48 }}>
          <h2 data-location={`content.${index}.heading`}>{section.heading}</h2><p>{section.body}</p>
        </section>)}
      </div>
    </div>
  </main>;
  if (!sidebar) return content;
  return <div className="app-shell has-sidebar">
    <WorkspaceSidebar username="fixture" userRole="writer" rooms={rooms} activePage={home ? "home" : "articles"} hasWorkspace
      canCreateArticle articleControls={home ? null : sidebarState} onSelectHome={() => setHome(true)} onSelectRoom={noop}
      onCreateNewsroom={noop} onSelectArticles={() => setHome(false)} onArticleDocument={noop} onArticlePublish={noop}
      onSelectQuestions={noop} onOpenSources={noop} onOpenCalendar={noop} onOpenBrand={noop}
      onOpenProfile={noop} onOpenHelp={noop} onLogout={noop} onAcceptInvitation={noop} />
    <div className="main-shell">{content}</div>
  </div>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><Cast /></StrictMode>);
