import { useEffect, useState } from "react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";

type Check = {
  ruleId: string;
  passed: boolean;
  location: string;
  message: string;
  suggestion: string;
  expectedPassed: boolean;
  expectedLocation: string | null;
};

type ModelCase = {
  id: string;
  title: string;
  verdict?: "pass" | "revise";
  expectedVerdict?: "pass" | "revise";
  score?: number;
  checks?: Check[];
};

type EvaluationStatus = {
  unavailable: string | null;
  progress: { completed: number; total: number } | null;
  error: string | null;
  report: {
    runId: string;
    finishedAt: string;
    model: string;
    providerCalls: number;
    labelStatus: string | null;
    error: string | null;
    total: number;
    agreement: { matched: number; total: number };
    detected: { matched: number; total: number };
    cases: ModelCase[];
  } | null;
};

const endpoint = "/admin/evaluations/editorial-model";
const verdictLabel = (value: "pass" | "revise" | undefined) => value === "pass" ? "Đạt" : "Cần sửa";
const checkLabel = (passed: boolean) => passed ? "Đạt" : "Không đạt";

export function EditorialModelEvaluation() {
  const { data, loading, error, refresh } = useAdminData<EvaluationStatus>(endpoint);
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
      <h3>Đánh giá bằng model</h3>
      <button type="button" className="button button-secondary" disabled={loading || starting || running || !!data?.unavailable}
        onClick={() => void start()}>Chạy đánh giá với Bé Cám</button>
    </div>
    <div role="status">
      {data?.progress && <p className="role-context">Bé Cám đã chấm {data.progress.completed}/{data.progress.total} bài…</p>}
      {data?.unavailable && <p className="role-context">{data.unavailable}</p>}
      {data && !running && !report && !data.unavailable && <p className="role-context">Chưa có lượt đánh giá bằng model.</p>}
    </div>
    {(startError || error || data?.error) && <p className="error-inline" role="alert">{startError || error || data?.error}</p>}
    {report && <div key={report.runId}>
      <p className="role-context">{running ? "Lượt trước" : "Lượt gần nhất"} · {report.model} · {new Date(report.finishedAt).toLocaleString("vi-VN")} · {report.providerCalls} lượt gọi</p>
      {report.error && <p className="error-inline" role="alert">{report.error} Đã chấm {report.cases.filter((item) => item.checks).length}/{report.total} bài.</p>}
      {report.labelStatus === "proposed-for-team-review" && <p className="role-context">Nhãn đối chiếu đang chờ nhóm duyệt.</p>}
      <p><strong>Tiêu chí đồng thuận</strong> · {report.agreement.matched}/{report.agreement.total || "—"}</p>
      <p><strong>Lỗi cần đọc hiểu bắt đúng vị trí</strong> · {report.detected.matched}/{report.detected.total || "—"}</p>
      {report.cases.map((item) => <details key={item.id} className="admin-editorial-case">
        <summary>{item.title} · {item.checks ? `${item.score}/100 · ${verdictLabel(item.verdict)}` : "Chưa chấm xong"}</summary>
        {item.checks && <>
          <p><strong>Kết luận dự kiến</strong> · {verdictLabel(item.expectedVerdict)}</p>
          <ul>{item.checks.map((check) => <li key={check.ruleId}>
            <strong>{check.ruleId}</strong> · {check.passed === check.expectedPassed &&
              (check.passed || !check.expectedLocation || check.location === check.expectedLocation) ? "Khớp" : "Lệch kỳ vọng"}
            <div>Dự kiến: {checkLabel(check.expectedPassed)}{check.expectedLocation && ` · ${check.expectedLocation}`}</div>
            <div>Bé Cám: {checkLabel(check.passed)}{!check.passed && ` · ${check.location}`}</div>
            <div>{check.message}</div>
            {check.suggestion && <div>{check.suggestion}</div>}
          </li>)}</ul>
        </>}
      </details>)}
    </div>}
  </div>;
}
