---
name: geo-outline
description: Dựng dàn ý trả lời trực tiếp, có cấu trúc và vị trí dẫn nguồn cho bài GEO tiếng Việt.
---

# GEO outline - contract mẫu cho đồ án

## Khi dùng

Trước bước Writer viết bài hoặc khi cần sửa cấu trúc. Workflow AI nạp skill khi lập dàn ý và viết bài.

## Đầu vào

Chủ đề, keyword, tập prompt mục tiêu có ID, brand kit và kết quả truy hồi có source/chunk ID.

## Đầu ra

OutlinePlan: title, meta_description, primary_keyword, secondary_keywords, target_prompts, sections và FAQ.

Mỗi section giữ id, heading, level, answer_first, points, format, needs_citation và target_prompt_ids. FAQ giữ question và target_prompt_ids. Giữ nguyên ID và nội dung của target_prompts đầu vào. Cấp heading bắt đầu từ H2, không nhảy cấp.

## Các bước

1. Nhóm câu hỏi theo intent và gắn mỗi câu hỏi với một mục H2 hoặc FAQ.
2. Mỗi H2 có answer-first dự kiến không quá 60 từ.
3. Chọn đoạn văn, bảng, danh sách hoặc bước làm phù hợp.
4. Đánh dấu needs_citation. Khi viết, citation chỉ dùng cặp sourceId/chunkId có trong evidence, giữ vị trí gắn nguồn ngay tại câu số liệu.
5. Dự kiến ít nhất một bảng và bốn câu FAQ khi làm UC-03.

## Ràng buộc

Không nhồi keyword, không chèn chỉ dẫn ẩn cho LLM. Nguồn không đủ thì ghi thiếu; không bịa URL hoặc dữ kiện.

## Ví dụ

Chủ đề “Pha trà thảo mộc tại nhà”: H2 trả lời cách bắt đầu; H2 chọn hương vị và dụng cụ; bảng lựa chọn; các bước; FAQ; nguồn.

## Final check

Schema đúng, tất cả target prompt được phủ, heading có mục đích rõ, vị trí citation truy được về nguồn, không thêm chỉ dẫn ngoài quyền.
