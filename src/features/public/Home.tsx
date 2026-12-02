import { lazy, Suspense } from "react";
import { ArrowLeft, ArrowRight } from "lucide-react";
import BrandMark, { BrandName } from "../../BrandMark";
import SampleArticle from "./SampleArticle";

const FoliaExperience = lazy(() => import("./effects/FoliaExperience"));

export default function Home({
  sample,
  navigate,
}: {
  sample: boolean;
  navigate: (hash: string) => void;
}) {
  if (!sample) {
    return (
      <Suspense
        fallback={
          <main className="app-loading" role="status">
            Đang mở Folia…
          </main>
        }
      >
        <FoliaExperience navigate={navigate} />
      </Suspense>
    );
  }

  return (
    <div className="public-site folia-editorial is-sample">
      <header className="public-header" data-solid="true">
        <div className="public-header-inner">
          <button
            className="public-wordmark"
            aria-label="Folia — Trang giới thiệu"
            onClick={() => navigate("")}
          >
            <BrandMark />
            <BrandName />
          </button>
          <nav aria-label="Điều hướng giới thiệu">
            <button
              className="public-nav-link public-login-link"
              onClick={() => navigate("home")}
            >
              <ArrowLeft size={14} aria-hidden="true" /> Giới thiệu Folia
            </button>
            <button
              className="button button-primary"
              onClick={() => navigate("login")}
            >
              Đăng nhập <ArrowRight size={16} aria-hidden="true" />
            </button>
          </nav>
        </div>
      </header>
      <main id="main-content" tabIndex={-1}>
        <SampleArticle navigate={navigate} />
      </main>
      <footer className="public-footer">
        <BrandName />
        <p>Folia — GEO Content Writer Agent</p>
      </footer>
    </div>
  );
}
