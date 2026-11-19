import { useEffect, useState } from "react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";

type ModelStatus = {
  unavailable: string | null;
  error: string | null;
  progress: { completed: number; total: number } | null;
  report: {
    finishedAt: string;
    model: string;
    providerCalls: number;
    error: string | null;
    cases: {
      id: string;
      title: string;
      notes: string[];
      paragraph: string;
      checks: { label: string; expected: string; passed: boolean }[];
      passed: boolean;
    }[];
  } | null;
};

const endpoint = "/admin/evaluations/calendar-model";

export function CalendarModelEvaluation() {
  const { data, loading, error, refresh } = useAdminData<ModelStatus>(endpoint);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const running = !!data?.progress;
  const report = data?.report;

  useEffect(() => {
    if (!running || loading) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [running, loading, refresh]);

  async function start() {
    setStarting(true);
    setStartError("");
    try {
      await post(endpoint);
    } catch (cause) {
      setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt đánh giá.");
    } finally {
      refresh();
      setStarting(false);
    }
  }

  return <div className="admin-editorial-model">
    <div className="admin-eval-detail-header">
      <h3>Đánh giá ghi nhớ bằng model</h3>
      <button type="button" className="button button-secondary"
        disabled={loading || starting || running || !!data?.unavailable || !!error}
        onClick={() => void start()}>Chạy đánh giá với model</button>
    </div>
    <p className="role-context">Bé Gạo viết hai bản thảo mẫu. Hệ thống đối chiếu đoạn mở bài với ghi nhớ đã lưu và sau khi xóa. Tối đa 4 lượt gọi.</p>
    <div role="status">
      {data?.progress && <p className="role-context">Đã kiểm {data.progress.completed}/{data.progress.total} bản thảo…</p>}
      {data?.unavailable && <p className="role-context">{data.unavailable}</p>}
      {data && !running && !report && !data.unavailable && <p className="role-context">Chưa có lượt đánh giá bằng model.</p>}
    </div>
    {(startError || error || data?.error) && <p className="error-inline" role="alert">{startError || error || data?.error}</p>}
    {error && <button type="button" className="button button-secondary" disabled={loading}
      onClick={refresh}>Tải lại trạng thái</button>}
    {report && <>
      <p className="role-context">
        {running ? "Lượt trước" : "Lượt gần nhất"} · {report.model} · {new Date(report.finishedAt).toLocaleString("vi-VN")} · {report.providerCalls} lượt gọi
      </p>
      {report.error && <p className="error-inline" role="alert">{report.error}</p>}
      <p><strong>Ca đạt</strong> · {report.cases.filter((item) => item.passed).length}/2</p>
      {report.cases.map((item) => <details key={item.id} className="admin-editorial-case">
        <summary><span className="admin-editorial-title">{item.title}
          <span className={item.passed ? "admin-pass" : "admin-fail"}>{item.passed ? "Đạt" : "Trượt"}</span>
        </span></summary>
        <p><strong>Ghi nhớ gửi cho Bé Gạo</strong></p>
        {item.notes.length ? <ul>{item.notes.map((note) => <li key={note}>{note}</li>)}</ul> : <p>Không có ghi nhớ.</p>}
        <p><strong>Đoạn mở bài thực tế</strong></p>
        <blockquote>{item.paragraph}</blockquote>
        <ul>{item.checks.map((check) => <li key={check.label}>
          <strong>{check.label}</strong> · <span className={check.passed ? "admin-pass" : "admin-fail"}>{check.passed ? "Đạt" : "Trượt"}</span>
          <div>{check.expected}</div>
        </li>)}</ul>
      </details>)}
    </>}
  </div>;
}
