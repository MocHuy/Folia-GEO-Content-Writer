import { useState } from "react";
import { ArrowUpRight, Loader2, Play } from "lucide-react";
import { Empty, PageHeading, dateLabel, timeLabel } from "../components";
import type { Measurement } from "../types";
import { post } from "../api";

export default function Visibility({
  measurements,
  refresh,
  notify,
  openArticle,
}: {
  measurements: Measurement[];
  refresh: () => Promise<void>;
  notify: (message: string) => void;
  openArticle: (id: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const measurement =
    measurements.find((item) => item.id === selected) || measurements[0];
  const matches = measurement?.rows.filter((row) => row.after > 0).length || 0;
  async function run() {
    setBusy(true);
    setError("");
    try {
      const result = await post<Measurement>("/visibility");
      await refresh();
      setSelected(result.id);
      notify("Đã lưu kết quả so khớp từ khóa.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading title="Thử nghiệm từ khóa" />
      <div className="experiment-note">
        <div>
          <strong>So khớp từ khóa · Không đo AI visibility</strong>
          <p>
            Phép thử tất định so khớp từ khóa trên các bài viết thật trong workspace của bạn với 8 câu hỏi mẫu.
            Công cụ không gọi model LLM hay answer engine, không đo lượt AI nhắc thương hiệu, trích dẫn hay hiệu quả GEO thực tế.
          </p>
        </div>
        <button className="button button-primary" disabled={busy} onClick={run}>
          {busy ? <Loader2 size={16} className="spin" /> : <Play size={16} />}
          Chạy thử
        </button>
      </div>
      {error && (
        <p className="error-inline" role="alert">
          {error}
        </p>
      )}
      {measurement ? (
        <>
          <div className="measurement-selector">
            <p>
              <strong>
                {matches}/{measurement.rows.length} truy vấn có bài khớp
              </strong>
              <br />
              {measurement.publishedCount} bài trong lần thử này
            </p>
            <label>
              Lịch sử
              <select
                value={measurement.id}
                onChange={(event) => setSelected(event.target.value)}
              >
                {measurements.map((item) => (
                  <option key={item.id} value={item.id}>
                    {dateLabel(item.at)} · {timeLabel(item.at)} ·{" "}
                    {item.id.slice(0, 6)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="experiment-results">
            {measurement.rows.map((row) => (
              <div className="experiment-row" key={row.id}>
                <span>{row.prompt}</span>
                <span>
                  {row.after > 0 ? "Có bài khớp" : "Chưa có bài khớp"}
                </span>
                <div>
                  {row.citations.map((id, index) => (
                    <button
                      className="text-link"
                      key={id}
                      onClick={() => openArticle(id)}
                    >
                      Xem bài{row.citations.length > 1 ? ` ${index + 1}` : ""}
                      <ArrowUpRight size={14} />
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <details className="experiment-method">
            <summary>Cách tính và giới hạn</summary>
            <p>
              Mỗi truy vấn được so với từ khóa của bài đã đăng local. Tỷ lệ từ
              khớp từ 70% trở lên được tính là có bài phù hợp. Không đọc câu trả
              lời từ model hoặc đo chất lượng nội dung bài.
            </p>
            <p>
              Dữ liệu lưu cũ dùng baseline bằng 0 và nhân kết quả khớp với hệ số
              3. Giao diện chỉ hiển thị số truy vấn có bài khớp, không coi hệ số
              này là ba lần đo độc lập. Lịch sử cũ được giữ nguyên.
            </p>
          </details>
        </>
      ) : (
        <Empty title="Chưa có kết quả thử nghiệm">
          Duyệt một bài để đăng thử nghiệm, rồi chọn “Chạy thử”.
        </Empty>
      )}
    </>
  );
}
