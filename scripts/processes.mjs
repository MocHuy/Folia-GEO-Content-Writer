import { spawnSync } from "node:child_process";

// Windows' venv launcher and npm wrappers can each create another process.
// Stop the whole child tree so the API/Vite ports are released together.
export function terminateChild(child) {
  if (!child.pid || child.exitCode !== null || child.signalCode !== null) return;
  if (process.platform === "win32") {
    const result = spawnSync(
      "taskkill",
      ["/PID", String(child.pid), "/T", "/F"],
      { stdio: "ignore", windowsHide: true },
    );
    if (result.status === 0) return;
  }
  child.kill("SIGTERM");
}
