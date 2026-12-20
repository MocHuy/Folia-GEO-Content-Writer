import { useEffect, useState } from "react";
import { post } from "../../api";
import { useAdminData } from "./useAdminData";

export type EditorialEvaluationStatus = {
  unavailable: string | null;
  progress: { completed: number; total: number; caseId?: string } | null;
  error: string | null;
  report: {
    runId: string;
    rubricVersion?: string;
    finishedAt: string;
    model: string;
    providerCalls: number;
    labelStatus: string | null;
    error: string | null;
    total: number;
    agreement: { matched: number; total: number };
    detected: { matched: number; total: number };
    localizedDetection?: { matched: number; total: number };
    cases: { checks?: unknown[] }[];
  } | null;
};

export const editorialEvaluationEndpoint = "/admin/evaluations/editorial-model";

export function EditorialModelEvaluation({ onRunChange }: { onRunChange: () => void }) {
  const { data, loading, error, refresh } = useAdminData<EditorialEvaluationStatus>(editorialEvaluationEndpoint);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState("");
  const running = !!data?.progress;
  const report = data?.report;
  const runId = report?.runId;

  useEffect(() => {
    if (runId) onRunChange();
  }, [onRunChange, runId]);

  useEffect(() => {
    if (!running || loading) return;
    const timer = window.setTimeout(refresh, 1500);
    return () => window.clearTimeout(timer);
  }, [running, loading, refresh]);

  async function start() {
    setStarting(true);
    setStartError("");
    try {
      await post(editorialEvaluationEndpoint);
      onRunChange();
    } catch (cause) {
      setStartError(cause instanceof Error ? cause.message : "Chưa bắt đầu được lượt đánh giá.");
    } finally {
      refresh();
      setStarting(false);
    }
  }

  return <div className="editorial-suite-content">
    <button type="button" className="button button-secondary" disabled={loading || starting || running || !!error || !!data?.unavailable}
      onClick={() => void start()}>Chấm cả bộ với Bé Cám</button>
    <div role="status">
      {data?.progress && <p>{data.progress.caseId ? "Đang chấm riêng một bài." :
        "Đã chấm " + data.progress.completed + "/" + data.progress.total + " bài."}</p>}
      {data?.unavailable && <p>{data.unavailable}</p>}
      {data && !running && !report && !data.unavailable && <p>Chưa chấm cả bộ bằng model.</p>}
    </div>
    {(startError || error || data?.error) && <p className="error-inline" role="alert">{startError || error || data?.error}</p>}
    {report && <>
      <p className="editorial-reader-meta">{running ? "Lượt trước" : "Lượt gần nhất"}: {report.model}, {
        new Date(report.finishedAt).toLocaleString("vi-VN")}, {report.providerCalls} lượt gọi</p>
      {report.error && <p className="error-inline" role="alert">{report.error} Đã chấm {
        report.cases.filter((item) => item.checks).length}/{report.total} bài.</p>}
      {report.labelStatus === "proposed-for-team-review" && <p>Nhãn đối chiếu đang chờ nhóm duyệt.</p>}
      <dl>
        <div><dt>Tiêu chí đồng thuận</dt><dd>{report.agreement.matched}/{report.agreement.total || "Chưa có"}</dd></div>
        <div><dt>Lỗi model chỉ đúng vị trí</dt><dd>{report.detected.matched}/{report.detected.total || "Chưa có"}</dd></div>
        {report.localizedDetection && <div><dt>Lỗi luật và model chỉ đúng vị trí</dt>
          <dd>{report.localizedDetection.matched}/{report.localizedDetection.total || "Chưa có"}</dd></div>}
      </dl>
    </>}
  </div>;
}
