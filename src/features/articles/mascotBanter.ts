import type { Article } from "../../types";
import type { ArticleAgent } from "./articleAgents";
import { actionableArticles, isArticleRunning, readyToSubmit } from "./state";

export type MascotTarget = "user" | ArticleAgent;
export type MascotPose = "talk" | "jump" | "wave" | "blush" | "cheer" | "peek";
export type MascotGaze = "left" | "right" | "user";
export type MascotAction =
  | "none"
  | "open_ready"
  | "open_issue"
  | "open_active"
  | "open_notifications"
  | "open_calendar_list"
  | "use_topic";

export type HomeDrawerInteraction =
  | "activity"
  | "calendar"
  | "profile"
  | "suggestions"
  | "calendar_started";

export interface BanterLine {
  speaker: ArticleAgent;
  target: MascotTarget;
  pose: MascotPose;
  text: string;
  action: MascotAction;
  gaze?: MascotGaze;
}

export interface BanterSkit {
  id: string;
  lines: BanterLine[];
}

export interface LoungeContext {
  displayName: string;
  brandName: string;
  timeOfDay: string;
  readyArticle?: Article;
  activeArticle?: Article;
  issueArticle?: Article;
  interestingArticle?: Article;
  notificationCount: number;
  articleCount: number;
  sourceCount: number;
  promptCount: number;
  calendarCount: number;
  runningCalendarCount: number;
  brandVoice?: string;
  brandAudience?: string;
  samplePrompt?: { id: string; text: string; intent?: string; topic?: string };
}

export const MASCOT_ORDER: { id: ArticleAgent; shortRole: string }[] = [
  { id: "research", shortRole: "Tìm nguồn" },
  { id: "curator", shortRole: "Lọc nguồn" },
  { id: "outline", shortRole: "Lập dàn ý" },
  { id: "writer", shortRole: "Viết bài" },
  { id: "check", shortRole: "Kiểm chứng" },
  { id: "editor", shortRole: "Biên tập" },
  { id: "supervisor", shortRole: "Giám sát" },
];

export function shortTitle(text: string, limit = 42): string {
  const clean = text.trim();
  if (clean.length <= limit) return clean;
  return `${clean.slice(0, limit - 1).trimEnd()}…`;
}

export function timeOfDayLabel(date = new Date()): string {
  const hour = date.getHours();
  if (hour < 12) return "buổi sáng";
  if (hour < 18) return "buổi chiều";
  return "buổi tối";
}

export function buildLoungeContext({
  displayName,
  brandName,
  articles,
  samplePrompt,
  role,
  sourceCount = 0,
  promptCount = 0,
  calendarCount = 0,
  runningCalendarCount = 0,
  brandVoice,
  brandAudience,
}: {
  displayName?: string;
  brandName?: string;
  articles: Article[];
  samplePrompt?: { id: string; text: string; intent?: string; topic?: string };
  role?: string;
  sourceCount?: number;
  promptCount?: number;
  calendarCount?: number;
  runningCalendarCount?: number;
  brandVoice?: string;
  brandAudience?: string;
}): LoungeContext {
  const activePool = articles.filter((a) => !a.archivedAt);
  const alerts = actionableArticles(activePool, role);
  const readyArticle = activePool.find(readyToSubmit);
  const activeArticle = activePool.find((a) => isArticleRunning(a.status) || a.status === "draft");
  const issueArticle = alerts.find((item) => item.tone === "error" || item.tone === "attention")?.article;
  const interestingArticle = activeArticle ?? readyArticle ?? activePool[0];

  return {
    displayName: displayName?.trim() || "bạn",
    brandName: brandName?.trim() || "tòa soạn",
    timeOfDay: timeOfDayLabel(),
    readyArticle,
    activeArticle,
    issueArticle,
    interestingArticle,
    notificationCount: alerts.length,
    articleCount: activePool.length,
    sourceCount,
    promptCount,
    calendarCount,
    runningCalendarCount,
    brandVoice: brandVoice?.trim() || undefined,
    brandAudience: brandAudience?.trim() || undefined,
    samplePrompt,
  };
}

/** Zero-token, context-aware Vietnamese skits so the lounge feels immediately alive. */
export function buildLocalSkits(ctx: LoungeContext): BanterSkit[] {
  const skits: BanterSkit[] = [];
  const name = ctx.displayName;
  const brand = ctx.brandName;

  // 1. Greeting the user warmly
  skits.push({
    id: "greet-user",
    lines: [
      {
        speaker: "writer",
        target: "user",
        pose: "wave",
        text: `Chào ${ctx.timeOfDay} ${name}! Hôm nay bạn có muốn viết bài gì cho ${brand} không?`,
        action: "none",
      },
      {
        speaker: "outline",
        target: "writer",
        pose: "cheer",
        text: "Bé Gạo sẵn bút rồi, mình cũng chuẩn bị sẵn dàn ý gọn ghẽ luôn nè!",
        action: "none",
      },
    ],
  });

  // 2. Ready-to-approve article nudge
  if (ctx.readyArticle) {
    skits.push({
      id: `ready-${ctx.readyArticle.id}`,
      lines: [
        {
          speaker: "supervisor",
          target: "user",
          pose: "wave",
          text: `Ôi ${name} ơi, bài “${shortTitle(ctx.readyArticle.title)}” sẵn sàng duyệt rồi kìa!`,
          action: "open_ready",
        },
        {
          speaker: "editor",
          target: "supervisor",
          pose: "cheer",
          text: "Mình rà xong cả bố cục lẫn giọng văn rồi, mở xem là duyệt được ngay đó.",
          action: "open_ready",
        },
      ],
    });
  }

  // 3. Playful jump show-off between Bé Mè and Bé Gạo
  skits.push({
    id: "skit-jump",
    lines: [
      {
        speaker: "outline",
        target: "writer",
        pose: "jump",
        text: "Bé Gạo ơi, nhìn mình nhảy nè! Cao chưa nè?",
        action: "none",
      },
      {
        speaker: "writer",
        target: "outline",
        pose: "cheer",
        text: "Ối Bé Mè nhảy giỏi quá, cẩn thận rơi mất cái mũ nồi nha!",
        action: "none",
      },
    ],
  });

  // 4. Notification / issue nudge if there are alerts
  if (ctx.notificationCount > 0) {
    skits.push({
      id: `alerts-${ctx.notificationCount}`,
      lines: [
        {
          speaker: "research",
          target: "user",
          pose: "wave",
          text: `${name} ơi, bạn có ${ctx.notificationCount} thông báo cần xem ở chuông góc trái kìa!`,
          action: "open_notifications",
        },
        ...(ctx.issueArticle
          ? [{
              speaker: "check" as ArticleAgent,
              target: "user" as MascotTarget,
              pose: "talk" as MascotPose,
              text: `Nhất là bài “${shortTitle(ctx.issueArticle.title)}” đang chờ bạn ghé qua đó.`,
              action: "open_issue" as MascotAction,
            }]
          : []),
      ],
    });
  }

  // 5. Cute telephone compliment: Bé Tiêu -> Bé Gạo -> Bé Đậu
  skits.push({
    id: "skit-telephone-cute",
    lines: [
      {
        speaker: "research",
        target: "writer",
        pose: "talk",
        text: "Này Bé Gạo, nhắn giùm Bé Đậu là cậu ấy dễ thương lắm nha!",
        action: "none",
      },
      {
        speaker: "writer",
        target: "check",
        pose: "wave",
        text: "Bé Đậu ơi, Bé Tiêu nhờ mình nói là cậu dễ thương lắm kìa!",
        action: "none",
      },
      {
        speaker: "check",
        target: "research",
        pose: "blush",
        text: "Ơ kìa… cảm ơn hai cậu nhiều nha, làm mình ngại kiểm chứng luôn á!",
        action: "none",
      },
    ],
  });

  // 6. Praising an existing / drafting article topic
  if (ctx.interestingArticle) {
    skits.push({
      id: `praise-${ctx.interestingArticle.id}`,
      lines: [
        {
          speaker: "editor",
          target: "user",
          pose: "talk",
          text: `Mình thấy bài “${shortTitle(ctx.interestingArticle.title)}” của ${name} chủ đề hay ghê đó!`,
          action: ctx.activeArticle?.id === ctx.interestingArticle.id ? "open_active" : "open_ready",
        },
        {
          speaker: "curator",
          target: "editor",
          pose: "cheer",
          text: "Đúng luôn, nguồn tài liệu cho chủ đề đó đọc thích lắm nha!",
          action: "none",
        },
      ],
    });
  }

  // 7. Topic suggestion from the newsroom's real prompt bank
  if (ctx.samplePrompt) {
    skits.push({
      id: `topic-${ctx.samplePrompt.id}`,
      lines: [
        {
          speaker: "outline",
          target: "user",
          pose: "wave",
          text: `Hay hôm nay viết thử “${shortTitle(ctx.samplePrompt.text, 48)}” đi ${name}?`,
          action: "use_topic",
        },
        {
          speaker: "research",
          target: "outline",
          pose: "jump",
          text: "Chốt kèo đi, mình chạy đi gom nguồn uy tín liền luôn!",
          action: "use_topic",
        },
      ],
    });
  }

  // 8. Bé Bắp & Bé Lứt team check-in
  skits.push({
    id: "skit-team-ready",
    lines: [
      {
        speaker: "supervisor",
        target: "curator",
        pose: "talk",
        text: "Bé Bắp ơi, kho nguồn hôm nay vẫn sạch đẹp chứ?",
        action: "none",
      },
      {
        speaker: "curator",
        target: "supervisor",
        pose: "cheer",
        text: "Dạ chuẩn chỉnh luôn anh Lứt, nguồn nào kém chất lượng em loại hết rồi!",
        action: "none",
      },
      {
        speaker: "supervisor",
        target: "user",
        pose: "wave",
        text: `Cả đội 7 bé ở ${brand} đều sẵn sàng rồi đó ${name}!`,
        action: "none",
      },
    ],
  });

  return skits;
}

/** Direct cute reaction when the user clicks on a specific mascot. */
export function reactionForMascot(agent: ArticleAgent, ctx: LoungeContext): BanterSkit {
  const name = ctx.displayName;
  switch (agent) {
    case "research":
      return {
        id: `tap-research-${Date.now()}`,
        lines: [{
          speaker: "research",
          target: "user",
          pose: "jump",
          text: `Hú hú ${name}! Nhập chủ đề đi để Bé Tiêu chạy đi tìm nguồn chuẩn cho nè!`,
          action: ctx.samplePrompt ? "use_topic" : "none",
        }],
      };
    case "curator":
      return {
        id: `tap-curator-${Date.now()}`,
        lines: [{
          speaker: "curator",
          target: "user",
          pose: "wave",
          text: `Chào ${name}, Bé Bắp đang đeo kính soi kỹ từng nguồn cho ${ctx.brandName} đây!`,
          action: "none",
        }],
      };
    case "outline":
      return {
        id: `tap-outline-${Date.now()}`,
        lines: [
          {
            speaker: "outline",
            target: "writer",
            pose: "jump",
            text: "Bé Gạo nhìn mình xoay một vòng vẽ dàn ý nè!",
            action: "none",
          },
          {
            speaker: "writer",
            target: "outline",
            pose: "cheer",
            text: "Dễ thương ghê, dàn ý chắc chắn mượt lắm đây!",
            action: "none",
          },
        ],
      };
    case "writer":
      return {
        id: `tap-writer-${Date.now()}`,
        lines: [{
          speaker: "writer",
          target: "user",
          pose: "wave",
          text: ctx.interestingArticle
            ? `Bài “${shortTitle(ctx.interestingArticle.title)}” thú vị ghê ${name}, viết thêm bài mới nhé!`
            : `Bé Gạo sẵn sàng viết bản thảo đúng giọng ${ctx.brandName} cho ${name} rồi nè!`,
          action: "none",
        }],
      };
    case "check":
      return {
        id: `tap-check-${Date.now()}`,
        lines: [{
          speaker: "check",
          target: "user",
          pose: "blush",
          text: `Ui ${name} bấm vào mình làm hết hồn… Bé Đậu hứa kiểm chứng từng câu thật kỹ nha!`,
          action: ctx.issueArticle ? "open_issue" : "none",
        }],
      };
    case "editor":
      return {
        id: `tap-editor-${Date.now()}`,
        lines: [{
          speaker: "editor",
          target: "user",
          pose: "cheer",
          text: ctx.readyArticle
            ? `Có bài “${shortTitle(ctx.readyArticle.title)}” mượt lắm rồi, ${name} ghé duyệt nha!`
            : `Bé Cám đang chờ chấm điểm biên tập và chuẩn GEO cho bài tiếp theo của ${name}!`,
          action: ctx.readyArticle ? "open_ready" : "none",
        }],
      };
    case "supervisor":
      return {
        id: `tap-supervisor-${Date.now()}`,
        lines: [{
          speaker: "supervisor",
          target: "user",
          pose: "wave",
          text: ctx.notificationCount > 0
            ? `Bé Lứt báo cáo: ${name} đang có ${ctx.notificationCount} mục cần xem ở nút chuông nhé!`
            : `Bé Lứt đang giám sát toàn bộ tòa soạn ${ctx.brandName}, mọi thứ rất ổn áp ${name}!`,
          action: ctx.notificationCount > 0 ? "open_notifications" : "none",
        }],
      };
  }
}

/** Immediate context-aware dialogue when the user opens Hoạt động, Hồ sơ tòa soạn, Lịch nội dung, or Gợi ý chủ đề. */
export function reactionForDrawer(
  kind: HomeDrawerInteraction,
  ctx: LoungeContext,
  variation = 0,
  extra?: { itemCount?: number },
): BanterSkit {
  const name = ctx.displayName;
  const brand = ctx.brandName;
  const stamp = Date.now();

  if (kind === "calendar_started") {
    const count = extra?.itemCount || 8;
    return {
      id: `drawer-cal-start-${stamp}`,
      lines: [
        {
          speaker: "supervisor",
          target: "user",
          gaze: "right",
          pose: "cheer",
          text: `Đã nhận lịch ${count} bài cho ${brand} rồi ${name}! Cả đội bắt đầu chia lượt viết ngay đây.`,
          action: "open_calendar_list",
        },
        {
          speaker: "research",
          target: "supervisor",
          pose: "jump",
          text: "Xuất phát thôi cả nhà ơi, vào Bài viết rồi mở Lịch nội dung để theo dõi tiến độ nhé!",
          action: "open_calendar_list",
        },
      ],
    };
  }

  if (kind === "activity") {
    const variants: BanterLine[][] = [
      [
        {
          speaker: "supervisor",
          target: "user",
          gaze: "right",
          pose: "wave",
          text: `Bảng hoạt động bên phải ghi lại đủ mọi bước của ${brand} đó ${name}, bấm vào từng dòng là mở ngay!`,
          action: "none",
        },
        {
          speaker: "editor",
          target: "supervisor",
          pose: "cheer",
          text: "Muốn lập lịch viết tự động 8 bài thì bấm qua tab Lịch nội dung ở góc trên nhé!",
          action: "none",
        },
      ],
      [
        {
          speaker: "check",
          target: "user",
          gaze: "right",
          pose: "talk",
          text: ctx.interestingArticle
            ? `Nhật ký đang theo sát tiến độ bài “${shortTitle(ctx.interestingArticle.title, 36)}” cho ${name} nè!`
            : `Mọi lượt tìm nguồn, viết bài và kiểm chứng ở ${brand} đều cập nhật theo thời gian thực bên phải nha ${name}.`,
          action: ctx.readyArticle ? "open_ready" : ctx.activeArticle ? "open_active" : "none",
        },
        {
          speaker: "curator",
          target: "check",
          pose: "cheer",
          text: "Cả 7 bé làm bước nào cũng ghi chú rõ ràng để bạn dễ kiểm tra luôn!",
          action: "none",
        },
      ],
      [
        {
          speaker: "research",
          target: "user",
          gaze: "right",
          pose: "peek",
          text: `Để Bé Tiêu ngó qua hoạt động bên phải xem hôm nay đội mình chạy chăm cỡ nào nha ${name}!`,
          action: ctx.runningCalendarCount > 0 ? "open_calendar_list" : "none",
        },
        {
          speaker: "supervisor",
          target: "research",
          pose: "wave",
          text: ctx.runningCalendarCount > 0
            ? `Đang có ${ctx.runningCalendarCount} lịch nội dung chạy song song đó, bấm xem tiến độ được liền luôn!`
            : "Tòa soạn đang gọn gàng lắm, cần bài mới là cả đội sẵn sàng ngay!",
          action: ctx.runningCalendarCount > 0 ? "open_calendar_list" : "none",
        },
      ],
    ];
    return {
      id: `drawer-activity-${stamp}`,
      lines: variants[variation % variants.length],
    };
  }

  if (kind === "calendar") {
    const variants: BanterLine[][] = [
      [
        {
          speaker: "outline",
          target: "user",
          gaze: "right",
          pose: "cheer",
          text: `Lập lịch 4 tuần bên phải là tụi mình tự chia đều 8 bài chuẩn GEO cho ${brand} luôn đó ${name}!`,
          action: ctx.calendarCount > 0 ? "open_calendar_list" : "none",
        },
        {
          speaker: "writer",
          target: "outline",
          pose: "jump",
          text: "Chọn ngày rồi bấm Tạo 8 bài đi, Bé Gạo với cả đội thay nhau viết gọn gàng cho!",
          action: "none",
        },
      ],
      [
        {
          speaker: "supervisor",
          target: "user",
          gaze: "right",
          pose: "wave",
          text: ctx.runningCalendarCount > 0
            ? `Lịch nội dung của ${brand} đang chạy mượt lắm ${name}, vào mục Lịch nội dung xem đủ 8 bài nhé!`
            : `Mỗi lịch 8 bài đều gắn sẵn liên kết nội bộ giữa các bài cùng chủ đề đó ${name}.`,
          action: ctx.calendarCount > 0 ? "open_calendar_list" : "none",
        },
        {
          speaker: "editor",
          target: "supervisor",
          pose: "talk",
          text: "Viết xong bài nào là tụi mình đẩy sang chờ duyệt, không bao giờ tự đăng đâu nha!",
          action: "none",
        },
      ],
    ];
    return {
      id: `drawer-calendar-${stamp}`,
      lines: variants[variation % variants.length],
    };
  }

  if (kind === "profile") {
    const variants: BanterLine[][] = [
      [
        {
          speaker: "editor",
          target: "user",
          gaze: "right",
          pose: "talk",
          text: `Đây là hồ sơ ${brand} nè ${name}! Tụi mình bám sát tệp khách hàng và giọng văn ở đây trước khi viết.`,
          action: "none",
        },
        {
          speaker: "writer",
          target: "editor",
          pose: "cheer",
          text: ctx.brandVoice
            ? `Mình thuộc làu giọng văn của ${brand} rồi, viết đảm bảo tự nhiên và đúng tông luôn!`
            : `Có ${ctx.sourceCount} nguồn tri thức làm nền nên Bé Gạo viết chắc tay lắm nha!`,
          action: "none",
        },
      ],
      [
        {
          speaker: "curator",
          target: "user",
          gaze: "right",
          pose: "wave",
          text: `Hồ sơ ${brand} hiện có ${ctx.articleCount} bài viết và ${ctx.sourceCount} nguồn tri thức đó ${name}!`,
          action: "none",
        },
        {
          speaker: "supervisor",
          target: "curator",
          pose: "talk",
          text: "Muốn rủ thêm cộng tác viên viết hoặc duyệt bài thì bấm Mời thành viên ở khung bên phải nha.",
          action: "none",
        },
      ],
      [
        {
          speaker: "check",
          target: "user",
          gaze: "right",
          pose: "blush",
          text: `Mỗi lần kiểm chứng số liệu là Bé Đậu đối chiếu kỹ với hồ sơ ${brand} bên phải lắm đó ${name}!`,
          action: "none",
        },
        {
          speaker: "editor",
          target: "check",
          pose: "cheer",
          text: "Chuẩn chỉnh luôn, không bao giờ để lệch thông tin thương hiệu đâu!",
          action: "none",
        },
      ],
    ];
    return {
      id: `drawer-profile-${stamp}`,
      lines: variants[variation % variants.length],
    };
  }

  // "suggestions" (left drawer)
  const variants: BanterLine[][] = [
    [
      {
        speaker: "outline",
        target: "user",
        gaze: "left",
        pose: "wave",
        text: `Bên trái có ${ctx.promptCount || 30} câu hỏi khách hàng của ${brand} nè ${name}, mở từng nhóm để chọn nha!`,
        action: "none",
      },
      {
        speaker: "research",
        target: "outline",
        pose: "jump",
        text: "Bấm chọn một câu là điền thẳng vào khung viết, mình chạy đi săn nguồn liền luôn!",
        action: "none",
      },
    ],
    [
      {
        speaker: "writer",
        target: "user",
        gaze: "left",
        pose: "peek",
        text: `Nhiều chủ đề hay ghê ${name} ơi! Chọn thử một câu bên trái để tụi mình lên bản thảo nào!`,
        action: "none",
      },
      {
        speaker: "outline",
        target: "writer",
        pose: "cheer",
        text: "Các câu hỏi đều được gom theo từng nhóm chủ đề khách hàng hay hỏi AI nhất đó!",
        action: "none",
      },
    ],
  ];
  return {
    id: `drawer-suggestions-${stamp}`,
    lines: variants[variation % variants.length],
  };
}
