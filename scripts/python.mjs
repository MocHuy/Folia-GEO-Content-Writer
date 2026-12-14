import { existsSync, mkdirSync, mkdtempSync, rmSync, realpathSync } from "node:fs";
import { spawn } from "node:child_process";
import { resolve, sep, join } from "node:path";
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
const workspaceRoot = realpathSync(".");
const artifactRoot = resolve(workspaceRoot, ".local/test-artifacts");
let testDirectory;
if (mode === "test") {
  mkdirSync(artifactRoot, { recursive: true });
  if (!realpathSync(artifactRoot).startsWith(workspaceRoot + sep)) {
    throw new Error("Thư mục kiểm thử phải nằm trong workspace.");
  }
  testDirectory = mkdtempSync(join(artifactRoot, "pytest-"));
}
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
        testDirectory,
      ]
    : mode === "eval"
      ? ["-m", "backend.tools.evaluations.offline"]
      : ["-m", "backend"];
if (mode === "test") mkdirSync(".local", { recursive: true });
// Windows consoles default to a legacy code page that cannot print Vietnamese JSON.
const env = { ...process.env, PYTHONIOENCODING: process.env.PYTHONIOENCODING || "utf-8" };
const child = spawn(python, args, { stdio: "inherit", env });
child.on("error", () => {
  console.error("Không chạy được Python. Kiểm tra .venv.");
  process.exitCode = 1;
});
child.on("exit", (code) => {
  process.exitCode = code ?? 1;
  // Keep failed test fixtures for inspection; successful temporary DBs are disposable.
  if (code === 0 && testDirectory) {
    const target = resolve(testDirectory);
    if (target.startsWith(artifactRoot + sep) && target !== artifactRoot) {
      try {
        rmSync(target, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
      } catch {
        console.warn(`Đã kiểm thử thành công; chưa xóa được cache: ${target}`);
      }
    }
  }
});
for (const signal of ["SIGINT", "SIGTERM"])
  process.on(signal, () => terminateChild(child));
