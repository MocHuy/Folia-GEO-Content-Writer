import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Globe, Loader2, Save, Sparkles } from "lucide-react";
import type { Brand as BrandType } from "../types";
import { PageHeading } from "../components";
import { api } from "../api";
import WordPressConnection from "../features/wordpress/WordPressConnection";

export default function Brand({
  brand,
  refresh,
  notify,
  onDirtyChange,
  readOnly = false,
}: {
  brand: BrandType;
  refresh: () => Promise<void>;
  notify: (message: string) => void;
  onDirtyChange: (dirty: boolean) => void;
  readOnly?: boolean;
}) {
  const [activeTab, setActiveTab] = useState<"profile" | "integrations">("profile");
  const [form, setForm] = useState(brand);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const savedSnapshot = useRef(JSON.stringify(brand));
  const dirty = JSON.stringify(form) !== savedSnapshot.current;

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
      <PageHeading title="Hồ sơ thương hiệu" />

      {/* Top Tab Switcher separating Brand Profile from Technical Integrations */}
      <div className="brand-tabs-toolbar" role="tablist" aria-label="Phân mục thương hiệu và kết nối">
        <button
          role="tab"
          aria-selected={activeTab === "profile"}
          className={`brand-tab-btn ${activeTab === "profile" ? "active" : ""}`}
          onClick={() => setActiveTab("profile")}
        >
          <Sparkles size={15} />
          Hồ sơ thương hiệu & Sản phẩm
        </button>
        {!readOnly && <button
          role="tab"
          aria-selected={activeTab === "integrations"}
          className={`brand-tab-btn ${activeTab === "integrations" ? "active" : ""}`}
          onClick={() => setActiveTab("integrations")}
        >
          <Globe size={15} />
          Kết nối & Tích hợp kỹ thuật (WordPress)
        </button>}
      </div>

      {activeTab === "profile" && (
        <>
          <p className="brand-fiction-note">
            {brand.name} là thương hiệu mẫu. Danh mục và thông tin bên dưới được đưa vào ngữ cảnh Writer & Fact-checker.
          </p>
          <div className="brand-workspace">
            <form className="brand-form" onSubmit={save}>
              {/* Group 1: Thương hiệu & Thông điệp */}
              <div className="form-section-heading">
                <div>
                  <h2>1. Thông tin thương hiệu & Sản phẩm</h2>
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
                  Thông điệp (Tagline) <span className="required">*</span>
                  <input readOnly={readOnly}
                    value={form.tagline}
                    onChange={(e) => field("tagline", e.target.value)}
                    maxLength={160}
                    required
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
                  <h2>2. Đối tượng độc giả & Thị trường mục tiêu</h2>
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
                  <h2>3. Giọng văn thương hiệu (Brand Voice)</h2>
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
                  <h2>4. Ràng buộc & Khẳng định không sử dụng</h2>
                  <p>Ràng buộc dùng khi viết và kiểm tra nội dung. Editor độc lập chưa được triển khai.</p>
                </div>
              </div>
              <label>
                Từ và khẳng định không sử dụng <span className="required">*</span>
                <input readOnly={readOnly}
                  value={form.forbidden}
                  onChange={(e) => field("forbidden", e.target.value)}
                  maxLength={500}
                  required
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
                  {readOnly ? "Chỉ đọc · Quản trị viên có thể cập nhật hồ sơ." : dirty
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

            <aside
              className="brand-reference"
              aria-label="Tài liệu tham chiếu thương hiệu"
            >
              <section className="brand-reference-section">
                <div className="section-heading">
                  <h2>
                    Danh mục sản phẩm mẫu{" "}
                    <span className="count">{brand.products.length}</span>
                  </h2>
                  <span className="muted text-small">
                    Hư cấu · Phục vụ demo
                  </span>
                </div>
                <div className="product-grid">
                  {brand.products.map((product) => (
                    <article className="product-card" key={product.name}>
                      <div>
                        <h3>{product.name}</h3>
                        <p>{product.detail}</p>
                        <strong>{product.price}</strong>
                      </div>
                    </article>
                  ))}
                </div>
              </section>

              <section className="brand-reference-section brand-context-section">
                <div className="section-heading">
                  <h2>Persona & Đối thủ tham chiếu</h2>
                  <span className="muted text-small">Dữ liệu mẫu</span>
                </div>
                <div className="brand-context-grid">
                  <div>
                    <h3>Personas</h3>
                    {(brand.personas || []).map((persona) => (
                      <article key={persona.name}>
                        <strong>{persona.name}</strong>
                        <p>{persona.need}</p>
                      </article>
                    ))}
                  </div>
                  <div>
                    <h3>Đối thủ giả lập</h3>
                    {(brand.competitors || []).map((competitor) => (
                      <article key={competitor.name}>
                        <strong>{competitor.name}</strong>
                        <p>Alias: {competitor.aliases.join(", ")}</p>
                      </article>
                    ))}
                  </div>
                </div>
              </section>
            </aside>
          </div>
        </>
      )}

      {!readOnly && activeTab === "integrations" && (
        <div className="brand-integrations-tab">
          <div className="brand-section-intro">
            <h2>Cấu hình kỹ thuật & Kết nối dịch vụ</h2>
            <p className="text-muted">
              Tách biệt cấu hình kết nối kỹ thuật khỏi nội dung biên tập. Người dùng hiện hành có thể kết nối thử nghiệm trang WordPress của nhóm.
            </p>
          </div>
          <div className="integrations-container">
            <WordPressConnection />
          </div>
        </div>
      )}
    </>
  );
}
