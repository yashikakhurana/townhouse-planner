#!/usr/bin/env python3
"""Tiny local helper so the tracker's "Sync via helper" button can run the listing reader.

  python3 sync_server.py
Leave it running, then press "Sync via helper" in the tracker (open from your GitHub Pages link).
It only listens on this computer (127.0.0.1) and only opens realtor.ca links.
"""
import argparse, json, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from sync_listings import collect, pick

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8765)
ap.add_argument("--allow-origin", action="append", default=["https://yashikakhurana.github.io"],
                help="web page origin allowed to call this helper (repeatable)")
ap.add_argument("--any-url", action="store_true", help="testing only")
ap.add_argument("--headless", action="store_true")
ap.add_argument("--delay", type=float, default=4.0)
A = ap.parse_args()
JOBS, LOCK = {}, threading.Lock()   # one browser at a time
BUSY = threading.Lock()

def run_job(jid, homes):
    job = JOBS[jid]
    def progress(done, total, msg): job.update(done=done, total=total, current=msg)
    try:
        with BUSY:
            todo = pick(homes, A.any_url)
            job.update(total=len(todo), done=0, current="Starting the browser")
            lines, failed = collect(todo, A.headless, A.delay, progress, interactive=False)
        job.update(lines=lines, failed=failed, done=len(todo), state="done")
    except Exception as e:
        job.update(state="error", error=str(e)[:200])

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _cors(self):
        o = self.headers.get("Origin", "")
        if o in A.allow_origin:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "content-type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Private-Network", "true")
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self._cors()
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def _ok(self): return self.headers.get("Origin", "") in A.allow_origin
    def do_OPTIONS(self): self.send_response(204); self._cors(); self.end_headers()
    def do_GET(self):
        if not self._ok(): return self._send(403, {"error": "origin not allowed"})
        if self.path == "/ping": return self._send(200, {"ok": True})
        if self.path.startswith("/status/"):
            j = JOBS.get(self.path.split("/")[-1])
            return self._send(200 if j else 404, j or {"error": "unknown job"})
        self._send(404, {"error": "not found"})
    def do_POST(self):
        if not self._ok(): return self._send(403, {"error": "origin not allowed"})
        if self.path != "/sync": return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0)); homes = json.loads(self.rfile.read(n))
            homes = [{"addr": str(h.get("addr", ""))[:80], "url": str(h.get("url", "")), "col": h.get("col")} for h in homes]
        except Exception: return self._send(400, {"error": "bad request"})
        jid = uuid.uuid4().hex[:8]
        JOBS[jid] = {"state": "running", "done": 0, "total": 0, "current": "Queued", "lines": [], "failed": []}
        threading.Thread(target=run_job, args=(jid, homes), daemon=True).start()
        self._send(200, {"job": jid})

if __name__ == "__main__":
    print(f"Sync helper running on http://127.0.0.1:{A.port}  (allowed pages: {', '.join(A.allow_origin)})\nPress Ctrl+C to stop.")
    ThreadingHTTPServer(("127.0.0.1", A.port), H).serve_forever()
