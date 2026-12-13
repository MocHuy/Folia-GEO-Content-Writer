import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import NewsroomWelcome from "../../../src/features/dashboard/NewsroomWelcome";
import { startBackgroundPromptJob } from "../../../src/features/prompt-generation/backgroundPromptJob";
import type { Newsroom } from "../../../src/features/newsrooms/types";
import "../../../src/tokens.css";
import "../../../src/styles.css";
import "../../../src/styles-controls.css";

function WelcomeFixture() {
  const [renders, setRenders] = useState(0);
  const [entries, setEntries] = useState(0);
  useEffect(() => {
    void startBackgroundPromptJob({ roomId: "welcome", profile: { id: "profile", version: 1 }, topics: ["Pha trà"], activate: true });
    const timer = window.setInterval(() => setRenders(value => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return <>
    <p>Parent render {renders}</p>
    {entries ? <h1>Đã vào tòa soạn {entries} lần</h1> : <NewsroomWelcome
      room={{ id: "welcome", name: "Hiên Trà", role: "owner" } as Newsroom}
      displayName="Mộc Huy"
      onContinue={() => setEntries(value => value + 1)}
    />}
  </>;
}
createRoot(document.getElementById("root")!).render(<WelcomeFixture />);
