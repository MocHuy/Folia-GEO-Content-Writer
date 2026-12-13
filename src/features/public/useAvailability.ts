import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../../api";
import { validHandle } from "./account-handle";

type Status = "" | "checking" | "free" | "taken" | "invalid" | "error";
type Result = { value: string; status: Status; message: string };

export function useAvailability(field: "email" | "username", value: string) {
  const [result, setResult] = useState<Result>({ value: "", status: "", message: "" });
  const [revision, setRevision] = useState(0);
  const valid = field === "email" ? /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)
    : validHandle(value);
  const retry = useCallback(() => {
    setResult({ value: "", status: "", message: "" });
    setRevision(current => current + 1);
  }, []);

  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    let deadline: number | undefined;
    const timer = window.setTimeout(async () => {
      deadline = window.setTimeout(() => {
        setResult({ value, status: "error", message: "Máy chủ phản hồi chậm. Hãy thử lại." });
        controller.abort();
      }, 8000);
      try {
        const response = await api<{ available: boolean }>("/auth/check", {
          method: "POST", body: JSON.stringify({ [field]: value }), signal: controller.signal,
        });
        if (typeof response.available !== "boolean") throw new Error("Máy chủ trả kết quả kiểm tra không hợp lệ.");
        if (!controller.signal.aborted) setResult({ value, status: response.available ? "free" : "taken", message: "" });
      } catch (cause) {
        if (controller.signal.aborted) return;
        const status = cause instanceof ApiError && cause.status === 400 ? "invalid" : "error";
        const oldBackend = cause instanceof ApiError && [401, 404, 405].includes(cause.status);
        const message = oldBackend ? "Máy chủ đang chạy chưa hỗ trợ kiểm tra tài khoản. Hãy khởi động lại backend Folia."
          : cause instanceof Error ? cause.message : "Chưa kiểm tra được. Hãy thử lại.";
        setResult({ value, status, message });
      } finally {
        window.clearTimeout(deadline);
      }
    }, 350);
    return () => {
      window.clearTimeout(timer);
      window.clearTimeout(deadline);
      controller.abort();
    };
  }, [field, value, valid, revision]);

  let status: Status = "";
  if (value) status = valid ? result.value === value ? result.status : "checking" : "invalid";
  return { status, message: result.value === value ? result.message : "", retry };
}
