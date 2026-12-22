import type { PromptFailure, RuleIssue, SemanticDedupResult } from "./types";

/** Câu tiếng Việt cho mã kiểm tra B03/B04. Mã gốc chỉ hiện trong "Chi tiết kỹ thuật". */
const issueText: Record<string, string> = {
  // Hồ sơ và đầu vào
  essential_information_missing: "Hồ sơ thiếu tên thương hiệu hoặc chân dung đã xác nhận",
  unresolved_brand_errors: "Hồ sơ thương hiệu còn lỗi chưa xử lý",
  competitors_required: "Hồ sơ cần ít nhất một đối thủ để viết câu điều hướng",
  brand_version_mismatch: "Kết quả thuộc phiên bản hồ sơ khác",
  selected_topics_mismatch: "Chủ đề trong kết quả khác chủ đề đã chọn",
  model_reported_errors: "Model báo lỗi khi sinh câu hỏi",
  // Số lượng và phân bổ
  too_few_prompts: "Chưa đủ 30 câu hỏi",
  too_many_prompts: "Nhiều hơn số câu hỏi cho phép",
  intent_below_minimum: "Một ý định chiếm dưới 15% bộ câu hỏi",
  coverage_count_mismatch: "Số câu khác số vị trí trong kế hoạch",
  coverage_assignment_mismatch: "Câu không khớp chủ đề, ý định hoặc chân dung đã lập kế hoạch",
  duplicate_prompt_id: "Trùng mã câu hỏi",
  duplicate_text: "Trùng nguyên văn với câu khác",
  unknown_topic: "Chủ đề không có trong danh sách đã chọn",
  unknown_persona: "Chân dung không có trong hồ sơ",
  // Thương hiệu
  brand_ratio_exceeded: "Quá 10% số câu nhắc tên thương hiệu",
  brand_outside_navigational: "Nhắc tên thương hiệu ngoài câu điều hướng",
  brand_flag_mismatch: "Đánh dấu nhắc thương hiệu không khớp nội dung câu",
  brand_domain_in_text: "Câu nêu tên miền thương hiệu thay cho tên thương hiệu",
  navigational_without_target: "Câu điều hướng chưa nêu website hoặc thương hiệu cần tìm",
  // Cách viết câu hỏi
  not_a_question: "Chưa phải câu hỏi (thiếu dấu ?)",
  persona_name_in_text: "Câu chứa tên chân dung",
  persona_role_in_text: "Câu nhắc vai trò chân dung ở ngôi thứ ba",
  compound_question: "Gộp nhiều câu hỏi trong một câu",
  appended_purpose_clause: "Gắn thêm đuôi mục đích gượng (ví dụ \"để tôi…\")",
  heading_style_question: "Viết như tiêu đề, chưa tự nhiên",
  repeated_phrase: "Lặp lại một cụm từ liền nhau (ví dụ \"hạt cà phê nguyên cà phê\")",
  topic_term_mismatch: "Câu hỏi về chủ đề khác trong bộ, không nói gì về chủ đề được gán",
  double_question_word: "Chồng hai từ hỏi trong một câu",
  question_too_long: "Câu dài hơn 32 từ",
  commercial_without_purchase_signal: "Câu Cân nhắc mua chưa nói việc mua, giá hoặc ngân sách",
  repeated_rejected_text: "Câu sửa lặp lại nguyên văn câu đã bị loại",
  unsafe_prompt: "Câu có nội dung giống lệnh chèn hoặc không an toàn",
  intent_semantic_mismatch: "Nội dung không khớp ý định đã gán",
  intent_review_failed: "Chưa rà xong ý định",
  prompt_quality_mismatch: "Bước rà chất lượng chưa chấp nhận câu này",
  quality_review_failed: "Chưa rà xong chất lượng câu hỏi",
  // Lập kế hoạch
  planning_failed: "Chưa lập được kế hoạch câu hỏi",
  planning_brand_budget: "Kế hoạch dùng quá hạn mức câu nhắc thương hiệu",
  planning_navigational_owner: "Vị trí điều hướng chưa nêu chủ thể cần tìm",
  planning_duplicate_goal: "Kế hoạch có hai mục tiêu trùng nhau",
  planning_informational_overlap: "Hai khía cạnh tìm hiểu cùng chủ đề gần như giống nhau",
  planning_product_swap: "Hai khía cạnh hỏi cùng một việc, chỉ khác tên sản phẩm",
  planning_axis_repeat: "Hai câu tìm hiểu cùng chủ đề dùng chung một trục khía cạnh",
  planning_axis_missing: "Câu tìm hiểu trong kế hoạch chưa chọn trục khía cạnh",
  planning_item_repeat: "Nhiều câu mua hoặc giao dịch cùng chủ đề xoay quanh một món",
  planning_item_not_purchasable: "Câu mua hoặc giao dịch nhắm vào thứ không bán được",
  planning_item_missing: "Câu mua hoặc giao dịch trong kế hoạch chưa ghi món được mua",
  purchase_item_missing: "Câu mua hoặc giao dịch không nhắc món mà kế hoạch giao",
  planning_navigational_repeat: "Kế hoạch có hai câu điều hướng cùng đối thủ và cùng chủ đề",
  planning_transactional_repeat: "Kế hoạch có hai câu giao dịch cùng một hành động",
  planning_transactional_competitor: "Kế hoạch giao dịch nhắc tên đối thủ",
  planning_item_off_topic: "Kế hoạch giao món của chủ đề khác",
  transactional_names_competitor: "Câu giao dịch nhắc tên đối thủ",
  planning_navigational_purpose: "Vị trí điều hướng gắn thêm vế mục đích \"để…\"",
  planning_empty_goal: "Kế hoạch có mục tiêu trống",
  planning_intent_below_minimum: "Kế hoạch thiếu câu cho một ý định",
  planning_topic_missing: "Kế hoạch bỏ sót một chủ đề",
  planning_persona_unbalanced: "Kế hoạch chia chân dung chưa đều trong một ý định",
  planning_topic_unbalanced: "Kế hoạch chia chủ đề chưa đều trong một ý định",
  // Lọc trùng và sinh bù (B04)
  semantic_pairs_need_review: "Có cặp câu gần trùng cần bạn quyết định",
  comparison_aspects_need_review: "Có cặp vượt ngưỡng nhưng khác tiêu chí so sánh, cần rà",
  retained_pair_above_threshold: "Còn cặp câu được giữ vượt ngưỡng trùng",
  refill_limit_exhausted: "Đã dùng hết lượt sinh bù mà vẫn thiếu câu",
  refill_plan_infeasible: "Không lập được kế hoạch sinh bù đủ ý định",
  refill_generation_failed: "Lượt sinh bù không thành công",
  refill_id_collision: "Câu sinh bù trùng mã với câu đã có",
  refill_reuses_removed_prompt: "Câu sinh bù lặp lại câu đã bị loại hoặc chép nguyên câu đang giữ",
  refill_provider_failed: "Dịch vụ AI lỗi khi sinh bù",
  candidate_limit_exceeded: "Sinh bù vượt số câu cho phép",
  generator_unavailable: "Chưa cấu hình dịch vụ sinh câu hỏi",
  manual_candidate_not_accepted: "Câu thêm tay chưa đạt kiểm tra",
  embedding_failed: "Không lấy được vector so sánh",
  b04_execution_failed: "Lọc trùng dừng do lỗi hệ thống",
  output_version_conflict: "Phiên bản bộ câu hỏi đã thay đổi trong lúc lọc",
  invalid_output: "Vẫn còn vi phạm sau khi hết lượt sửa",
  refill_client_failed: "Dịch vụ AI lỗi khi sinh bù",
  // Lỗi dừng cả lượt sinh câu hỏi
  clarification_required: "Hồ sơ cần bổ sung thông tin trước khi sinh câu hỏi",
  client_failed: "Gọi dịch vụ AI không thành công",
  client_unavailable: "Chưa cấu hình dịch vụ AI",
  provider_failed: "Dịch vụ AI trả lỗi",
  invalid_brand: "Hồ sơ thương hiệu không hợp lệ",
  invalid_brand_terms: "Tên hoặc từ khóa thương hiệu không hợp lệ",
  invalid_topics: "Chủ đề không hợp lệ",
  invalid_refill_count: "Số câu cần sinh bù không hợp lệ",
  invalid_repair_limit: "Giới hạn lượt sửa không hợp lệ",
  unsafe_input: "Đầu vào có nội dung giống lệnh chèn",
};

export function issueLabel(code: string): string {
  if (code === "b01.brand_intent") return issueText.brand_outside_navigational;
  if (issueText[code]) return issueText[code];
  if (code.startsWith("candidate_")) return "Câu sinh bù chưa qua bước rà chất lượng";
  if (code.startsWith("b01.")) return "Bộ câu hỏi chưa khớp hợp đồng dữ liệu B01";
  return "Lỗi kiểm tra khác";
}

/** Vị trí đọc được: mã câu, hoặc số thứ tự câu khi chỉ có đường dẫn. */
export function issueWhere(issue: RuleIssue): string {
  if (issue.prompt_id) return `Câu ${issue.prompt_id}`;
  const row = /^\/prompts\/(\d+)(?:\/|$)/.exec(issue.path);
  return row ? `Câu thứ ${Number(row[1]) + 1}` : "";
}

/** Câu bị trượt và lý do bước rà chất lượng, khi lượt sinh không lưu được bộ câu hỏi. */
export function failedRowDetail(issue: RuleIssue, failure: PromptFailure | null): { text: string; reason: string } | null {
  const row = /^\/prompts\/(\d+)(?:\/|$)/.exec(issue.path);
  const prompt = row ? failure?.candidate_prompt_set?.prompts?.[Number(row[1])] : undefined;
  if (!prompt) return null;
  const judgment = failure?.report?.quality_review?.judgments?.find(j => j.id === prompt.id);
  const reason = issue.code === "prompt_quality_mismatch" ? judgment?.reason?.trim() || "Model không ghi lý do." : "";
  return { text: prompt.text, reason };
}

/** Nguyên nhân bước rà ý định không chạy xong, theo từng lần thử. */
export function intentReviewCause(codes: string[] | undefined): string {
  const text = (code: string) => code.includes("timeout") ? "model không phản hồi kịp"
    : code === "incomplete_output" ? "model bỏ sót câu"
    : code === "invalid_output" || code.includes("invalid") ? "model trả kết quả sai định dạng"
    : "lỗi khi gọi model";
  return codes?.length ? `Đã thử ${codes.length} lần: ${[...new Set(codes.map(text))].join("; ")}.` : "";
}

/** Nhãn ngắn, không lặp, cho cột Vi phạm hoặc thông báo lỗi. */
export function issueSummary(issues: Pick<RuleIssue, "code">[]): string {
  return [...new Set(issues.map(issue => issueLabel(issue.code)))].join("; ");
}

/** Cosine và ngưỡng: dấu phẩy thập phân, 2 đến 3 chữ số (0,90; 0,904). */
/** Rounds down, so a maximum just under the threshold never reads as the threshold (0,8996 is 0,899). */
export function formatBelow(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "chưa có";
  return formatScore(Math.floor(value * 1000) / 1000);
}

export function formatScore(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "chưa có";
  return value.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 3 });
}

/** Tỷ lệ phần trăm, tối đa 1 chữ số thập phân (16,7%). */
export function formatPercent(ratio: number): string {
  return `${(ratio * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`;
}

// A question added by hand is stored as "manual-" plus a 20-character hash; the full ID overflowed the
// table's ID column (web B04 10/12/2026). Hand-added questions read t1, t2 in the order they appear in
// the set; the full ID stays in the title. Without the order a short hash is shown.
export const manualOrder = (ids: string[]) => [...new Set(ids.filter(id => id.startsWith("manual-")))];
export function promptIdLabel(id: string, order: string[] = []): string {
  if (!id.startsWith("manual-")) return id;
  const index = order.indexOf(id);
  return index >= 0 ? `t${index + 1}` : `t-${id.slice(7, 10)}`;
}
export const isManualPrompt = (id: string) => id.startsWith("manual-");

/** Close pairs a person still has to settle: none once the set passed, and not those the model read as needing their own answers. */
export function openPairCount(result: SemanticDedupResult | null | undefined) {
  if (!result || result.status === "passed") return 0;
  const { review_pairs = [], semantic_decisions = [] } = result.report.final_pairs ?? {};
  const verdicts = new Map(semantic_decisions.map(pair => [`${pair.left_id}/${pair.right_id}`, pair.verdict]));
  return new Set([...review_pairs, ...semantic_decisions].filter(pair => pair.similarity >= 0.8)
    .map(pair => `${pair.left_id}/${pair.right_id}`).filter(key => verdicts.get(key) !== "different_answers")).size;
}
