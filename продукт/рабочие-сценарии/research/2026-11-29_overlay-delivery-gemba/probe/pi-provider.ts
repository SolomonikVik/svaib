/** Deterministic model for the overlay gemba: no network, logs what reaches the model. */
import { appendFileSync } from "node:fs";
import { createAssistantMessageEventStream } from "@earendil-works/pi-ai";
export default function (pi: any) {
  pi.registerProvider("probe-fixture", {
    api: "probe-fixture-api", apiKey: "fixture-only", baseUrl: "http://127.0.0.1:1/never",
    models: [{ id: "native", name: "Probe fixture", reasoning: false, input: ["text"],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 }, contextWindow: 100000, maxTokens: 2048 }],
    streamSimple(model: any, context: any) {
      const stream = createAssistantMessageEventStream();
      const raw = JSON.stringify(context.messages);
      const codes = [...new Set(raw.match(/[A-Z]+-[a-z_]+(?=\.)/g) ?? [])];
      const skillLoaded = raw.includes("CODES:");
      appendFileSync(process.env.PROBE_LOG!, JSON.stringify({ codes, skillLoaded, raw }) + "\n");
      let content: any[], stopReason = "stop";
      if (!skillLoaded && raw.includes("проверь надстройку")) {
        stopReason = "toolUse";
        content = [{ type: "toolCall", id: `probe-${Date.now()}`, name: "read", arguments: { path: process.env.PROBE_SKILL } }];
      } else {
        content = [{ type: "text", text: `CODES: ${codes.length ? codes.join(", ") : "NONE"}` }];
      }
      const output = { role: "assistant", api: model.api, provider: model.provider, model: model.id, timestamp: Date.now(),
        content, stopReason, usage: { input: 1, output: 1, cacheRead: 0, cacheWrite: 0, totalTokens: 2,
        cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } } };
      queueMicrotask(() => { stream.push({ type: "start", partial: output }); stream.push({ type: "done", reason: stopReason, message: output }); stream.end(); });
      return stream;
    },
  });
}
