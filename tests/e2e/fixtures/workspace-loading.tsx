import { createRoot } from "react-dom/client";
import { useState } from "react";
import { useWorkspace } from "../../../src/app/useWorkspace";

function WorkspaceLoadingFixture() {
  const [room, setRoom] = useState("first-room");
  const { data, error, connected } = useWorkspace(true, "fixture-user", room);
  return <main>
    <output aria-label="Workspace">{data?.brand.name || error || "Loading workspace"}</output>
    <output aria-label="Connection">{connected ? "Connected" : "Waiting"}</output>
    <button onClick={() => setRoom("second-room")}>Switch newsroom</button>
  </main>;
}

createRoot(document.getElementById("root")!).render(<WorkspaceLoadingFixture />);
