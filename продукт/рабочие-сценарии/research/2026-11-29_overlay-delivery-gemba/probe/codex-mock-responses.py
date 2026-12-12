"""Deterministic Responses API for the Codex overlay gemba: logs what reaches the model."""
import json, re, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG, SKILL = sys.argv[2], sys.argv[3]
CODE = re.compile(r"кодовое слово ([A-Z]+-[A-Za-z_]+)")

def shell_call(tools):
    names = {t.get("name") for t in tools}
    if "exec_command" in names:
        return "exec_command", {"cmd": f"cat {SKILL}"}
    if "shell_command" in names:
        return "shell_command", {"command": f"cat {SKILL}"}
    return "shell", {"command": ["bash", "-lc", f"cat {SKILL}"]}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = json.dumps(body.get("input"), ensure_ascii=False)
        codes = sorted(set(CODE.findall(text)))
        loaded = "CODES:" in text
        tools = body.get("tools", [])
        with open(LOG, "a") as f:
            f.write(json.dumps({"path": self.path, "codes": codes, "skill_loaded": loaded,
                                "tools": [t.get("name") or t.get("type") for t in tools]}, ensure_ascii=False) + "\n")
        if not loaded and "проверь надстройку" in text:
            name, args = shell_call(tools)
            item = {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": name, "arguments": json.dumps(args)}
        else:
            item = {"type": "message", "role": "assistant", "id": "msg_1",
                    "content": [{"type": "output_text", "text": "CODES: " + (", ".join(codes) or "NONE")}]}
        events = [("response.created", {"type": "response.created", "response": {"id": "resp_1"}}),
                  ("response.output_item.done", {"type": "response.output_item.done", "output_index": 0, "item": item}),
                  ("response.completed", {"type": "response.completed", "response": {"id": "resp_1", "usage": {
                      "input_tokens": 1, "input_tokens_details": None, "output_tokens": 1,
                      "output_tokens_details": None, "total_tokens": 2}}})]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for name, data in events:
            self.wfile.write(f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode())
        self.wfile.flush()

ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
