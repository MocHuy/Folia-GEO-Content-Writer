import { createRoot } from "react-dom/client";
import { useState } from "react";
import ArticleActivity from "../../../src/features/articles/ArticleActivity";
import type { Article, ResearchEvent, Trace } from "../../../src/types";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/600.css";
import "../../../src/tokens.css";
import "../../../src/styles.css";
import "../../../src/styles-controls.css";
import "../../../src/features/articles/editorial-desk.css";

const events: ResearchEvent[] = [
  { phase: "plan", status: "complete", message: "Bắt đầu nghiên cứu.", maxSearches: 8, timeBudgetSeconds: 300 },
  { phase: "query", status: "complete", message: "Tìm được 3 URL.", query: "Sống xanh và giảm rác thải nhựa", scope: "free", candidates: [
    { url: "https://new.example/page", title: "Hành động xanh từ mỗi gia đình", domain: "new.example" },
    { url: "https://pending.example/page", title: "Lựa chọn sản phẩm thay thế nhựa", domain: "pending.example" },
    { url: "https://blocked.example/page", title: "Một trang chưa được phép", domain: "blocked.example" }] },
  { phase: "domain", status: "running", message: "Đang đánh giá domain mới.", domain: "new.example", url: "https://new.example/page" },
  { phase: "check", status: "passed", check: "safety", message: "Google không ghi nhận URL nguy hiểm.", domain: "new.example", url: "https://new.example/page" },
  { phase: "check", status: "passed", check: "robots", message: "Đã qua robots.txt và đọc được nội dung.", domain: "new.example", url: "https://new.example/page" },
  { phase: "policy", status: "allowed", message: "Đã thêm domain vào allowlist.", domain: "new.example", url: "https://new.example/page", trustTier: "B", organization: "Đơn vị xuất bản thử nghiệm" },
  { phase: "policy", status: "unavailable", message: "Trang phản hồi quá thời gian cho phép.", domain: "pending.example", url: "https://pending.example/page", code: "fetch_timeout" },
  { phase: "policy", status: "blocked", message: "Giữ nguyên quyết định chặn domain.", domain: "blocked.example", url: "https://blocked.example/page" },
  { phase: "fetch", status: "read", message: "Đã đọc bài từ domain được phép.", url: "https://new.example/page" },
];
events.forEach(event => { event.researchStage = event.phase === 'fetch' ? 'allowlist' : 'discovery'; });
events.splice(events.length - 1, 0, {
  researchStage: 'allowlist', phase: 'plan', status: 'complete', message: 'Nghiên cứu trong Nguồn tin cậy đã cập nhật.',
  queries: ['Sống xanh và giảm rác thải nhựa', 'Các cách giảm rác thải nhựa trong gia đình'],
});
const traces: Trace[] = events.map((researchEvent, i) => ({ id: `research-${i}`, at: "2026-12-05T01:20:00Z", activityId: "run", node: researchEvent.researchStage === "allowlist" ? "source-curation" : "web-search", kind: "research-step", message: researchEvent.message, researchEvent }));

const checkingDomain = 'www.long-coffee-research-and-brewing-workshop.example';
const discoveryEvents: ResearchEvent[] = [
  { phase: 'plan', status: 'complete', message: 'Chuẩn bị tìm nguồn.', domains: [], maxAssessments: 3 },
  { phase: 'query', status: 'complete', message: 'Tìm được 4 URL.', candidates: [
    { url: 'https://ready.example/coffee' }, { url: `https://${checkingDomain}/coffee` },
    { url: 'https://waiting.example/coffee' }, { url: 'https://limited.example/coffee' },
  ] },
  { phase: 'policy', status: 'allowed', message: 'Đã thêm vào Nguồn tin cậy.', domain: 'ready.example' },
  { phase: 'policy', status: 'excluded', code: 'domain_limit', message: 'Bỏ qua do đã đạt giới hạn số tên miền được xét.', domain: 'limited.example' },
  { phase: 'check', status: 'running', message: 'Đọc trang giới thiệu hoặc điều khoản sử dụng.', domain: checkingDomain },
];
const discoveryTraces: Trace[] = discoveryEvents.map((event, i) => ({
  id: `discovery-${i}`, at: '2026-12-05T01:20:00Z', activityId: 'run', node: 'web-search', kind: 'research-step',
  message: event.message, researchEvent: { ...event, researchStage: 'discovery' },
}));

function Fixture() {
  const [finished, setFinished] = useState(false);
  const [resultReady, setResultReady] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [supplement, setSupplement] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [chatEntries, setChatEntries] = useState(0);
  const chat: Trace[] = Array.from({ length: chatEntries }, (_, index) => ({
    id: `chat-${index}`, at: "2026-12-05T01:23:00Z", activityId: "run", node: "writer",
    kind: "chat-reply", message: `Tin trao đổi ${index + 1} từ Bé Gạo.`,
  }));
  const extra: ResearchEvent[] = expanded ? [
    { phase: "expansion", status: "complete", message: "Đã tạo truy vấn bổ sung.", queries: ["Các cách giảm rác thải nhựa trong gia đình", "Giảm nhựa dùng một lần trong gia đình"] },
    { phase: "query", status: "complete", message: "Tìm trong Nguồn tin cậy được 1 URL.", query: "Giảm nhựa dùng một lần trong gia đình", scope: "allowlist", domains: ["new.example", "existing.example"], candidates: [{ url: "https://existing.example/page", domain: "existing.example", title: "Tái sử dụng và giảm đồ nhựa" }] },
    { phase: "fetch", status: "read", message: "Đã đọc nguồn đối chiếu.", url: "https://existing.example/page" },
  ] : [];
  const completed: ResearchEvent[] = finished || resultReady ? [{ phase: "complete", status: "complete", message: "Đã chọn 2 nguồn; đã có nguồn từ nhiều tên miền.", selectedSources: 2, selectedDomains: 2, pendingUrls: 0 }] : [];
  [...extra, ...completed].forEach(event => { event.researchStage = 'allowlist'; });
  const supplemental: Trace[] = supplement ? [
    { id: 'writer-gap', at: '2026-12-05T01:22:00Z', activityId: 'run', node: 'writer', kind: 'handoff', recipient: 'research', message: 'Nhờ Bé Tiêu tìm nguồn về vệ sinh loa.', points: ['Tần suất vệ sinh loa dựa vào đâu?'] },
    { id: 'tieu-gap', at: '2026-12-05T01:22:01Z', activityId: 'run', node: 'web-search', kind: 'info', message: 'Bé Tiêu đang tìm bổ sung.' },
    { id: 'gap-plan', at: '2026-12-05T01:22:02Z', activityId: 'run', node: 'source-curation', kind: 'research-step', researchEvent: { researchStage: 'allowlist', phase: 'plan', status: 'complete', message: 'Tìm nguồn bổ sung về vệ sinh loa.', queries: ['Tần suất vệ sinh loa'] } },
    { id: 'gap-error', at: '2026-12-05T01:22:03Z', activityId: 'run', node: 'source-curation', kind: 'handoff', recipient: 'writer', message: 'Chưa hoàn tất tìm bổ sung: AI đã hết giới hạn token trước khi viết xong kết quả.' },
  ] : [];
  const live = discovering ? discoveryTraces : [...traces, ...extra.concat(completed).map((researchEvent, i) => ({ id: `later-${i}`, at: "2026-12-05T01:21:00Z", activityId: "run", node: "web-search", kind: "research-step", message: researchEvent.message, researchEvent })), ...supplemental, ...chat];
  const article = { id: "fixture", title: "Bài thử nghiệm log nghiên cứu", engine: "ai", activityId: "run", status: finished ? "review" : "researching",
    stageIndex: -1, claims: [], content: [], trace: finished ? live : [], updatedAt: "2026-12-05T01:20:00Z",
    activeActivity: finished ? undefined : { node: "web-search", at: "2026-12-05T01:20:00Z", message: "Đang tìm thêm nguồn đối chiếu.", researchEvents: live } } as Article;
  return <main style={{ maxWidth: 440, margin: "24px auto", padding: 16, fontFamily: "Be Vietnam Pro, sans-serif" }}>
    <button onClick={() => setExpanded(true)}>Thêm lượt tìm đối chiếu</button>
    <button onClick={() => setResultReady(true)}>Nhận kết quả lọc nguồn</button>
    <button onClick={() => setFinished(true)}>Hoàn tất lượt chạy</button>
    <button onClick={() => setSupplement(true)}>Mô phỏng Gạo nhờ tìm nguồn</button>
    <button onClick={() => setDiscovering(true)}>Mô phỏng Bé Tiêu đang kiểm tra</button>
    <button onClick={() => setChatEntries(24)}>Nạp tin trao đổi</button>
    <button onClick={() => setChatEntries(count => count + 1)}>Nhận tin mới</button>
    <ArticleActivity article={article} onLocate={() => undefined} />
  </main>;
}
createRoot(document.getElementById("root")!).render(<Fixture />);
