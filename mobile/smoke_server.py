"""CI only: a stand-in server for the emulator test (mobile/smoke.sh). Sends nothing anywhere."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def reply(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/devices/me":
            self.reply({"household_name": "Smoke Home"})
        else:
            self.reply({"id": 1, "status": "accepted", "responder_unit": "Police", "answers": None})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/dispatch":
            print("DISPATCH", data.get("outcome"), data.get("category"), data.get("device_id"), flush=True)
        self.reply({"id": 1})


ThreadingHTTPServer(("0.0.0.0", 8899), Handler).serve_forever()
