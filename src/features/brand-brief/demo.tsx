import React from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "../../styles.css";
import BriefAnalysisPanel from "./BriefAnalysisPanel";
import type { BriefAnalyzer } from "./types";
import fixture from "../../../data/runtime/brief-analysis-demo.json";

const sampleBrief = fixture.profile.sources[0].text;
const analyzeFixture: BriefAnalyzer = async (brief) => {
  // This pause exposes the component's pending state; it is not model latency.
  await new Promise((resolve) => window.setTimeout(resolve, 250));
  if (brief !== sampleBrief) throw new Error("Fixture chỉ hỗ trợ brief mẫu có sẵn. Chọn ‘Điền brief mẫu’ để xem kết quả; chưa nối API phân tích.");
  return { ...fixture, origin: "fixture" };
};

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <main style={{ maxWidth: 1080, margin: "32px auto", padding: "0 24px" }}>
      <nav aria-label="Breadcrumb">Folia / Mẫu B02</nav>
      <h1 className="sr-only">Phân tích brief thương hiệu</h1>
      <BriefAnalysisPanel analyze={analyzeFixture} mode="fixture" sampleBrief={sampleBrief} />
    </main>
  </React.StrictMode>,
);
