import { useState } from "react";
import type { Article } from "../../types";

const groups = {
  seo: "SEO",
  geo: "GEO",
  brand: "Thương hiệu",
  compliance: "Tuân thủ",
};

export default function EditorPanel({
  article,
  onLocate,
  onRun,
  onValidate,
  busy,
  canRun,
  canValidate = false,
}: {
  article: Article;
  onLocate: (location: string) => void;
  onRun: () => void;
  onValidate: () => void;
  busy: boolean;
  canRun: boolean;
  canValidate?: boolean;
}) {
  const [onlyIssues, setOnlyIssues] = useState(true);
  const [group, setGroup] = useState("all");
  const report = article.editorReview;
  const validation = article.writerValidation;
  const stale = !!report && report.contentHash !== article.contentHash;
  const items =
    report?.items.filter(
      (item) =>
        (!onlyIssues || !item.passed) &&
        (group === "all" || item.group === group),
    ) || [];
  return (
    <div className="writer-panel">
      <div className="writer-review-toolbar">
        <span>
          {report
            ? `${report.score}/100 · ${report.verdict === "pass" ? "Đạt" : "Cần sửa"}`
            : "Chưa có đánh giá Editor"}
        </span>
        {(canRun || canValidate) && (
          <div className="article-toolbar-actions">
            <button
              className="button button-secondary"
              disabled={busy || !canValidate}
              onClick={onValidate}
            >
              Kiểm tra quy tắc
            </button>
            <button
              className="button button-secondary"
              disabled={busy || !canRun}
              onClick={onRun}
            >
              Chấm toàn bài
            </button>
          </div>
        )}
      </div>
      {report?.method === "fixture" && (
        <p className="capability-note">Báo cáo mẫu, chưa được LLM đánh giá.</p>
      )}
      {article.engine === "ai" && !article.outline && (
        <p className="capability-note">
          Bài dùng cấu trúc cũ. Chạy lại Writer để có metadata, prompt mapping
          và citation theo contract N4.
        </p>
      )}
      {stale && (
        <p role="alert" className="warning-banner">
          Báo cáo thuộc phiên bản cũ. Cần chấm lại.
        </p>
      )}
      {!!article.writerMissingInfo?.length && (
        <details open>
          <summary>
            Thông tin cần bổ sung ({article.writerMissingInfo.length})
          </summary>
          <ul>
            {article.writerMissingInfo.map((item, index) => (
              <li key={index}>{item}</li>
            ))}
          </ul>
        </details>
      )}
      {report && (
        <>
          <div className="writer-review-toolbar">
            <label>
              <input
                type="checkbox"
                checked={onlyIssues}
                onChange={(event) => setOnlyIssues(event.target.checked)}
              />{" "}
              Chỉ mục chưa đạt
            </label>
            <label>
              Nhóm{" "}
              <select
                value={group}
                onChange={(event) => setGroup(event.target.value)}
              >
                <option value="all">Tất cả</option>
                {Object.entries(groups).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <dl className="writer-group-scores">
            {Object.entries(groups).map(([key, label]) => {
              const rows = report.items.filter((item) => item.group === key);
              return (
                <div key={key}>
                  <dt>{label}</dt>
                  <dd>
                    {rows.filter((item) => item.passed).length}/{rows.length}{" "}
                    mục đạt
                  </dd>
                </div>
              );
            })}
          </dl>
          {items.map((item) => (
            <section className="writer-finding" key={item.rule_id}>
              <div className="writer-rule-label">
                {groups[item.group]} ·{" "}
                {item.method === "rule" ? "Quy tắc" : "LLM"} ·{" "}
                {item.passed ? "Đạt" : "Cần sửa"}
              </div>
              <strong>{item.rule_id}</strong>
              <p>{item.message}</p>
              {item.suggestion && <p>{item.suggestion}</p>}
              <button
                className="text-link"
                disabled={stale}
                onClick={() => onLocate(item.location)}
              >
                Tới vị trí trong bài
              </button>
            </section>
          ))}
          {!items.length && <p>Không có mục phù hợp bộ lọc.</p>}
        </>
      )}
      {validation && (
        <details open={!report}>
          <summary>
            Quy tắc GEO và thương hiệu ({validation.issues.length} finding)
          </summary>
          {validation.issues.map((issue, index) => (
            <div className="writer-finding" key={`${issue.rule_id}-${index}`}>
              <small>
                {issue.severity === "error" ? "Bắt buộc sửa" : "Cảnh báo"} ·{" "}
                {issue.rule_id}
              </small>
              <p>{issue.message}</p>
              <p>{issue.suggestion}</p>
              <button
                className="text-link"
                onClick={() => onLocate(issue.location)}
              >
                Tới vị trí
              </button>
            </div>
          ))}
        </details>
      )}
      {validation && (
        <details>
          <summary>
            Trùng lặp 8-gram: {(validation.similarity.ratio * 100).toFixed(2)}%
            / 5%
          </summary>
          {!validation.similarity.complete && <p>Chưa đủ dữ liệu so sánh.</p>}
          {validation.similarity.matches.map((match, index) => (
            <div className="writer-finding" key={index}>
              <small>
                {match.kind === "source" ? "Nguồn" : "Bài liên quan"}:{" "}
                {match.id}
              </small>
              <p>{match.text}</p>
              <button
                className="text-link"
                onClick={() => onLocate(match.location)}
              >
                Tới đoạn trùng
              </button>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}
