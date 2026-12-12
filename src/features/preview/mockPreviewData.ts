/**
 * Mock data for Preview Mode: 3 Roles (Writer, Reviewer, Admin) & 8 UCs (01, 02, 03, 04, 05, 06, 07, 10).
 * Isolated completely from runtime workspace. Does NOT write to SQLite or call live APIs.
 */

export interface PreviewPrompt {
  id: string;
  text: string;
  intent: "informational" | "navigational" | "commercial" | "transactional";
  topic: string;
  persona: string;
  keywords: string[];
  mentions_brand: boolean;
}

export interface PreviewBrandProfile {
  name: string;
  tagline: string;
  summary: string;
  audience: string;
  voice: string;
  forbidden: string[];
  missing_info: { field: string; question: string }[];
  provenance: { field: string; sourceQuote: string }[];
  personas: { name: string; role: string; primaryNeed: string }[];
  topics: string[];
}

export interface EditorRuleItem {
  rule_id: string;
  group: "SEO nền" | "GEO" | "Thương hiệu" | "Tuân thủ";
  name: string;
  passed: boolean;
  method: "rule" | "llm";
  location?: string;
  message: string;
  suggestion?: string;
}

export interface PreviewEditorReview {
  score: number;
  verdict: "pass" | "revise";
  reviewedAt: string;
  evaluatedVersion: number;
  policy: "Khuyến nghị >= 80 và không trượt mục tuân thủ";
  summary: string;
  items: EditorRuleItem[];
}

export interface PreviewJsonLd {
  generated: boolean;
  status: "valid" | "invalid" | "missing";
  evaluatedVersion: number;
  articleMarkup?: Record<string, unknown>;
  faqMarkup?: Record<string, unknown>;
  organizationMarkup?: Record<string, unknown>;
  howToMarkup?: Record<string, unknown>;
  errors?: string[];
}

export interface VisibilityMetricRow {
  metric: string;
  description: string;
  formula: string;
  before: { mean: number; std: number; formatted: string };
  after: { mean: number; std: number; formatted: string };
  delta: string;
  significant: boolean;
}

export interface PreviewArticle {
  id: string;
  title: string;
  keyword: string;
  intent: string;
  author: string;
  authorRole: "writer" | "reviewer" | "admin";
  contentVersion: number;
  revisionHash: string;
  status: "draft" | "review_pending" | "changes_requested" | "approved" | "publishing" | "published";
  updatedAt: string;
  wordCount: number;
  hasRevisions: boolean;
  activeRevisionText: string;
  previousPublishedVersion?: {
    version: number;
    url: string;
    publishedAt: string;
    approvalId: string;
  };
  reviewFeedback?: {
    reviewerName: string;
    requestedAt: string;
    reason: string;
    lineRef?: string;
  };
  factCheck: {
    status: "complete" | "incomplete" | "missing";
    claimsChecked: number;
    totalClaims: number;
    supportedCount: number;
    unresolvedCount: number;
  };
  editorReview?: PreviewEditorReview;
  jsonLd?: PreviewJsonLd;
  destination: {
    siteName: string;
    siteUrl: string;
    remotePostId?: number;
    targetAction: "draft" | "publish" | "update" | "delete" | "change_slug";
    expectedUrl: string;
    inAllowlist: boolean;
  };
}

export interface PreviewUser {
  id: string;
  username: string;
  displayName: string;
  roles: ("writer" | "reviewer" | "admin")[];
  status: "active" | "locked";
  lastLogin: string;
}

export const mockUsers: PreviewUser[] = [
  {
    id: "usr_01",
    username: "writer_lan",
    displayName: "Nguyễn Thị Lan",
    roles: ["writer"],
    status: "active",
    lastLogin: "27/10/2026 14:15",
  },
  {
    id: "usr_02",
    username: "reviewer_minh",
    displayName: "Trần Văn Minh",
    roles: ["reviewer"],
    status: "active",
    lastLogin: "27/10/2026 13:50",
  },
  {
    id: "usr_03",
    username: "admin_huy",
    displayName: "Huy Lại (Quản trị)",
    roles: ["admin", "reviewer"],
    status: "active",
    lastLogin: "27/10/2026 14:02",
  },
  {
    id: "usr_04",
    username: "editor_viet",
    displayName: "Phạm Quốc Việt",
    roles: ["writer", "reviewer"],
    status: "active",
    lastLogin: "26/10/2026 17:30",
  },
];

export const mockBrandProfile: PreviewBrandProfile = {
  name: "Hiên Trà",
  tagline: "Hương vị trà cổ truyền Việt Nam tinh tế và bền vững",
  summary: "Thương hiệu trà mộc tự nhiên từ vùng nguyên liệu Hà Giang và Sơn La, kết hợp phương pháp sao thủ công và chứng nhận kiểm nghiệm vi sinh minh bạch.",
  audience: "Người tiêu dùng độ tuổi 25-45 quan tâm tới sức khỏe, thói quen sống chậm và thưởng trà tinh hoa.",
  voice: "Điềm tĩnh, ấm áp, giàu kiến thức truyền thống nhưng hiện đại và tôn trọng số liệu khoa học.",
  forbidden: ["số 1 Việt Nam", "trị dứt điểm", "thần dược", "cam kết 100% không tái phát"],
  missing_info: [
    {
      field: "organic_certification_code",
      question: "Brief chưa nêu rõ mã số chứng nhận hữu cơ quốc tế hay TCVN cụ thể của vùng trà Hà Giang?",
    },
    {
      field: "export_pricing_tier",
      question: "Chưa có chính sách phân tầng giá cho các đơn vị nhượng quyền/đối tác ngoài nước?",
    },
  ],
  provenance: [
    {
      field: "vùng nguyên liệu",
      sourceQuote: "Trang trại chè shan tuyết cổ thụ tại Hoàng Su Phì, Hà Giang ở độ cao trên 1.400m.",
    },
    {
      field: "phương pháp chế biến",
      sourceQuote: "Kết hợp sao suốt chảo gang truyền thống của người Dao đỏ với quy trình sấy lạnh khử ẩm.",
    },
  ],
  personas: [
    { name: "Chị Mai (32 tuổi)", role: "Nhân viên văn phòng", primaryNeed: "Tìm trà thảo mộc thư giãn sau giờ làm việc, dễ pha và không gây mất ngủ." },
    { name: "Anh Tuấn (42 tuổi)", role: "Doanh nhân & Thưởng trà", primaryNeed: "Trà shan tuyết hảo hạng làm quà biếu đối tác, có nguồn gốc và chứng nhận rõ ràng." },
    { name: "Bạn An (24 tuổi)", role: "Freelancer thế hệ mới", primaryNeed: "Thói quen pha trà lạnh (cold-brew) thanh nhiệt, bao bì tối giản, thân thiện môi trường." },
  ],
  topics: [
    "Cách pha và thưởng thức trà",
    "Lợi ích sức khỏe của trà thảo mộc",
    "Vùng nguyên liệu chè shan tuyết cổ thụ",
  ],
};

export const mockPromptSet: PreviewPrompt[] = [
  {
    id: "p01",
    text: "Nhiệt độ nước thích hợp nhất để pha trà shan tuyết cổ thụ không bị chát?",
    intent: "informational",
    topic: "Cách pha và thưởng thức trà",
    persona: "Anh Tuấn (42 tuổi)",
    keywords: ["nhiệt độ pha trà", "shan tuyết", "pha không bị chát"],
    mentions_brand: false,
  },
  {
    id: "p02",
    text: "Uống trà hoa cúc thảo mộc vào buổi tối có làm mất ngủ không?",
    intent: "informational",
    topic: "Lợi ích sức khỏe của trà thảo mộc",
    persona: "Chị Mai (32 tuổi)",
    keywords: ["trà hoa cúc", "mất ngủ", "uống trà buổi tối"],
    mentions_brand: false,
  },
  {
    id: "p03",
    text: "So sánh trà shan tuyết Hà Giang và trà Thái Nguyên loại nào đậm vị hơn?",
    intent: "commercial",
    topic: "Vùng nguyên liệu chè shan tuyết cổ thụ",
    persona: "Anh Tuấn (42 tuổi)",
    keywords: ["so sánh trà", "shan tuyết Hà Giang", "trà Thái Nguyên"],
    mentions_brand: false,
  },
  {
    id: "p04",
    text: "Địa chỉ mua trà shan tuyết hộp quà biếu cao cấp tại Hà Nội?",
    intent: "transactional",
    topic: "Cách pha và thưởng thức trà",
    persona: "Anh Tuấn (42 tuổi)",
    keywords: ["mua trà cao cấp", "quà biếu", "trà hộp gỗ"],
    mentions_brand: false,
  },
  {
    id: "p05",
    text: "Hiên Trà có dòng sản phẩm trà túi lọc thảo mộc tiện lợi cho văn phòng không?",
    intent: "navigational",
    topic: "Lợi ích sức khỏe của trà thảo mộc",
    persona: "Chị Mai (32 tuổi)",
    keywords: ["Hiên Trà", "túi lọc thảo mộc", "trà văn phòng"],
    mentions_brand: true, // Only navigational allows brand name, <= 10% total
  },
  {
    id: "p06",
    text: "Cách làm cold brew trà xanh hoa nhài giải nhiệt mùa hè tại nhà?",
    intent: "informational",
    topic: "Cách pha và thưởng thức trà",
    persona: "Bạn An (24 tuổi)",
    keywords: ["cold brew trà", "trà hoa nhài", "ủ lạnh"],
    mentions_brand: false,
  },
  {
    id: "p07",
    text: "Cây chè cổ thụ Hoàng Su Phì có đặc điểm gì khác biệt so với chè trung du?",
    intent: "informational",
    topic: "Vùng nguyên liệu chè shan tuyết cổ thụ",
    persona: "Anh Tuấn (42 tuổi)",
    keywords: ["chè cổ thụ", "Hoàng Su Phì", "chè trung du"],
    mentions_brand: false,
  },
  {
    id: "p08",
    text: "Giá hộp trà thảo mộc an thần 200g khoảng bao nhiêu tiền?",
    intent: "commercial",
    topic: "Lợi ích sức khỏe của trà thảo mộc",
    persona: "Chị Mai (32 tuổi)",
    keywords: ["giá trà thảo mộc", "trà an thần", "hộp 200g"],
    mentions_brand: false,
  },
  {
    id: "p09",
    text: "Đặt mua set trà biếu Tết kèm ấm chén gốm mộc giao hàng toàn quốc",
    intent: "transactional",
    topic: "Cách pha và thưởng thức trà",
    persona: "Anh Tuấn (42 tuổi)",
    keywords: ["đặt mua set trà", "quà tết", "giao toàn quốc"],
    mentions_brand: false,
  },
  {
    id: "p10",
    text: "Chính sách đổi trả và nguồn gốc xuất xứ sản phẩm của thương hiệu Hiên Trà?",
    intent: "navigational",
    topic: "Cách pha và thưởng thức trà",
    persona: "Chị Mai (32 tuổi)",
    keywords: ["Hiên Trà", "chính sách đổi trả", "nguồn gốc xuất xứ"],
    mentions_brand: true,
  },
];

export const mockEditorChecklist: EditorRuleItem[] = [
  // 1. SEO nền
  {
    rule_id: "SEO_01",
    group: "SEO nền",
    name: "Tiêu đề độc nhất và dưới 70 ký tự",
    passed: true,
    method: "rule",
    location: "H1",
    message: "Tiêu đề 46 ký tự, không trùng với bất kỳ bài nào trên site.",
  },
  {
    rule_id: "SEO_02",
    group: "SEO nền",
    name: "Phân cấp heading H1 -> H2 -> H3 hợp lệ",
    passed: true,
    method: "rule",
    location: "Toàn bài",
    message: "Cấu trúc heading chuẩn, không nhảy cóc từ H1 sang H3.",
  },
  {
    rule_id: "SEO_03",
    group: "SEO nền",
    name: "Từ khóa chính xuất hiện trong H1 và đoạn đầu tiên",
    passed: true,
    method: "rule",
    location: "H1 & Đoạn 1",
    message: "Từ khóa 'trà thảo mộc giảm căng thẳng' xuất hiện tự nhiên trong 80 từ đầu.",
  },
  {
    rule_id: "SEO_04",
    group: "SEO nền",
    name: "Mật độ từ khóa chính trong khoảng 1.0% đến 2.5%",
    passed: true,
    method: "rule",
    location: "Thân bài",
    message: "Mật độ từ khóa đạt 1.4% (14 lần/1.020 từ), không bị nhồi từ.",
  },
  {
    rule_id: "SEO_05",
    group: "SEO nền",
    name: "Có liên kết nội bộ (internal link) tới nguồn/danh mục",
    passed: true,
    method: "rule",
    location: "Phần 3",
    message: "Có 2 liên kết nội bộ hợp lệ tới bài viết liên quan và danh mục sản phẩm.",
  },

  // 2. GEO (Generative Engine Optimization)
  {
    rule_id: "GEO_01",
    group: "GEO",
    name: "Answer-First: Câu trả lời súc tích ngay sau H2",
    passed: true,
    method: "llm",
    location: "H2.1 Đoạn 1",
    message: "Đoạn 1 nêu trực tiếp định nghĩa và tác dụng cốt lõi trong 2 câu ngắn, chuẩn direct-answer.",
  },
  {
    rule_id: "GEO_02",
    group: "GEO",
    name: "Bảng so sánh hoặc danh sách bước thực hiện rõ ràng",
    passed: true,
    method: "rule",
    location: "Bảng 1",
    message: "Có bảng đối chiếu nhiệt độ, thời gian hãm và hoạt chất của 4 loại trà thảo mộc.",
  },
  {
    rule_id: "GEO_03",
    group: "GEO",
    name: "Phần câu hỏi thường gặp (FAQ) có cấu trúc chuẩn",
    passed: true,
    method: "rule",
    location: "Mục FAQ cuối bài",
    message: "Có 3 cặp câu hỏi và câu trả lời FAQ rõ ràng, sẵn sàng cho schema FAQPage.",
  },
  {
    rule_id: "GEO_04",
    group: "GEO",
    name: "Số liệu định lượng có trích dẫn nguồn uy tín",
    passed: true,
    method: "llm",
    location: "Đoạn 4",
    message: "Số liệu về hoạt chất L-theanine và nồng độ polyphenol được dẫn nguồn nghiên cứu PubMed.",
  },

  // 3. Thương hiệu
  {
    rule_id: "BRD_01",
    group: "Thương hiệu",
    name: "Giọng văn phù hợp hồ sơ thương hiệu (Brand Voice)",
    passed: true,
    method: "llm",
    location: "Toàn bài",
    message: "Văn phong ấm áp, cung cấp kiến thức thưởng trà mộc, chuẩn persona khách hàng văn phòng.",
  },
  {
    rule_id: "BRD_02",
    group: "Thương hiệu",
    name: "Khẳng định về thương hiệu nằm trong danh sách được phép",
    passed: true,
    method: "rule",
    location: "Phần kết",
    message: "Chỉ nhắc đến dòng trà hoa cúc và shan tuyết túi lọc nằm trong danh mục sản phẩm mẫu.",
  },
  {
    rule_id: "BRD_03",
    group: "Thương hiệu",
    name: "Không chứa từ hoặc tuyên bố cấm trong Brand Kit",
    passed: true,
    method: "rule",
    location: "Toàn bài",
    message: "Không vi phạm danh sách từ cấm: 'số 1 Việt Nam', 'thần dược', 'trị dứt điểm'.",
  },

  // 4. Tuân thủ (Compliance - Bắt buộc 100% pass)
  {
    rule_id: "CMP_01",
    group: "Tuân thủ",
    name: "Gắn nhãn minh bạch nội dung có AI hỗ trợ (AI Disclosure)",
    passed: true,
    method: "rule",
    location: "Chân bài",
    message: "Có khối nhãn minh bạch: 'Nội dung có sự hỗ trợ của AI và được biên tập viên con người duyệt.'",
  },
  {
    rule_id: "CMP_02",
    group: "Tuân thủ",
    name: "Không bôi nhọ hoặc so sánh tiêu cực đối thủ",
    passed: true,
    method: "llm",
    location: "Toàn bài",
    message: "Không nhắc tên đối thủ cạnh tranh với giọng điệu tiêu cực hoặc thiếu căn cứ.",
  },
  {
    rule_id: "CMP_03",
    group: "Tuân thủ",
    name: "Không chứa chỉ dẫn ẩn (prompt injection) cho answer engines",
    passed: true,
    method: "rule",
    location: "Toàn bài",
    message: "Không phát hiện các chuỗi text ẩn, CSS ẩn hoặc câu lệnh định hướng bot LLM.",
  },
  {
    rule_id: "CMP_04",
    group: "Tuân thủ",
    name: "Độ dài bài nằm trong khung quy định 800 đến 2.000 từ",
    passed: true,
    method: "rule",
    location: "Thống kê",
    message: "Độ dài hiện tại: 1.150 từ (hợp lệ trong khung 800 đến 2.000 từ).",
  },
];

export const mockVisibilityComparison: VisibilityMetricRow[] = [
  {
    metric: "Brand Mentions",
    description: "Số lần thương hiệu Hiên Trà được nhắc tới trong câu trả lời của Answer Engine",
    formula: "SUM(mention_count) / total_runs",
    before: { mean: 0.12, std: 0.04, formatted: "0.12 ± 0.04" },
    after: { mean: 1.85, std: 0.22, formatted: "1.85 ± 0.22" },
    delta: "+1.73 lần/câu trả lời",
    significant: true,
  },
  {
    metric: "Citation Count",
    description: "Số lần đường dẫn website thương hiệu được trích dẫn làm căn cứ nguồn",
    formula: "SUM(citations_to_domain) / total_runs",
    before: { mean: 0.00, std: 0.00, formatted: "0.00 ± 0.00" },
    after: { mean: 1.25, std: 0.18, formatted: "1.25 ± 0.18" },
    delta: "+1.25 trích dẫn",
    significant: true,
  },
  {
    metric: "Share of Voice (SoV)",
    description: "Tỷ lệ nhắc thương hiệu so với tổng số lần nhắc tất cả thương hiệu trong ngành",
    formula: "brand_mentions / (brand_mentions + competitor_mentions) * 100%",
    before: { mean: 3.2, std: 1.1, formatted: "3.2% ± 1.1%" },
    after: { mean: 28.6, std: 3.4, formatted: "28.6% ± 3.4%" },
    delta: "+25.4%",
    significant: true,
  },
  {
    metric: "Sentiment Score",
    description: "Sắc thái khi AI nhắc đến thương hiệu (-1 tiêu cực, 0 trung tính, +1 tích cực)",
    formula: "(positive_mentions - negative_mentions) / total_mentions",
    before: { mean: 0.00, std: 0.00, formatted: "0.00 (Chưa có dữ liệu)" },
    after: { mean: 0.74, std: 0.08, formatted: "+0.74 ± 0.08 (Tích cực)" },
    delta: "+0.74",
    significant: true,
  },
  {
    metric: "Prominence Rank",
    description: "Vị trí xuất hiện của thương hiệu trong danh sách đề xuất (thấp hơn là tốt hơn)",
    formula: "AVG(rank_position_in_response)",
    before: { mean: 0.0, std: 0.0, formatted: "Không xuất hiện" },
    after: { mean: 2.1, std: 0.4, formatted: "Hạng 2.1 / top 5 đề xuất" },
    delta: "Lọt top 3 đề xuất",
    significant: true,
  },
];

export const mockPreviewArticles: PreviewArticle[] = [
  {
    id: "prev_art_01",
    title: "Cách pha trà shan tuyết cổ thụ Hà Giang giữ trọn hương vị",
    keyword: "pha trà shan tuyết",
    intent: "informational",
    author: "Nguyễn Thị Lan",
    authorRole: "writer",
    contentVersion: 2,
    revisionHash: "sha256:d8a4f91b7e3240e8",
    status: "draft",
    updatedAt: "27/10/2026 14:10",
    wordCount: 1240,
    hasRevisions: true,
    activeRevisionText: "Bản thảo v2 đang được tác giả cập nhật thêm kỹ thuật hãm nước sôi hạ nhiệt độ về 85°C và thời gian ngâm 45 giây.",
    previousPublishedVersion: {
      version: 1,
      url: "https://test-tea-blog.wordpress.com/2026/10/cach-pha-tra-shan-tuyet/",
      publishedAt: "25/10/2026 09:30",
      approvalId: "appr_v1_confirmed_by_reviewer",
    },
    factCheck: {
      status: "complete",
      claimsChecked: 8,
      totalClaims: 8,
      supportedCount: 8,
      unresolvedCount: 0,
    },
    destination: {
      siteName: "Hiên Trà Blog Thử Nghiệm",
      siteUrl: "https://test-tea-blog.wordpress.com",
      remotePostId: 1042,
      targetAction: "update",
      expectedUrl: "https://test-tea-blog.wordpress.com/2026/10/cach-pha-tra-shan-tuyet/",
      inAllowlist: true,
    },
  },
  {
    id: "prev_art_02",
    title: "Trà thảo mộc giảm căng thẳng: 5 loại hoa thảo dược dịu thần kinh",
    keyword: "trà thảo mộc giảm căng thẳng",
    intent: "informational",
    author: "Nguyễn Thị Lan",
    authorRole: "writer",
    contentVersion: 1,
    revisionHash: "sha256:7f9b1c2e4a8d0531",
    status: "review_pending",
    updatedAt: "27/10/2026 13:45",
    wordCount: 1150,
    hasRevisions: false,
    activeRevisionText: "Bản thảo v1 đã hoàn thành kiểm chứng, đạt điểm Editor 84/100, đã sinh schema markup JSON-LD và đang chờ Reviewer phê duyệt xuất bản.",
    factCheck: {
      status: "complete",
      claimsChecked: 12,
      totalClaims: 12,
      supportedCount: 12,
      unresolvedCount: 0,
    },
    editorReview: {
      score: 84,
      verdict: "pass",
      reviewedAt: "27/10/2026 13:50",
      evaluatedVersion: 1,
      policy: "Khuyến nghị >= 80 và không trượt mục tuân thủ",
      summary: "Bản thảo cấu trúc tốt, answer-first rõ ràng, 16/16 quy tắc kiểm tra đạt yêu cầu. Đủ điều kiện xuất bản.",
      items: mockEditorChecklist,
    },
    jsonLd: {
      generated: true,
      status: "valid",
      evaluatedVersion: 1,
      articleMarkup: {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": "Trà thảo mộc giảm căng thẳng: 5 loại hoa thảo dược dịu thần kinh",
        "inLanguage": "vi-VN",
        "datePublished": "2026-10-27T13:45:00+07:00",
        "dateModified": "2026-10-27T13:45:00+07:00",
        "author": { "@type": "Person", "name": "Nguyễn Thị Lan" },
        "publisher": { "@type": "Organization", "name": "Hiên Trà", "url": "https://hientra.vn" },
      },
      faqMarkup: {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
          {
            "@type": "Question",
            "name": "Nên uống trà thảo mộc giảm căng thẳng vào thời điểm nào trong ngày?",
            "acceptedAnswer": {
              "@type": "Answer",
              "text": "Thời điểm tốt nhất là khoảng 30-45 phút sau bữa tối hoặc trước khi đi ngủ 1 tiếng để cơ thể thư giãn sâu mà không ảnh hưởng hệ tiêu hóa.",
            },
          },
        ],
      },
      organizationMarkup: {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "Hiên Trà",
        "url": "https://hientra.vn",
        "logo": "https://hientra.vn/logo.png",
      },
    },
    destination: {
      siteName: "Hiên Trà Blog Thử Nghiệm",
      siteUrl: "https://test-tea-blog.wordpress.com",
      targetAction: "publish",
      expectedUrl: "https://test-tea-blog.wordpress.com/2026/10/tra-thao-moc-giam-cang-thang/",
      inAllowlist: true,
    },
  },
  {
    id: "prev_art_03",
    title: "So sánh trà ô long và trà xanh: Khác biệt lên men và hương vị",
    keyword: "so sánh trà ô long và trà xanh",
    intent: "commercial",
    author: "Phạm Quốc Việt",
    authorRole: "writer",
    contentVersion: 1,
    revisionHash: "sha256:5a3c8e9b11d7f420",
    status: "changes_requested",
    updatedAt: "27/10/2026 11:20",
    wordCount: 980,
    hasRevisions: false,
    activeRevisionText: "Bản thảo đang bị trả về sửa do thiếu trích dẫn khoa học về nồng độ caffeine.",
    reviewFeedback: {
      reviewerName: "Trần Văn Minh (Reviewer)",
      requestedAt: "27/10/2026 12:05",
      reason: "Đoạn 3 so sánh nồng độ caffeine nhưng chưa dẫn nguồn tin cậy; bảng so sánh thiếu cột mức độ oxy hóa. Vui lòng bổ sung trước khi gửi duyệt lại.",
      lineRef: "Mục 2. So sánh caffeine giữa hai loại trà",
    },
    factCheck: {
      status: "complete",
      claimsChecked: 9,
      totalClaims: 10,
      supportedCount: 8,
      unresolvedCount: 2,
    },
    destination: {
      siteName: "Hiên Trà Blog Thử Nghiệm",
      siteUrl: "https://test-tea-blog.wordpress.com",
      targetAction: "publish",
      expectedUrl: "https://test-tea-blog.wordpress.com/2026/10/so-sanh-tra-o-long-va-tra-xanh/",
      inAllowlist: true,
    },
  },
  {
    id: "prev_art_04",
    title: "5 loại thảo mộc tốt cho giấc ngủ sâu không chứa caffeine",
    keyword: "thảo mộc cho giấc ngủ",
    intent: "informational",
    author: "Nguyễn Thị Lan",
    authorRole: "writer",
    contentVersion: 1,
    revisionHash: "sha256:3c2b1a9f88e7d441",
    status: "draft",
    updatedAt: "27/10/2026 14:00",
    wordCount: 860,
    hasRevisions: false,
    activeRevisionText: "Bản thảo mới viết xong, Fact-checker đang chạy dở (thiếu bằng chứng 2 khẳng định). Chưa có báo cáo Editor và chưa sinh JSON-LD.",
    factCheck: {
      status: "incomplete",
      claimsChecked: 5,
      totalClaims: 7,
      supportedCount: 4,
      unresolvedCount: 3,
    },
    destination: {
      siteName: "Hiên Trà Blog Thử Nghiệm",
      siteUrl: "https://test-tea-blog.wordpress.com",
      targetAction: "draft",
      expectedUrl: "https://test-tea-blog.wordpress.com/2026/10/5-loai-thao-moc-giac-ngu/",
      inAllowlist: true,
    },
  },
];
