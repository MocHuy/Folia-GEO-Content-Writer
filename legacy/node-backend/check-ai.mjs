import { aiConfig, createAiClient, probeAi } from "../server/ai-client.mjs";

try {
  const configured = createAiClient(aiConfig());
  const selected = process.argv[2];
  const result = await probeAi(
    selected ? configured?.forModel(selected) : configured,
  );
  // Only public metadata and generated text. No configuration object or credential output.
  console.log(JSON.stringify(result, null, 2));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
