import { existsSync, mkdirSync } from "node:fs";
import { spawn } from "node:child_process";
import { terminateChild } from "./processes.mjs";
const python =
  process.env.FOLIO_PYTHON ||
  (process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python");
if (!existsSync(python) && !process.env.FOLIO_PYTHON) {
  console.error("Tạo .venv và cài requirements.txt trước. Xem README.");
  process.exit(1);
}
const mode = process.argv[2];
const args =
  mode === "test"
    ? [
        "-m",
        "pytest",
        "backend/tests",
        "-q",
        "--tb=short",
        "-p",
        "no:cacheprovider",
        "--basetemp",
        `.local/pytest-${Date.now()}`,
      ]
    : mode === "eval"
      ? ["-m", "backend.eval"]
      : ["-m", "backend"];
if (mode === "test") mkdirSync(".local", { recursive: true });
const child = spawn(python, args, { stdio: "inherit" });
child.on("error", () => {
  console.error("Không chạy được Python. Kiểm tra .venv.");
  process.exitCode = 1;
});
child.on("exit", (code) => {
  process.exitCode = code ?? 1;
});
for (const signal of ["SIGINT", "SIGTERM"])
  process.on(signal, () => terminateChild(child));
