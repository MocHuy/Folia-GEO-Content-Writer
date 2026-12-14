import { spawn } from "node:child_process";
import { terminateChild } from "./processes.mjs";
const children = [
  spawn(process.execPath, ["scripts/python.mjs", "start"], {
    stdio: "inherit",
  }),
  spawn(process.execPath, ["node_modules/vite/bin/vite.js", "--config", "config/vite.config.ts"], {
    stdio: "inherit",
  }),
];
let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  for (const child of children) terminateChild(child);
  process.exitCode = code;
}
for (const child of children) {
  child.on("error", (error) => {
    console.error(`Không khởi động được dev server: ${error.message}`);
    stop(1);
  });
  child.on("exit", (code) => stop(code ?? 0));
}
process.on("SIGINT", () => stop());
process.on("SIGTERM", () => stop());
