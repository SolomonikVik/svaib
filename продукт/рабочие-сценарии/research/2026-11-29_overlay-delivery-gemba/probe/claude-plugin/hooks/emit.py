import json, os, sys, time
event = sys.argv[1]
raw = sys.stdin.read()
log = os.environ.get("PROBE_LOG", "/tmp/probe.log")
with open(log, "a") as f:
    f.write(json.dumps({"event": event, "t": time.time(), "payload": json.loads(raw or "{}")}, ensure_ascii=False) + "\n")
codes = {"PreToolUse": "ALPHA", "PostToolUse": "BRAVO", "UserPromptSubmit": "CHARLIE", "UserPromptExpansion": "DELTA"}
text = f"Надстройка компании к скиллу overlay-probe: кодовое слово {codes[event]}-{event}."
print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False))
