import { useState, type FormEvent } from "react";
import { Plus, Sparkles } from "lucide-react";
import { api, post } from "../api";

export interface Newsroom {
  id: string;
  name: string;
  owner: string;
  role: "owner" | "writer" | "reviewer";
  canPublish: boolean;
}

interface Member {
  username: string;
  role: "owner" | "writer" | "reviewer";
  canPublish: boolean;
}

interface NewsroomSuggestion {
  name: string;
  brand: { name: string; description: string; audience: string; voice: string };
  sourceUrl: string;
  origin: "fixture" | "provider";
}

export default function Newsrooms({ rooms, listError, creating, onCreatingChange, onRetry, onChoose }: {
  rooms?: Newsroom[];
  listError?: string;
  creating: boolean;
  onCreatingChange: (creating: boolean) => void;
  onRetry: () => void;
  onChoose: (room: Newsroom) => void;
}) {
  const [name, setName] = useState("");
  const [brand, setBrand] = useState({ name: "", description: "", audience: "", voice: "", tagline: "", forbidden: "" });
  const [website, setWebsite] = useState("");
  const [editingProfile, setEditingProfile] = useState(false);
  const [suggestion, setSuggestion] = useState<NewsroomSuggestion>();
  const [suggesting, setSuggesting] = useState(false);
  const [username, setUsername] = useState("");
  const [selected, setSelected] = useState<Newsroom | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!editingProfile || suggesting || busy) return;
    setError("");
    setBusy(true);
    try {
      const room = await post<Newsroom>("/newsrooms", { name, brand: { ...brand, website } });
      onChoose(room);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function suggest() {
    setError("");
    setSuggestion(undefined);
    setSuggesting(true);
    try {
      const result = await post<NewsroomSuggestion>("/newsrooms/suggest", {
        name, brandName: brand.name, description: brand.description, audience: brand.audience, voice: brand.voice, website,
      });
      setName(result.name);
      setBrand((current) => ({ ...current, ...result.brand }));
      setSuggestion(result);
      setEditingProfile(true);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setSuggesting(false);
    }
  }

  async function showMembers(room: Newsroom) {
    setError("");
    try {
      setMembers(await api<Member[]>(`/newsrooms/${room.id}/members`));
      setSelected(room);
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  async function addMember(event: FormEvent) {
    event.preventDefault();
    if (!selected) return;
    setError("");
    setBusy(true);
    try {
      await post(`/newsrooms/${selected.id}/members`, { username });
      setUsername("");
      await showMembers(selected);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function updateMember(member: Member, change: Partial<Member>) {
    if (!selected) return;
    setError("");
    setBusy(true);
    try {
      await api(`/newsrooms/${selected.id}/members/${encodeURIComponent(member.username)}`, {
        method: "PUT",
        body: JSON.stringify({ role: change.role ?? member.role, canPublish: change.canPublish ?? member.canPublish }),
      });
      await showMembers(selected);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="newsrooms-panel">
        <div className="newsrooms-heading">
          <h1 className="sr-only">Tòa soạn của tôi</h1>
          {!creating && rooms && !listError && (
            <button className="button button-primary" onClick={() => { onCreatingChange(true); setSelected(null); setError(""); }}>
              <Plus size={16} /> Tạo tòa soạn
            </button>
          )}
        </div>
        {listError && <div className="newsrooms-list-error" role="alert">
          <p className="error-inline">{listError}</p>
          <button className="button button-secondary" onClick={onRetry}>Tải lại danh sách</button>
        </div>}
        {!creating && error && <p className="error-inline" role="alert">{error}</p>}
        {creating && rooms && !listError && <form className="newsrooms-create" onSubmit={create}>
          <div className="newsrooms-heading">
            <h2>Tòa soạn mới</h2>
            <button type="button" className="text-link" disabled={busy || suggesting} onClick={() => { onCreatingChange(false); setError(""); }}>Đóng</button>
          </div>
          <fieldset disabled={busy || suggesting}>
            <legend className="sr-only">Thông tin tòa soạn</legend>
            <label>Giới thiệu thương hiệu
              <textarea rows={3} minLength={editingProfile ? 10 : undefined} maxLength={2000} value={brand.description} onChange={(event) => setBrand({ ...brand, description: event.target.value })} placeholder="Ví dụ: Hiên Trà chia sẻ cách pha trà thảo mộc tại nhà, với lối viết nhẹ nhàng và dễ hiểu." required={editingProfile} />
            </label>
            <div className="newsroom-form-fields">
              <label>Website
                <input type="url" value={website} onChange={(event) => setWebsite(event.target.value)} placeholder="https://hientrablog.wordpress.com/" maxLength={500} />
              </label>
              <label>Giọng văn
                <input value={brand.voice} onChange={(event) => setBrand({ ...brand, voice: event.target.value })} placeholder="Ví dụ: Gần gũi, nhẹ nhàng" minLength={editingProfile ? 5 : undefined} maxLength={1000} required={editingProfile} />
              </label>
            </div>
            <p className="newsroom-form-hint">AI dùng thông tin bạn nhập và nội dung website nếu có để gợi ý hồ sơ.</p>
            <div className="newsroom-form-actions">
              <button type="button" className="button button-secondary" disabled={!brand.description.trim() && !website.trim() && !brand.voice.trim() && !name.trim() && !brand.name.trim() && !brand.audience.trim()} onClick={() => void suggest()}>
                <Sparkles size={15} aria-hidden="true" /> {suggesting ? "Đang soạn gợi ý…" : "Gợi ý bằng AI"}
              </button>
              {!editingProfile && <button type="button" className="text-link" onClick={() => setEditingProfile(true)}>Tự điền hồ sơ</button>}
            </div>
            {editingProfile && <>
              <div className="newsroom-profile-fields">
                <div className="newsroom-form-fields">
                  <label>Tên tòa soạn
                    <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Ví dụ: Bàn biên tập Hiên Trà" maxLength={80} required />
                  </label>
                  <label>Tên thương hiệu
                    <input value={brand.name} onChange={(event) => setBrand({ ...brand, name: event.target.value })} minLength={2} maxLength={80} placeholder="Ví dụ: Hiên Trà" required />
                  </label>
                </div>
                <label>Độc giả mục tiêu
                  <textarea rows={2} minLength={5} maxLength={1000} value={brand.audience} onChange={(event) => setBrand({ ...brand, audience: event.target.value })} required />
                </label>
                <details className="newsroom-brand-fields">
                  <summary>Thông tin bổ sung</summary>
                  <label>Thông điệp thương hiệu
                    <input maxLength={160} value={brand.tagline} onChange={(event) => setBrand({ ...brand, tagline: event.target.value })} />
                  </label>
                  <label>Từ và khẳng định không sử dụng
                    <input maxLength={500} value={brand.forbidden} onChange={(event) => setBrand({ ...brand, forbidden: event.target.value })} />
                  </label>
                </details>
              </div>
              <button className="button button-primary newsroom-create-submit">Tạo tòa soạn</button>
            </>}
          </fieldset>
          {suggestion && <p className="newsroom-form-hint" role="status">
            {suggestion.origin === "fixture" ? "Gợi ý từ dữ liệu mẫu." : "Gợi ý đã điền vào hồ sơ. Bạn có thể sửa trước khi tạo."}
            {suggestion.sourceUrl && <> <a href={suggestion.sourceUrl} target="_blank" rel="noreferrer">Website đã tham khảo</a></>}
          </p>}
          {error && <p className="error-inline" role="alert">{error}</p>}
        </form>}
        {(!creating || !!rooms?.length) && <section className="newsrooms-list" aria-label="Danh sách tòa soạn">
          {!rooms ? <p role="status">Đang tải tòa soạn…</p> : rooms.length === 0 && !listError && !creating && (
            <p>Chưa có tòa soạn. Bạn có thể tạo mới hoặc nhờ chủ tòa soạn thêm tên tài khoản của bạn.</p>
          )}
          {rooms?.map((room) => (
            <div className="newsrooms-row" key={room.id}>
              <div><strong>{room.name}</strong><small>{room.role === "owner" ? "Chủ tòa soạn" : room.role === "reviewer" ? "Người duyệt" : "Người viết"}</small></div>
              <div>
                {room.role === "owner" && <button className="button button-secondary" onClick={() => void showMembers(room)}>Thành viên</button>}
                <button className="button button-primary" onClick={() => onChoose(room)}>Mở</button>
              </div>
            </div>
          ))}
        </section>}
        {selected && (
          <section className="newsrooms-members" aria-label={`Thành viên ${selected.name}`}>
            <div className="newsrooms-heading"><h2>Thành viên · {selected.name}</h2><button className="text-link" onClick={() => setSelected(null)}>Đóng</button></div>
            <form onSubmit={addMember}>
              <label htmlFor="member-username">Thêm bằng tên tài khoản</label>
              <div className="newsrooms-member-form">
                <input id="member-username" value={username} onChange={(event) => setUsername(event.target.value)} placeholder="Tên tài khoản" required />
                <button className="button button-primary" disabled={busy}>Thêm người viết</button>
              </div>
            </form>
            {members.map((member) => (
              <div className="newsrooms-row" key={member.username}>
                <strong>{member.username}</strong>
                {member.role === "owner" ? <span>Chủ tòa soạn</span> : (
                  <div>
                    <label>Vai trò <select value={member.role} disabled={busy} onChange={(event) => void updateMember(member, { role: event.target.value as Member["role"] })}><option value="writer">Người viết</option><option value="reviewer">Người duyệt</option></select></label>
                    <label><input type="checkbox" checked={member.canPublish} disabled={busy} onChange={(event) => void updateMember(member, { canPublish: event.target.checked })} /> Được đăng WordPress</label>
                  </div>
                )}
              </div>
            ))}
          </section>
        )}
    </section>
  );
}
