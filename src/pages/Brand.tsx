import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Globe, Loader2, Save, Sparkles } from "lucide-react";
import type { Brand as BrandType } from "../types";
import { api } from "../api";
import WordPressConnection from "../features/wordpress/WordPressConnection";
import DeleteNewsroom from "../features/dashboard/DeleteNewsroom";

type BrandTab = "profile" | "integrations" | "danger";

export default function Brand({
  brand,
  refresh,
  notify,
  onDirtyChange,
  readOnly = false,
  showConnection = false,
  newsroom,
  onEditProfile,
  onDeleted,
}: {
  brand: BrandType;
  refresh: () => Promise<void>;
  notify: (message: string) => void;
  onDirtyChange: (dirty: boolean) => void;
  readOnly?: boolean;
  showConnection?: boolean;
  newsroom?: { id: string; name: string; owner: string; role: string; articleCount: number; sourceCount: number };
  onEditProfile?: () => void;
  onDeleted?: (roomId: string, storagePending: boolean) => void;
}) {
  const canDelete = newsroom?.role === "owner" && !readOnly && !!onDeleted;
  const tabs: BrandTab[] = canDelete ? ["profile", "integrations", "danger"] : ["profile", "integrations"];
  const [selectedTab, setActiveTab] = useState<BrandTab>(
    showConnection ? "integrations" : "profile",
  );
  const activeTab = tabs.includes(selectedTab) ? selectedTab : "profile";
  const [form, setForm] = useState(brand);
  const id = useId();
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
      <div className="brand-tabs-toolbar" role="tablist" aria-label="Phân mục thương hiệu và kết nối"
        onKeyDown={event => {
          if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
            event.preventDefault();
            const index = tabs.indexOf(activeTab);
            const next = event.key === 'Home' ? tabs[0] : event.key === 'End' ? tabs[tabs.length - 1]
              : tabs[(index + (event.key === 'ArrowLeft' ? -1 : 1) + tabs.length) % tabs.length];
            setActiveTab(next);
            document.getElementById(`${id}-${next}`)?.focus();
          }
        }}>
        <button
          id={`${id}-profile`} aria-controls={`${id}-profile-panel`} tabIndex={activeTab === 'profile' ? 0 : -1}
          role="tab"
          aria-selected={activeTab === "profile"}
          className={`brand-tab-btn ${activeTab === "profile" ? "active" : ""}`}
          onClick={() => setActiveTab("profile")}
        >
          <Sparkles size={15} />
          Hồ sơ tòa soạn
        </button>
        <button
          id={`${id}-integrations`} aria-controls={`${id}-integrations-panel`} tabIndex={activeTab === 'integrations' ? 0 : -1}
          role="tab"
          aria-selected={activeTab === "integrations"}
          className={`brand-tab-btn ${activeTab === "integrations" ? "active" : ""}`}
          onClick={() => setActiveTab("integrations")}
        >
          <Globe size={15} />
          Kết nối WordPress
        </button>
        {canDelete && <button
          id={`${id}-danger`} aria-controls={`${id}-danger-panel`} tabIndex={activeTab === "danger" ? 0 : -1}
          role="tab" aria-selected={activeTab === "danger"} className="brand-tab-btn"
          onClick={() => setActiveTab("danger")}
        >Vùng nguy hiểm</button>}
      </div>

      {activeTab === "danger" && canDelete && newsroom && onDeleted && (
        <div role="tabpanel" id={`${id}-danger-panel`} aria-labelledby={`${id}-danger`}>
          <DeleteNewsroom key={newsroom.id} newsroomId={newsroom.id}
            onDeleted={pending => onDeleted(newsroom.id, pending)} />
        </div>
      )}

      {activeTab === "profile" && (
        brand.profileRef && newsroom && !readOnly ? <div className="brief-clarification-card">
          <h2>{brand.name}</h2>
          <p>Tòa soạn đang dùng hồ sơ thương hiệu phiên bản {brand.profileRef.version} cho bài viết và câu hỏi.</p>
          <button type="button" className="button button-primary" onClick={onEditProfile}>Mở hồ sơ thương hiệu</button>
        </div> :
        <>
          <div className="brand-profile-layout" role="tabpanel" id={`${id}-profile-panel`} aria-labelledby={`${id}-profile`}>
            <aside className="brand-profile-overview" aria-label="Thông tin tòa soạn">
              <div className="brand-profile-monogram" aria-hidden="true">{form.name.slice(0, 1).toLocaleUpperCase('vi-VN')}</div>
              <strong>{newsroom?.name || brand.name}</strong>
              {newsroom?.name !== brand.name && <span>{brand.name}</span>}
              <dl>
                {newsroom && <><div><dt>Chủ tòa soạn</dt><dd>@{newsroom.owner}</dd></div>
                  <div><dt>Quyền của bạn</dt><dd>{newsroom.role === 'owner' ? 'Chủ tòa soạn' : newsroom.role === 'editor_in_chief' ? 'Viết và duyệt bài' : newsroom.role === 'reviewer' ? 'Duyệt bài' : 'Viết bài'}</dd></div>
                  <div><dt>Bài viết</dt><dd>{newsroom.articleCount}</dd></div>
                  <div><dt>Nguồn tài liệu</dt><dd>{newsroom.sourceCount}</dd></div></>}
              </dl>
              <nav aria-label="Mục hồ sơ tòa soạn">
                <a href={`#${id}-identity`} onClick={event => { event.preventDefault(); document.getElementById(`${id}-identity`)?.scrollIntoView({ block: 'start' }); }}>Nhận diện thương hiệu</a>
                <a href={`#${id}-audience`} onClick={event => { event.preventDefault(); document.getElementById(`${id}-audience`)?.scrollIntoView({ block: 'start' }); }}>Độc giả và giọng văn</a>
                <a href={`#${id}-rules`} onClick={event => { event.preventDefault(); document.getElementById(`${id}-rules`)?.scrollIntoView({ block: 'start' }); }}>Ràng buộc nội dung</a>
              </nav>
            </aside>
            <form className="brand-form" onSubmit={save}>
              {/* Group 1: Thương hiệu & Thông điệp */}
              <div className="form-section-heading" id={`${id}-identity`}>
                <div>
                  <h2>Thông tin thương hiệu</h2>
                  <p>
                    {readOnly ? 'Bạn có quyền xem thông tin trong hồ sơ này.' : 'Thay đổi hồ sơ sẽ yêu cầu kiểm tra lại các bài liên quan.'}
                  </p>
                </div>
              </div>
              <div className="form-two-columns">
                <label>
                  <span>Tên thương hiệu <span className="required">*</span></span>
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
                <span>Giới thiệu thương hiệu <span className="required">*</span></span>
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
              <div className="form-section-heading" id={`${id}-audience`}>
                <div>
                  <h2>Đối tượng độc giả</h2>
                  <p>Giúp Writer định hình góc nhìn và mức độ chuyên sâu của bài viết.</p>
                </div>
              </div>
              <label>
                <span>Khách hàng mục tiêu <span className="required">*</span></span>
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
              <div className="form-section-heading" id={`${id}-voice`}>
                <div>
                  <h2>Giọng văn thương hiệu</h2>
                  <p>Hướng dẫn phong cách diễn đạt cho Writer agent.</p>
                </div>
              </div>
              <label>
                <span>Giọng thương hiệu <span className="required">*</span></span>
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
              <div className="form-section-heading" id={`${id}-rules`}>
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
        <div className="brand-integrations-tab" role="tabpanel" id={`${id}-integrations-panel`} aria-labelledby={`${id}-integrations`}>
          <div className="integrations-container">
            <WordPressConnection readOnly={readOnly} />
          </div>
        </div>
      )}
    </>
  );
}
