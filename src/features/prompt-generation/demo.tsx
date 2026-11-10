import React from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "../../styles.css";
import PromptGenerationPanel from "./PromptGenerationPanel";
import type { PromptGenerator, PromptResult } from "./types";
import fixture from "../../../data/runtime/prompt-generation-demo.json";

const generate: PromptGenerator = async (brand, topics) => {
  await new Promise(resolve => window.setTimeout(resolve, 250)); // Demo pending state, not LLM latency.
  if (JSON.stringify(brand) !== JSON.stringify(fixture.brand_profile) || JSON.stringify(topics) !== JSON.stringify(fixture.topics))
    throw new Error("Demo fixture chỉ hỗ trợ hồ sơ và chủ đề mẫu có sẵn; chưa nối API sinh prompt.");
  return structuredClone(fixture.result) as PromptResult;
};

createRoot(document.getElementById("root")!).render(<React.StrictMode>
  <main style={{ maxWidth: 1280, margin: "32px auto", padding: "0 24px" }}>
    <nav aria-label="Breadcrumb">Folio / Mẫu B03</nav>
    <h1 className="sr-only">Sinh và kiểm tra tập prompt</h1>
    <PromptGenerationPanel brand={fixture.brand_profile} generate={generate} mode="fixture" sampleTopics={fixture.topics} />
  </main>
</React.StrictMode>);
