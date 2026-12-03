import { useEffect, useRef } from "react";
import "./folia-experience.css";

export default function FoliaExperience({
  navigate,
}: {
  navigate: (page: string) => void;
}) {
  const frameRef = useRef<HTMLIFrameElement>(null);

  useEffect(() => {
    const frame = frameRef.current;
    if (frame?.getAttribute("src") === "about:blank") {
      frame.src = import.meta.env.BASE_URL + "landing-pages/folia.html";
    }
    const onMessage = (event: MessageEvent) => {
      if (
        event.origin !== location.origin ||
        event.source !== frame?.contentWindow
      )
        return;
      if (event.data?.type !== "folia:public:navigate") return;
      const page = event.data.page;
      if (page === "login" || page === "register" || page === "sample")
        navigate(page);
    };
    window.addEventListener("message", onMessage);
    return () => {
      window.removeEventListener("message", onMessage);
      try {
        const documentWindow = frame?.contentWindow as
          (Window & { __foliaDispose?: () => void }) | null;
        documentWindow?.__foliaDispose?.();
        // Navigating away releases the document's timers, listeners and cloth canvases.
        if (frame) frame.src = "about:blank";
      } catch {
        /* The browser also releases resources when removing the frame. */
      }
    };
  }, [navigate]);

  return (
    <main className="folia-experience">
      <iframe
        ref={frameRef}
        title="Folia | GEO Content Writer Agent"
        src={import.meta.env.BASE_URL + "landing-pages/folia.html"}
        sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-downloads allow-popups"
        allow="fullscreen"
      />
    </main>
  );
}
