let activeNewsroom = "";

export class ApiError extends Error {
  constructor(public readonly status: number, message: string, public readonly payload?: unknown) {
    super(message);
  }
}

export function setActiveNewsroom(id: string) {
  activeNewsroom = id;
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(activeNewsroom ? { "X-Folio-Newsroom": activeNewsroom } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new Error("Không kết nối được máy chủ. Hãy khởi động ứng dụng rồi thử lại.");
  }
  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error("Máy chủ chưa sẵn sàng. Hãy kiểm tra backend đang chạy rồi thử lại.");
  }
  if (response.status === 401 && !path.startsWith("/auth/"))
    window.dispatchEvent(new Event("folio:session-expired"));
  if (!response.ok)
    throw new ApiError(response.status, typeof result.error === "string" ? result.error
      : result.error?.message || "Không thể kết nối với máy chủ.", result);
  return result;
}
export const post = <T>(path: string, data: unknown = {}) =>
  api<T>(path, { method: "POST", body: JSON.stringify(data) });
