let activeNewsroom = "";
export function currentNewsroomId(): string {
  return activeNewsroom || "default";
}
let newsroomEpoch = 0;
let sessionEpoch = 0;

export function sessionExpiryHandler() {
  const requestEpoch = sessionEpoch;
  return () => {
    if (requestEpoch !== sessionEpoch) return;
    sessionEpoch += 1;
    window.dispatchEvent(new Event("folio:session-expired"));
  };
}

export class ApiError extends Error {
  constructor(public readonly status: number, message: string, public readonly payload?: unknown) {
    super(message);
  }
}

export function setActiveNewsroom(id: string) {
  if (id !== activeNewsroom) newsroomEpoch += 1;
  activeNewsroom = id;
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const requestEpoch = newsroomEpoch;
  const expireSession = sessionExpiryHandler();
  const changesSession = ["/auth/login", "/auth/logout", "/auth/change-password", "/auth/reset-password"].includes(path);
  const scopedRequest = !!activeNewsroom && !path.startsWith("/auth/") && !/^\/newsrooms(?:\/|$)/.test(path);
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
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new Error("Không kết nối được máy chủ. Hãy khởi động ứng dụng rồi thử lại.");
  }
  // A successful login or logout has already changed the browser cookie.
  if (response.ok && changesSession) sessionEpoch += 1;
  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error("Máy chủ chưa sẵn sàng. Hãy kiểm tra backend đang chạy rồi thử lại.");
  }
  // A late response must not trigger an automatic save/run in another newsroom.
  if (scopedRequest && requestEpoch !== newsroomEpoch)
    throw new Error("Bạn đã chuyển tòa soạn. Kết quả của thao tác trước không được dùng để tiếp tục ở tòa soạn mới.");
  if (response.status === 401 && !path.startsWith("/auth/")) expireSession();
  if (!response.ok)
    throw new ApiError(response.status, typeof result.error === "string" ? result.error
      : result.error?.message || "Không thể kết nối với máy chủ.", result);
  return result;
}

export async function apiWithEtag<T>(
  path: string,
  options: RequestInit = {},
  etag?: string | null,
): Promise<{ status: 304; etag: string | null } | { status: 200; data: T; etag: string | null }> {
  const requestEpoch = newsroomEpoch;
  const expireSession = sessionExpiryHandler();
  const scopedRequest = !!activeNewsroom && !path.startsWith("/auth/") && !/^\/newsrooms(?:\/|$)/.test(path);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(activeNewsroom ? { "X-Folio-Newsroom": activeNewsroom } : {}),
        ...(etag ? { "If-None-Match": etag } : {}),
        ...options.headers,
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new Error("Không kết nối được máy chủ. Hãy khởi động ứng dụng rồi thử lại.");
  }
  if (scopedRequest && requestEpoch !== newsroomEpoch)
    throw new Error("Bạn đã chuyển tòa soạn. Kết quả của thao tác trước không được dùng để tiếp tục ở tòa soạn mới.");
  if (response.status === 401 && !path.startsWith("/auth/")) expireSession();
  if (response.status === 304) {
    return { status: 304, etag: response.headers.get("etag") ?? etag ?? null };
  }
  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error("Máy chủ chưa sẵn sàng. Hãy kiểm tra backend đang chạy rồi thử lại.");
  }
  if (!response.ok)
    throw new ApiError(response.status, typeof result.error === "string" ? result.error
      : result.error?.message || "Không thể kết nối với máy chủ.", result);
  return { status: 200, data: result as T, etag: response.headers.get("etag") };
}
/** A file the server builds, such as a PDF. Errors still come back as JSON. */
export async function apiFile(path: string): Promise<Blob> {
  const expireSession = sessionExpiryHandler();
  const response = await fetch(`/api${path}`, { headers: activeNewsroom ? { "X-Folio-Newsroom": activeNewsroom } : {} })
    .catch(() => { throw new Error("Không kết nối được máy chủ. Hãy khởi động ứng dụng rồi thử lại."); });
  if (response.status === 401) expireSession();
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof problem.error === "string" ? problem.error : "Chưa tải được file.");
  }
  return response.blob();
}
export const post = <T>(path: string, data: unknown = {}) =>
  api<T>(path, { method: "POST", body: JSON.stringify(data) });
