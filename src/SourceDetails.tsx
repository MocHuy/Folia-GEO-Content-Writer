import { AlertTriangle, Copy, ExternalLink, Flag, Layers } from "lucide-react";
import type { Source } from "./types";
import { timeLabel } from "./components";
import type { ReactNode } from "react";

function SourceContent({ content }: { content: string }) {
  const lines = content.split("\n");
  const blocks: ReactNode[] = [];
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    if (/^#{1,6}\s*$/.test(line) || /^[\s|:-]+$/.test(line)) continue;
    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      blocks.push(<h5 key={index}>{heading[2]}</h5>);
    } else if (/^[•*-]\s+/.test(line)) {
      const items = [line.replace(/^[•*-]\s+/, "")];
      const key = index;
      while (index + 1 < lines.length && /^[•*-]\s+/.test(lines[index + 1])) {
        items.push(lines[++index].replace(/^[•*-]\s+/, ""));
      }
      blocks.push(
        <ul key={key}>
          {items.map((item, at) => (
            <li key={at}>{item}</li>
          ))}
        </ul>,
      );
    } else if (
      line.includes(" | ") &&
      index + 1 < lines.length &&
      lines[index + 1].includes(" | ")
    ) {
      const rows = [line];
      const key = index;
      while (index + 1 < lines.length && lines[index + 1].includes(" | "))
        rows.push(lines[++index]);
      blocks.push(
        <div key={key} style={{ overflowX: "auto" }}>
          <table>
            <tbody>
              {rows.map((row, at) => (
                <tr key={at}>
                  {row.split(" | ").map((cell, column) => (
                    <td key={column}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
    } else if (line.trim()) {
      blocks.push(
        <p
          key={index}
          style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
        >
          {line}
        </p>,
      );
    }
  }
  return <div className="source-reading-content">{blocks}</div>;
}

function getTierInfo(tier?: string | null, origin?: string) {
  if (origin === "brand-profile") return {
    code: "Nội bộ", label: "Hồ sơ thương hiệu",
    desc: "Thông tin thương hiệu cung cấp để cá nhân hóa bài viết; không phải bằng chứng độc lập.",
    badgeClass: "tier-badge tier-c",
  };
  if (origin === "self-authored-fixture") {
    return {
      code: "Mẫu",
      label: "Tài liệu mẫu",
      desc: "Dữ liệu biên soạn nội bộ cho demo, chưa phải nguồn web thực tế",
      badgeClass: "tier-badge tier-fixture",
    };
  }
  switch (tier) {
    case "A":
      return {
        code: "Tier A",
        label: "Tier A: Nguồn chính thức, có thẩm quyền",
        desc: "Cơ quan chính phủ, tổ chức quốc tế hoặc nguồn chính thức thẩm định",
        badgeClass: "tier-badge tier-a",
      };
    case "B":
      return {
        code: "Tier B",
        label: "Tier B: Báo chí uy tín, chuyên môn",
        desc: "Báo chí chính thống, ấn phẩm kỹ thuật, hiệp hội ngành nghề",
        badgeClass: "tier-badge tier-b",
      };
    case "C":
      return {
        code: "Tier C",
        label: "Tier C: Tổng hợp, cộng đồng",
        desc: "Wikis, blog cá nhân, diễn đàn và nội dung người dùng tạo",
        badgeClass: "tier-badge tier-c",
      };
    default:
      return {
        code: "Tier C",
        label: "Tier C: Mặc định",
        desc: "Domain được cho phép nhưng chưa gán tier cụ thể, áp dụng mức bảo vệ Tier C",
        badgeClass: "tier-badge tier-c",
      };
  }
}

export default function SourceDetails({ source, hideTitle = false, onDeleteSnapshot }: { source: Source; hideTitle?: boolean; onDeleteSnapshot?: (snapshotId: string, version: number) => void }) {
  const external =
    source.originalUrl && /^https?:\/\//i.test(source.originalUrl);
  const tierInfo = getTierInfo(source.trustTier, source.origin);
  const hasRedirect =
    source.requestedUrl &&
    source.finalUrl &&
    source.requestedUrl !== source.finalUrl;

  return (
    <div className="source-details">
      <div className="source-detail-heading">
        <div className="source-badge-row">
          {source.collection && <span className="source-collection">{source.collection}</span>}
          <span className={tierInfo.badgeClass} title={tierInfo.desc}>
            {tierInfo.code}
          </span>
          {source.duplicateOf && (
            <span
              className="source-duplicate-tag"
              title={`Trùng lặp nội dung với ${source.duplicateOf}`}
            >
              Trùng lặp
            </span>
          )}
        </div>
        {!hideTitle && <h3>{source.title}</h3>}
      </div>

      <div className="source-origin">
        <span>{source.origin === "self-authored-fixture"
          ? "Tài liệu mẫu tự biên soạn"
          : source.origin === "brand-profile" ? "Hồ sơ thương hiệu đang hoạt động"
          : source.domain || "Nguồn nội bộ"}</span>
        {external && (
          <a href={source.originalUrl!} target="_blank" rel="noreferrer">
            Mở trang gốc <ExternalLink size={12} aria-hidden="true" />
          </a>
        )}
      </div>

      {source.duplicateOf && (
        <div className="source-duplicate-notice" role="note">
          <Copy size={16} />
          <div>
            <strong>Tài liệu trùng lặp nội dung</strong>
            <p>
              Nội dung giống với nguồn gốc <code>{source.duplicateOf}</code>.
              Bản lưu này được giữ lại để theo dõi xuất xứ nhưng được loại khỏi
              ngữ cảnh truy xuất (retrieval) của bài viết để tránh lặp bằng
              chứng.
            </p>
          </div>
        </div>
      )}

      {source.security?.suspicious && (
        <div className="source-security-note">
          <Flag size={16} />
          <span>
            Có đoạn mang dấu hiệu chỉ dẫn. Các đoạn bị phát hiện được loại khỏi
            ngữ cảnh agent.
          </span>
        </div>
      )}

      {source.extraction?.lossWarnings &&
        source.extraction.lossWarnings.length > 0 && (
          <div className="source-loss-note" role="alert">
            <AlertTriangle size={16} />
            <div>
              <strong>Cảnh báo chất lượng bóc tách:</strong>
              <ul>
                {source.extraction.lossWarnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </div>
          </div>
        )}

      <div className="source-detail-body">
        <div className="source-content-header">
          <h4>Nội dung tài liệu đã lưu</h4>
          <span className="source-char-count">
            {source.content.length.toLocaleString()} ký tự
          </span>
        </div>
        <SourceContent content={source.content} />
        <details className="source-technical">
          <summary>Xem văn bản trích xuất để đối chiếu</summary>
          <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {source.content}
          </pre>
        </details>
      </div>

      {!!source.chunks?.length && (
        <details className="source-technical">
          <summary>
            Các đoạn được chia để truy xuất ({source.chunks.length}{" "}
            đoạn)
          </summary>
          <ul>
            {source.chunks.map((chunk, index) => (
              <li key={chunk.id || index}>
                <p style={{ whiteSpace: "pre-wrap" }}>{chunk.quote}</p>
              </li>
            ))}
          </ul>
        </details>
      )}

      <details className="source-technical" open={hideTitle ? undefined : true}>
          <summary>Thông tin nguồn, phiên bản và bóc tách</summary>
        <dl className="source-metadata">
          <div>
            <dt>Xuất xứ</dt>
            <dd>
              {source.origin === "self-authored-fixture"
                ? "Tài liệu mẫu tự biên soạn"
                : source.origin === "web" ? "Trang web" : source.origin || "Nguồn nội bộ"}
            </dd>
          </div>
          <div>
            <dt>Độ tin cậy</dt>
            <dd>
              <strong className={tierInfo.badgeClass}>{tierInfo.code}</strong>{" "}
              {tierInfo.desc}
            </dd>
          </div>
          <div>
            <dt>URL gốc</dt>
            <dd>
              {external ? (
                <a href={source.originalUrl!} target="_blank" rel="noreferrer">
                  {source.originalUrl}
                  <ExternalLink size={12} />
                </a>
              ) : (
                "Chưa có URL gốc"
              )}
            </dd>
          </div>
          {hasRedirect && (
            <div>
              <dt>Chuyển hướng</dt>
              <dd className="redirect-note">
                <span>Yêu cầu: {source.requestedUrl}</span>
                <br />
                <span>Đích: {source.finalUrl}</span>
              </dd>
            </div>
          )}
          <div>
            <dt>Mã nguồn</dt>
            <dd>
              <code>{source.id}</code>
            </dd>
          </div>
          {source.fetchedAt && (
            <div>
              <dt>Thu thập lúc</dt>
              <dd>{timeLabel(source.fetchedAt)}</dd>
            </div>
          )}
          {source.publishedAt && (
            <div>
              <dt>Ngày đăng</dt>
              <dd>{source.publishedAt}</dd>
            </div>
          )}
          <div>
            <dt>Mã bản lưu</dt>
            <dd className="snapshot-value" title={source.snapshotId}>
              <code>{source.snapshotId || "Chưa có snapshot"}</code>
            </dd>
          </div>
          {source.contentHash && (
            <div>
              <dt>Hash nội dung</dt>
              <dd className="snapshot-value" title={source.contentHash}>
                <code>{source.contentHash}</code>
              </dd>
            </div>
          )}
          {source.snapshotCount !== undefined && (
            <div>
              <dt>Số bản lưu</dt>
              <dd>{source.snapshotCount} phiên bản snapshot</dd>
            </div>
          )}
          {source.duplicateOf && (
            <div>
              <dt>Nguồn gốc</dt>
              <dd>
                <code>{source.duplicateOf}</code> (Loại khỏi truy xuất)
              </dd>
            </div>
          )}
          {(source.license || source.usageBasis) && (
            <div>
              <dt>Căn cứ sử dụng</dt>
              <dd>{source.license || source.usageBasis}</dd>
            </div>
          )}

          {source.extraction && (
            <>
              <div>
                <dt>Bóc tách</dt>
                <dd>
                  {source.extraction.usedMainContent
                    ? "Vùng bài viết chính (<article>/<main>)"
                    : "Văn bản đã lọc từ phần thân trang"}
                  {source.extraction.textRatio !== undefined && (
                    <span>
                      {" "}
                      · Tỷ lệ chữ:{" "}
                      {(source.extraction.textRatio * 100).toFixed(1)}%
                    </span>
                  )}
                </dd>
              </div>
              <div>
                <dt>Phạm vi lưu</dt>
                <dd>
                  {source.textScope ||
                    source.extraction.textScope ||
                    "Chưa xác định"}
                  {source.extraction.status &&
                    ` · ${source.extraction.status === "incomplete" ? "Chưa đầy đủ" : "Đã trích xuất"}`}
                  {source.extraction.charset &&
                    ` · ${source.extraction.charset}`}
                </dd>
              </div>
            </>
          )}

          {source.rawHtml && (
            <div>
              <dt>
                {source.rawHtml.kind === "http-response-body"
                  ? "Nội dung phản hồi HTTP"
                  : "Bản lưu nguồn"}
              </dt>
              <dd>
                <code>
                  {(source.rawHtml.sha256 || source.rawHtml.hash || "").slice(
                    0,
                    16,
                  )}
                  …
                </code>{" "}
                (
                {(
                  (source.rawHtml.byteSize ?? source.rawHtml.bytes ?? 0) / 1024
                ).toFixed(1)}{" "}
                KB)
                <small className="field-hint">
                  {" "}
                  {source.rawHtml.storage === "postgresql"
                    ? "Lưu trong PostgreSQL."
                    : "Lưu bằng tệp riêng."}
                </small>
              </dd>
            </div>
          )}

          {source.fetchStats && (
            <div>
              <dt>Thu thập</dt>
              <dd>
                {source.fetchStats.attemptCount} lần thử · Kết quả:{" "}
                <code>{source.fetchStats.lastOutcome}</code>
              </dd>
            </div>
          )}
        </dl>

        {source.versions && source.versions.length > 0 && (
          <div className="source-version-history">
            <h5>
              <Layers size={14} /> Lịch sử phiên bản snapshot (
              {source.versions.length})
            </h5>
            <table className="version-table">
              <thead>
                <tr>
                  <th>Phiên bản</th>
                  <th>Mã bản lưu</th>
                  <th>Thời điểm</th>
                  {onDeleteSnapshot && <th>Thao tác</th>}
                </tr>
              </thead>
              <tbody>
                {source.versions.map((ver) => (
                  <tr
                    key={ver.snapshotId}
                    className={
                      ver.snapshotId === source.snapshotId ? "current" : ""
                    }
                  >
                    <td>
                      v{ver.version}{" "}
                      {ver.snapshotId === source.snapshotId ? "(hiện tại)" : ""}
                    </td>
                    <td>
                      <code>{ver.snapshotId}</code>
                    </td>
                    <td>{timeLabel(ver.capturedAt)}</td>
                    {onDeleteSnapshot && <td><button type="button" className="text-link" disabled={ver.snapshotId === source.snapshotId}
                      title={ver.snapshotId === source.snapshotId ? "Phiên bản hiện tại; dùng Xóa tài liệu để gỡ nguồn" : "Xóa phiên bản khỏi lịch sử kho"}
                      onClick={() => onDeleteSnapshot(ver.snapshotId, ver.version)}>Xóa phiên bản</button></td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </details>

      {source.origin === "self-authored-fixture" && (
        <p className="source-footnote">
          Dữ liệu minh họa của workspace; chưa phải nguồn thu thập và xác minh
          từ web.
        </p>
      )}
    </div>
  );
}
