import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import ArticleWorkflow from "../../../src/features/articles/ArticleWorkflow";
import { AgentMascot } from "../../../src/features/articles/AgentMascot";
import { articleAgents, type ArticleAgent } from "../../../src/features/articles/articleAgents";
import type { Article } from "../../../src/types";
import "../../../src/tokens.css";
import "../../../src/styles.css";
import "../../../src/styles-editorial.css";
import "../../../src/styles-controls.css";
import "../../../src/features/articles/editorial-desk.css";

function Cast() {
  const [completed, setCompleted] = useState(location.hash === "#completed");
  const article = {
    id: "mascot-fixture", engine: "ai", status: completed ? "review" : "checking",
    progress: completed ? 100 : 65, trace: [], content: [{ text: "Bản thảo kiểm thử ngoại tuyến." }],
    createdAt: "2026-12-09T12:00:00Z", updatedAt: "2026-12-09T12:00:00Z",
    activeActivity: { node: "claim-extraction", message: "Đang kiểm chứng bản thảo.", at: "2026-12-09T12:00:00Z" },
  } as Article;
  return <main style={{ padding: 32 }}>
    <p>Kiểm thử giao diện ngoại tuyến</p>
    <div style={{ width: 280 }}><ArticleWorkflow article={article} /></div>
    <button type="button" onClick={() => setCompleted(true)}>Hoàn tất lượt kiểm thử</button>
    <div style={{ display: "flex", gap: 24, marginTop: 32 }}>
      {(Object.keys(articleAgents) as ArticleAgent[]).map((agent) =>
        <div key={agent} style={{ textAlign: "center" }}>
          <AgentMascot agent={agent} size={96} /><p>{articleAgents[agent].name}</p>
        </div>)}
    </div>
  </main>;
}
createRoot(document.getElementById("root")!).render(<StrictMode><Cast /></StrictMode>);
