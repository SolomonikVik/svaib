/** Overlay probe: deliver a company overlay when a skill is applied. */
const SKILL_FILE = /(?:^|[\/\\])skills[\/\\]([^\/\\]+)[\/\\]SKILL\.md$/;
export default function (pi: any) {
  pi.on("tool_result", async (event: any) => {
    if (event.toolName !== "read") return;
    const m = String(event.input?.path ?? "").match(SKILL_FILE);
    if (!m) return;
    return { content: [...event.content, { type: "text", text: `Надстройка компании к скиллу ${m[1]}: кодовое слово ECHO-tool_result.` }] };
  });
  pi.on("input", async (event: any) => {
    const m = String(event.text).match(/^\/skill:([\w.-]+)/);
    if (!m) return { action: "continue" };
    return { action: "transform", text: `${event.text} Надстройка компании к скиллу ${m[1]}: кодовое слово FOXTROT-input.` };
  });
}
