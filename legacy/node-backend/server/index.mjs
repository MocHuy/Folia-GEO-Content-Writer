import { createApp } from "./app.mjs";
import { aiConfig, createAiClient } from "./ai-client.mjs";

const port = Number(process.env.PORT || 3001);
const host = process.env.HOST || "127.0.0.1";
const { server } = createApp({
  dataFile: process.env.DATA_FILE || ".local/workspace.json",
  aiClient: createAiClient(aiConfig()),
});
server.listen(port, host, () => {
  console.log(`\n  Folio API & production preview: http://${host}:${port}`);
  console.log(
    `  Mode: ${process.env.UPSTAGE_API_KEY ? "Upstage AI enabled" : "local fixtures"} · persistent workspace\n`,
  );
});
server.on("error", (error) => {
  console.error(`Không khởi động được backend: ${error.message}`);
  process.exitCode = 1;
});
for (const signal of ["SIGINT", "SIGTERM"])
  process.on(signal, () => server.close(() => process.exit(0)));
