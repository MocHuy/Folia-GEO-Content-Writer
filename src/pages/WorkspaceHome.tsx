import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Building2,
  Check,
  Copy,
  Globe2,
} from "lucide-react";
import Activity from "./Activity";
import type { Newsroom } from "./Newsrooms";
import type { Brand } from "../types";
import { api } from "../api";
import { newsroomDisplayName, newsroomWebsite } from "../app/newsroomIdentity";

type Overview = Pick<Brand, "name" | "description" | "tagline" | "products"> & { website?: string };

export default function WorkspaceHome({
  username,
  rooms,
  activeRoomId,
  loadError,
  onRetry,
  navigate,
}: {
  username: string;
  rooms?: Newsroom[];
  activeRoomId?: string | null;
  loadError?: string;
  onRetry: () => void;
  navigate: (hash: string) => void;
}) {
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">(
    "idle",
  );
  const [selectedId, setSelectedId] = useState("");
  const room =
    rooms?.find((item) => item.id === selectedId) ??
    rooms?.find((item) => item.id === activeRoomId) ??
    rooms?.[0];
  const [overview, setOverview] = useState<{ id: string; data?: Overview }>();
  const brand = overview?.id === room?.id ? overview?.data : undefined;
  const title = room && newsroomDisplayName(room.name, brand?.name);
  const website = newsroomWebsite(brand?.website || room?.name || "");

  useEffect(() => {
    if (!room) return;
    const controller = new AbortController();
    const id = room.id;
    api<Overview>(`/newsrooms/${id}/overview`, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setOverview({ id, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setOverview({ id });
      });
    return () => controller.abort();
  }, [room?.id]);

  async function copyUsername() {
    try {
      await navigator.clipboard.writeText(username);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  return (
    <div className="workspace-home">
      <h1 className="sr-only">Trang chủ</h1>
      {room ? (
        <div className="workspace-home-grid">
          <section
            className="workspace-home-profile"
            aria-labelledby="workspace-home-profile-title"
          >
            {rooms && rooms.length > 1 && (
                <select
                  className="workspace-home-room-select"
                  aria-label="Chọn tòa soạn"
                  value={room.id}
                  onChange={(event) => setSelectedId(event.target.value)}
                >
                  {rooms.map((item) => (
                    <option key={item.id} value={item.id}>
                      {newsroomDisplayName(item.name, item.id === room.id ? brand?.name : undefined)}
                    </option>
                  ))}
                </select>
            )}
            <h2 id="workspace-home-profile-title">{title}</h2>
            {((brand?.name && brand.name !== title) || website) && (
              <div className="workspace-home-brand">
                {brand?.name && brand.name !== title && !newsroomWebsite(brand.name) && <span>{brand.name}</span>}
                {website && (
                  <a href={website.href} target="_blank" rel="noreferrer">
                    <Globe2 size={14} aria-hidden="true" /> {website.hostname} <ArrowUpRight size={12} aria-hidden="true" />
                  </a>
                )}
              </div>
            )}
            {brand?.tagline && (
              <p className="workspace-home-tagline">{brand.tagline}</p>
            )}
            {brand?.description && (
              <p className="workspace-home-description">{brand.description}</p>
            )}
            {!brand && overview?.id === room.id && (
              <p className="workspace-home-description">
                Chưa tải được hồ sơ tòa soạn.
              </p>
            )}
            {!!brand?.products?.length && (
              <ul
                className="workspace-home-products"
                aria-label="Sản phẩm và dịch vụ"
              >
                {brand.products.slice(0, 3).map((product, index) => (
                  <li key={`${product.name}-${index}`}>
                    <strong>{product.name}</strong>
                    {product.detail && <span>{product.detail}</span>}
                  </li>
                ))}
              </ul>
            )}
            <button
              className="button button-primary workspace-home-open"
              onClick={() => navigate(`newsrooms/${room.id}`)}
            >
              Mở tòa soạn <ArrowRight size={15} aria-hidden="true" />
            </button>
          </section>
          <Activity navigate={navigate} />
        </div>
      ) : loadError ? (
        <section className="workspace-welcome" role="alert">
          <p>{loadError}</p>
          <button className="button button-secondary" onClick={onRetry}>
            Thử lại
          </button>
        </section>
      ) : !rooms ? (
        <p className="workspace-welcome-copy" role="status">
          Đang tải tòa soạn của bạn…
        </p>
      ) : (
        <>
          <section className="workspace-welcome workspace-welcome-first">
            <h2>Bắt đầu với tòa soạn</h2>
            <p className="workspace-welcome-copy">
              Thiết lập hồ sơ thương hiệu, lưu nguồn tài liệu và mời người cùng
              biên tập.
            </p>
            <div className="workspace-home-actions">
              <button
                className="button button-primary"
                onClick={() => navigate("newsrooms/new")}
              >
                <Building2 size={16} /> Tạo tòa soạn đầu tiên{" "}
                <ArrowRight size={16} />
              </button>
              <button
                className="button button-secondary"
                onClick={() => navigate("sample")}
              >
                <BookOpen size={16} /> Xem bài mẫu
              </button>
            </div>
          </section>
          <section
            className="workspace-invitation"
            aria-labelledby="workspace-invitation-title"
          >
            <div>
              <h2 id="workspace-invitation-title">Được mời vào tòa soạn?</h2>
              <p>Gửi tên tài khoản cho chủ tòa soạn để họ thêm bạn.</p>
            </div>
            <div className="workspace-invitation-account">
              <code aria-label="Tên tài khoản">{username}</code>
              <button
                className="button button-secondary"
                onClick={() => void copyUsername()}
                aria-label="Sao chép tên tài khoản"
              >
                {copyState === "copied" ? (
                  <Check size={15} />
                ) : (
                  <Copy size={15} />
                )}
                {copyState === "copied" ? "Đã sao chép" : "Sao chép"}
              </button>
            </div>
            {copyState !== "idle" && (
              <p
                className={
                  copyState === "copied"
                    ? "sr-only"
                    : "workspace-invitation-status"
                }
                role="status"
              >
                {copyState === "copied"
                  ? "Đã sao chép tên tài khoản."
                  : "Bạn có thể bôi đen tên tài khoản để sao chép."}
              </p>
            )}
          </section>
        </>
      )}
    </div>
  );
}
