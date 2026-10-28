const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
import { validateJson } from './agent/schema.ts';
import { DATA_POLICY } from './agent/security.ts';

export function aiConfig(env = process.env) {
  if (!env.UPSTAGE_API_KEY?.trim()) return null;
  const baseUrl = (env.UPSTAGE_BASE_URL || "https://api.upstage.ai/v1").replace(
    /\/$/,
    "",
  );
  const url = new URL(baseUrl);
  if (
    url.protocol !== "https:" ||
    url.hostname !== "api.upstage.ai" ||
    url.username ||
    url.password ||
    url.search ||
    url.hash
  ) {
    throw new Error(
      "UPSTAGE_BASE_URL cần trỏ tới HTTPS API chính thức của Upstage.",
    );
  }
  return {
    apiKey: env.UPSTAGE_API_KEY.trim(),
    baseUrl,
    model: env.UPSTAGE_MODEL || "solar-mini4",
  };
}

export function createAiClient(config, fetchImpl = fetch) {
  if (!config) return null;
  return {
    model: config.model,
    provider: "Upstage",
    forModel(model) {
      if (!["solar-mini4", "solar-pro4"].includes(model))
        throw new Error("Model chưa được hỗ trợ.");
      return createAiClient({ ...config, model }, fetchImpl);
    },
    async json({
      system,
      user,
      schema,
      name = "folio_response",
      maxTokens = 5000,
    }) {
      const start = Date.now();
      for (let attempt = 0; attempt < 3; attempt++) {
        let response;
        try {
          response = await fetchImpl(`${config.baseUrl}/chat/completions`, {
            method: "POST",
            headers: {
              Authorization: `Bearer ${config.apiKey}`,
              "Content-Type": "application/json",
            },
            signal: AbortSignal.timeout(120_000),
            body: JSON.stringify({
              model: config.model,
              messages: [
                { role: "system", content: `${DATA_POLICY}\n${system}` },
                { role: "user", content: user },
              ],
              temperature: 0.3,
              reasoning_effort: "none",
              max_tokens: maxTokens,
              response_format: {
                type: "json_schema",
                json_schema: { name, strict: true, schema },
              },
            }),
          });
        } catch {
          throw new Error(
            "Không kết nối được Upstage hoặc đã quá 120 giây. Kiểm tra mạng rồi chạy lại.",
          );
        }
        if (!response.ok) {
          // Never echo upstream bodies; they may contain request details or credentials.
          await response.body?.cancel();
          if ([429, 502, 503, 504].includes(response.status) && attempt < 2) {
            await wait(1000 * 2 ** attempt);
            continue;
          }
          throw new Error(
            response.status === 401 || response.status === 403
              ? `Upstage từ chối xác thực (HTTP ${response.status}). Kiểm tra API key trong .env.`
              : `Upstage trả HTTP ${response.status}. Thử lại hoặc kiểm tra hạn mức/model.`,
          );
        }
        let result;
        try { result = await response.json(); } catch { throw new Error('Provider trả response JSON không hợp lệ.'); }
        if (result.choices?.[0]?.message?.tool_calls?.length) throw new Error('Provider trả tool call ngoài quyền read-only; không thực thi.');
        if (result.choices?.[0]?.finish_reason === "length")
          throw new Error(
            "Model hết giới hạn token trước khi hoàn tất JSON. Thử chủ đề cụ thể hơn.",
          );
        const content = result.choices?.[0]?.message?.content;
        if (typeof content !== "string")
          throw new Error("Upstage chưa trả nội dung hợp lệ.");
        let data;
        try {
          data = JSON.parse(content);
        } catch {
          throw new Error(
            "Model trả JSON không hợp lệ. Workflow đã dừng để tránh lưu dữ liệu sai.",
          );
        }
        return {
          data: validateJson(schema, data, name),
          usage: {
            inputTokens: result.usage?.prompt_tokens || 0,
            outputTokens: result.usage?.completion_tokens || 0,
            totalTokens: result.usage?.total_tokens || 0,
            latencyMs: Date.now() - start,
          },
          model: result.model || config.model,
        };
      }
    },
  };
}

export const objectSchema = (properties) => ({
  type: "object",
  properties,
  required: Object.keys(properties),
  additionalProperties: false,
});
export const stringSchema = { type: "string" };
export const stringsSchema = { type: "array", items: stringSchema };
export const probeSchema = objectSchema({ message: stringSchema });

export async function probeAi(client) {
  if (!client) throw new Error("Chưa có UPSTAGE_API_KEY trong .env.");
  const result = await client.json({
    system: "Trả về JSON theo schema. Không thêm lời giải thích.",
    user: "Viết một câu tiếng Việt ngắn xác nhận kết nối đến Folio thành công.",
    schema: probeSchema,
    name: "folio_connection",
    maxTokens: 128,
  });
  return {
    ok: true,
    model: result.model,
    message: result.data.message,
    usage: result.usage,
  };
}
