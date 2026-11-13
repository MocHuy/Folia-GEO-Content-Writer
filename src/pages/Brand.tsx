import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Globe, Loader2, Save, Sparkles } from "lucide-react";
import type { Brand as BrandType } from "../types";
import { api } from "../api";
import WordPressConnection from "../features/wordpress/WordPressConnection";

export default function Brand({
  brand,
  refresh,
  notify,
  onDirtyChange,
  readOnly = false,
  showConnection = false,
}: {
  brand: BrandType;
  refresh: () => Promise<void>;
  notify: (message: string) => void;
  onDirtyChange: (dirty: boolean) => void;
  readOnly?: boolean;
  showConnection?: boolean;
}) {
  const [activeTab, setActiveTab] = useState<"profile" | "integrations">(
    showConnection ? "integrations" : "profile",
  );
  const [form, setForm] = useState(brand);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const savedSnapshot = useRef(JSON.stringify(brand));
  const dirty = JSON.stringify(form) !== savedSnapshot.current;

  useEffect(() => {
    if (showConnection) {
      setActiveTab("integrations");
    }
  }, [showConnection]);

  useEffect(() => {
    if (!dirty) {
      setForm(brand);
      savedSnapshot.current = JSON.stringify(brand);
    }
  }, [brand]);

  useEffect(() => {
    onDirtyChange(dirty);
    return () => onDirtyChange(false);
  }, [dirty, onDirtyChange]);

  const field = (key: keyof BrandType, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  async function save(event: FormEvent) {
    event.preventDefault();
    if (readOnly) return;
    setBusy(true);
    setError("");
    try {
      await api("/brand", { method: "PUT", body: JSON.stringify(form) });
      savedSnapshot.current = JSON.stringify(form);
      onDirtyChange(false);
      await refresh();
      notify("Đã lưu hồ sơ thương hiệu trên máy.");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {/* Top Tab Switcher separating Brand Profile from Technical Integrations */}
      <div className="brand-tabs-toolbar" role="tablist" aria-label="Phân mục thương hiệu và kết nối">
        <button
          role="tab"
          aria-selected={activeTab === "profile"}
          className={`brand-tab-btn ${activeTab === "profile" ? "active" : ""}`}
          onClick={() => setActiveTab("profile")}
        >
          <Sparkles size={15} />
          Thương hiệu
        </button>
        <button
          role="tab"
          aria-selected={activeTab === "integrations"}
          className={`brand-tab-btn ${activeTab === "integrations" ? "active" : ""}`}
          onClick={() => setActiveTab("integrations")}
        >
          <Globe size={15} />
          Kết nối WordPress
        </button>
      </div>

      {activeTab === "profile" && (
        <>
          <div>
            <form className="brand-form" onSubmit={save}>
              {/* Group 1: Thương hiệu & Thông điệp */}
              <div className="form-section-heading">
                <div>
                  <h2>Thông tin thương hiệu</h2>
                  <p>
                    Thông tin nhận diện cơ bản. Khi thay đổi, báo cáo và duyệt cũ sẽ cần được cập nhật.
                  </p>
                </div>
              </div>
              <div className="form-two-columns">
                <label>
                  Tên thương hiệu <span className="required">*</span>
                  <input readOnly={readOnly}
                    value={form.name}
                    onChange={(e) => field("name", e.target.value)}
                    minLength={2}
                    maxLength={80}
                    required
                  />
                </label>
                <label>
                  Thông điệp thương hiệu
                  <input readOnly={readOnly}
                    value={form.tagline}
                    onChange={(e) => field("tagline", e.target.value)}
                    maxLength={160}
                  />
                </label>
              </div>
              <label>
                Giới thiệu thương hiệu <span className="required">*</span>
                <textarea readOnly={readOnly}
                  rows={3}
                  value={form.description}
                  onChange={(e) => field("description", e.target.value)}
                  minLength={10}
                  maxLength={2000}
                  required
                />
              </label>

              {/* Group 2: Đối tượng độc giả */}
              <div className="form-section-heading">
                <div>
                  <h2>Đối tượng độc giả</h2>
                  <p>Giúp Writer định hình góc nhìn và mức độ chuyên sâu của bài viết.</p>
                </div>
              </div>
              <label>
                Khách hàng mục tiêu <span className="required">*</span>
                <textarea readOnly={readOnly}
                  rows={2}
                  value={form.audience}
                  onChange={(e) => field("audience", e.target.value)}
                  minLength={5}
                  maxLength={1000}
                  required
                />
              </label>

              {/* Group 3: Giọng văn thương hiệu */}
              <div className="form-section-heading">
                <div>
                  <h2>Giọng văn thương hiệu</h2>
                  <p>Hướng dẫn phong cách diễn đạt cho Writer agent.</p>
                </div>
              </div>
              <label>
                Giọng thương hiệu <span className="required">*</span>
                <textarea readOnly={readOnly}
                  rows={3}
                  value={form.voice}
                  onChange={(e) => field("voice", e.target.value)}
                  minLength={5}
                  maxLength={1000}
                  required
                />
              </label>

              {/* Group 4: Ràng buộc & Điều cấm */}
              <div className="form-section-heading">
                <div>
                  <h2>Ràng buộc nội dung</h2>
                  <p>Ràng buộc dùng khi viết và kiểm tra nội dung.</p>
                </div>
              </div>
              <label>
                Từ và khẳng định không sử dụng
                <input readOnly={readOnly}
                  value={form.forbidden}
                  onChange={(e) => field("forbidden", e.target.value)}
                  maxLength={500}
                />
                <small>
                  Phân tách bằng dấu phẩy. Cấm các tuyên bố chưa kiểm chứng như: "số 1 Việt Nam", "trị dứt điểm".
                </small>
              </label>

              {error && (
                <p role="alert" className="error-inline">
                  {error}
                </p>
              )}

              <div className="brand-form-footer">
                <span>
                  {readOnly ? "Bạn có quyền xem hồ sơ." : dirty
                    ? "Có thay đổi chưa lưu. Lưu hồ sơ sẽ yêu cầu làm mới báo cáo kiểm chứng cho bài viết."
                    : "Hồ sơ thương hiệu đã đồng bộ với máy chủ."}
                </span>
                {!readOnly && <button className="button button-primary" disabled={busy || !dirty}>
                  {busy ? (
                    <Loader2 size={15} className="spin" />
                  ) : (
                    <Save size={15} />
                  )}
                  Lưu hồ sơ
                </button>}
              </div>
            </form>

          </div>
        </>
      )}

      {activeTab === "integrations" && (
        <div className="brand-integrations-tab">
          <div className="integrations-container">
            <WordPressConnection readOnly={readOnly} />
          </div>
        </div>
      )}
    </>
  );
}
