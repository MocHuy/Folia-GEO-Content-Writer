import React, { useCallback, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "../../styles.css";
import PromptGenerationPanel from "./PromptGenerationPanel";
import type { PromptGenerator, PromptResult, SemanticDeduplicator, SemanticDedupResult } from "./types";
import fixture from "../../../data/runtime/prompt-generation-demo.json";
import dedupFixture from "../../../data/runtime/semantic-dedup-demo.json";

const generate: PromptGenerator = async (brand, topics) => {
  await new Promise(resolve => window.setTimeout(resolve, 250)); // Demo pending state, not LLM latency.
  if (JSON.stringify(brand) !== JSON.stringify(fixture.brand_profile) || JSON.stringify(topics) !== JSON.stringify(fixture.topics))
    throw new Error("Demo fixture chỉ hỗ trợ hồ sơ và chủ đề mẫu có sẵn; chưa nối API sinh prompt.");
  return structuredClone(fixture.result) as PromptResult;
};

function Demo() {
  const [scenario, setScenario] = useState<"orthogonal" | "forced_pair" | "refill_success">("refill_success");
  const deduplicate = useCallback<SemanticDeduplicator>(async (brand, value) => {
    if (JSON.stringify(brand) !== JSON.stringify(fixture.brand_profile) || JSON.stringify(value) !== JSON.stringify(fixture.result.prompt_set))
      throw new Error("Vector fixture chỉ hỗ trợ đúng tập B03 mẫu; chưa nối embedding thật.");
    return structuredClone(dedupFixture.cases[scenario]) as SemanticDedupResult;
  }, [scenario]);
  return <main style={{ maxWidth: 1280, margin: "32px auto", padding: "0 24px" }}>
    <nav aria-label="Breadcrumb">Folia / Mẫu B03–B04</nav>
    <h1 className="sr-only">Sinh và kiểm tra tập prompt</h1>
    <p>{dedupFixture.label}</p>
    <label>Ca cơ chế B04 <select value={scenario} onChange={e => setScenario(e.target.value as typeof scenario)}>
      <option value="forced_pair">Ép hai vector trùng · còn 29, chưa đạt</option>
      <option value="orthogonal">Vector trực giao · kiểm luồng tạo phiên bản mới</option>
      <option value="refill_success">Loại trùng → bổ sung → đạt · client và vector giả</option>
    </select></label>
    <PromptGenerationPanel brand={fixture.brand_profile} generate={generate} mode="fixture" sampleTopics={fixture.topics} deduplicate={deduplicate} />
  </main>;
}

createRoot(document.getElementById("root")!).render(<React.StrictMode><Demo /></React.StrictMode>);
