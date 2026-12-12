// Skill adjustments for Pi: which reads reach the Python bridge and when.
// Without an active skill only a possible SKILL.md read starts Python. Other reads wait,
// deduplicated, and reach the bridge with the next call; a full buffer is flushed as
// `adjust-touch`, so no visited folder is lost before a skill is applied.
// The bridge reports whether the session has an active skill after every call,
// compaction included: compaction drops delivered adjustments, not the current skill.

export type Read = { tool_name: string; tool_input: unknown };
export type BridgeCall = (mode: string, extra: Record<string, unknown>) => Promise<any>;

export class SkillAdjustments {
  active = false;
  private pending = new Map<string, Read>();

  private call: BridgeCall;
  private flushAt: number;

  constructor(call: BridgeCall, flushAt = 50) {
    this.call = call;
    this.flushAt = flushAt;
  }

  async send(mode: string, extra: Record<string, unknown>): Promise<string> {
    const earlier = [...this.pending.values()];
    this.pending.clear();
    let result: any;
    try {
      result = await this.call(mode, { ...extra, earlier });
    } catch (error) {
      for (const read of earlier) this.keep(read);   // not delivered: the next call carries them
      throw error;
    }
    if (typeof result?.active === "boolean") this.active = result.active;
    return typeof result?.text === "string" ? result.text : "";
  }

  // A read tool result. Returns adjustment text to append after the result.
  async read(read: Read, extra: Record<string, unknown>): Promise<string> {
    if (this.active || /skill\.md/i.test(JSON.stringify(read.tool_input ?? {}))) {
      return this.send("adjust-post", { hook_event_name: "PostToolUse", ...read, ...extra });
    }
    this.keep(read);
    if (this.pending.size >= this.flushAt) await this.send("adjust-touch", {});
    return "";
  }

  // /tree: the abandoned branch's skill and reads do not belong to the new branch.
  reset(): void {
    this.active = false;
    this.pending.clear();
  }

  get waiting(): number {
    return this.pending.size;
  }

  private keep(read: Read): void {
    const key = JSON.stringify([read.tool_name, read.tool_input]);
    this.pending.delete(key);
    this.pending.set(key, read);
  }
}
