"""Local pacing proxy for rate-limited OpenAI-compatible endpoints.

OpenMinion 0.1 has transport retries, but it does not wait out a free tier's
per-IP quota (for example Pollinations' anonymous "1 reply every 45 seconds",
returned as HTTP 402) and it has no client-side request pacing. This proxy sits
between OpenMinion and the upstream endpoint, spaces requests out, and retries
on 402/429 after the wait the upstream asked for.

Run:  python -m scribe.pacer --upstream https://text.pollinations.ai/openai --interval 46
Then point OpenMinion's custom-openai-compatible base URL at http://127.0.0.1:8787
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_lock = threading.Lock()
_last = [0.0]


def _log(msg: str) -> None:
    print(f"[pacer {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def _retry_after(status: int, headers, body: bytes) -> float | None:
    if status not in (402, 429, 503):
        return None
    ra = headers.get("retry-after") if headers else None
    if ra and ra.strip().isdigit():
        return float(ra.strip())
    m = re.search(rb"[Rr]etry after (\d+)\s*s", body or b"")
    if m:
        return float(m.group(1))
    return 30.0 if status in (429, 503) else None


def make_handler(upstream: str, interval: float, max_retries: int, dump_dir: str | None = None,
                 model_override: str | None = None):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # quiet default logging
            pass

        def _forward(self, method: str) -> None:
            length = int(self.headers.get("content-length") or 0)
            body = self.rfile.read(length) if length else None
            path = self.path
            if path.startswith("/v1/"):
                path = path[3:]
            url = upstream.rstrip("/") + path
            model = ""
            if body:
                try:
                    payload = json.loads(body)
                    if model_override and isinstance(payload, dict) and "model" in payload:
                        payload["model"] = model_override
                        body = json.dumps(payload).encode()
                    model = payload.get("model", "")
                except Exception:
                    pass
            paced = method == "POST"
            for attempt in range(max_retries + 1):
                with _lock if paced else threading.Lock():
                    wait = (_last[0] + interval - time.monotonic()) if paced else 0
                    if wait > 0:
                        _log(f"pacing: waiting {wait:.0f}s before upstream call")
                        time.sleep(wait)
                    if paced:
                        _last[0] = time.monotonic()
                req = urllib.request.Request(url, data=body, method=method)
                req.add_header("content-type", "application/json")
                auth = self.headers.get("authorization")
                if auth and "anonymous" not in auth:
                    req.add_header("authorization", auth)
                t0 = time.monotonic()
                try:
                    with urllib.request.urlopen(req, timeout=180) as resp:
                        status, headers, data = resp.status, resp.headers, resp.read()
                except urllib.error.HTTPError as exc:
                    status, headers, data = exc.code, exc.headers, exc.read()
                except Exception as exc:  # network failure
                    status, headers, data = 502, {}, json.dumps({"error": {"message": str(exc)}}).encode()
                _log(f"{method} {path} model={model} -> {status} in {time.monotonic()-t0:.1f}s (attempt {attempt+1})")
                if dump_dir and paced:
                    n = len(os.listdir(dump_dir))
                    with open(os.path.join(dump_dir, f"{n:03d}-{status}.json"), "wb") as fh:
                        fh.write(b'{"request": ' + (body or b"null") + b', "response": ' + (data if data.strip().startswith(b"{") else json.dumps(data.decode("utf-8", "replace")).encode()) + b"}")
                ra = _retry_after(status, headers, data)
                if ra is not None and attempt < max_retries:
                    with _lock:
                        _last[0] = time.monotonic() + ra + 1 - interval
                    continue
                break
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            self._forward("POST")

        def do_GET(self):
            self._forward("GET")

    return Handler


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--upstream", default="https://text.pollinations.ai/openai")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--interval", type=float, default=46.0, help="min seconds between upstream calls (0 = off)")
    p.add_argument("--max-retries", type=int, default=4)
    p.add_argument("--dump", default=None, help="directory to save request/response pairs (debugging)")
    p.add_argument("--model", default=None, help="rewrite the request's model name (e.g. gpt-oss:20b)")
    a = p.parse_args(argv)
    if a.dump:
        os.makedirs(a.dump, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(a.upstream, a.interval, a.max_retries, a.dump, a.model))
    _log(f"listening on http://127.0.0.1:{a.port} -> {a.upstream} (interval {a.interval}s"
         + (f", model {a.model}" if a.model else "") + ")")
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
