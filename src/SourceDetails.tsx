import { ExternalLink, Flag } from "lucide-react";
import type { Source } from "./types";
import { timeLabel } from "./components";

export default function SourceDetails({ source }: { source: Source }) {
  const external =
    source.originalUrl && /^https?:\/\//i.test(source.originalUrl);
  return (
    <div className="source-details">
      <div className="source-detail-heading">
        <span className="source-collection">{source.collection}</span>
        <h3>{source.title}</h3>
      </div>
      <p className="source-origin">
        {source.origin === "self-authored-fixture"
          ? "Tài liệu mẫu tự biên soạn"
          : source.domain}
        {external && (
          <>
            {" "}
            ·{" "}
            <a href={source.originalUrl!} target="_blank" rel="noreferrer">
              Mở trang gốc <ExternalLink size={12} />
            </a>
          </>
        )}
      </p>
      {source.security?.suspicious && (
        <div className="source-security-note">
          <Flag size={16} />
          <span>
            Có đoạn mang dấu hiệu chỉ dẫn. Các đoạn bị phát hiện được loại khỏi
            ngữ cảnh agent.
          </span>
        </div>
      )}
      <div className="source-detail-body">
        <h4>Nội dung tài liệu đã lưu</h4>
        <p>{source.content}</p>
      </div>
      <details className="source-technical">
        <summary>Thông tin nguồn và phiên bản</summary>
        <dl className="source-metadata">
          <div>
            <dt>Xuất xứ</dt>
            <dd>
              {source.origin === "self-authored-fixture"
                ? "Tài liệu mẫu tự biên soạn"
                : source.origin}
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
          <div>
            <dt>Mã nguồn</dt>
            <dd>{source.id}</dd>
          </div>
          {source.fetchedAt && <div><dt>Thu thập lúc</dt><dd>{timeLabel(source.fetchedAt)}</dd></div>}
          {source.publishedAt && <div><dt>Ngày đăng do trang khai báo</dt><dd>{source.publishedAt}</dd></div>}
          <div>
            <dt>Mã bản lưu</dt>
            <dd className="snapshot-value" title={source.snapshotId}>
              {source.snapshotId || "Chưa có snapshot"}
            </dd>
          </div>
          {(source.license || source.usageBasis) && (
            <div>
              <dt>Căn cứ sử dụng</dt>
              <dd>{source.license || source.usageBasis}</dd>
            </div>
          )}
        </dl>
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
