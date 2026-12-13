"""Loopback UI. Only the static assets and public report projections are served."""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from uuid import UUID, uuid4

from pydantic import ValidationError

from .app import current
from .graph import begin, resume
from .providers import ROOT
from .report import markdown
from .samples import CASES

ASSETS = {
    "/": ("index.html", "text/html"),
    "/dm-sans.woff2": ("dm-sans.woff2", "font/woff2"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


def handle(graph, payload):
    action = payload["action"]
    if action == "sample" and payload["name"] in CASES:
        data = json.loads((ROOT / "samples" / payload["name"] / "brief.json").read_text())
        return {"brief": data, "markdown": markdown(data)}
    if action == "start":
        thread = uuid4().hex
        begin(graph, thread, payload["request"])
    elif action in {"status", "resume"}:
        thread = UUID(payload["thread"]).hex
        if action == "resume":
            resume(graph, thread, payload["reply"])
    else:
        raise ValueError("Unknown action.")
    return current(graph, thread)


def serve(graph, port, *, launch=False):
    allowed = {f"{name}:{port}" for name in ["localhost", "127.0.0.1"]}

    class Handler(BaseHTTPRequestHandler):
        def send(self, status, data, mime="application/json"):
            body = json.dumps(data).encode() if mime == "application/json" else data
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; font-src 'self' data:; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") not in allowed:
                return self.send_error(403)
            if self.path == "/ready":
                return self.send(
                    200,
                    {
                        "model": bool(os.getenv("OPENAI_API_KEY")),
                        "local": bool(os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY")),
                    },
                )
            if self.path not in ASSETS:
                return self.send_error(404)
            name, mime = ASSETS[self.path]
            self.send(200, (ROOT / "scout/static" / name).read_bytes(), mime)

        def do_POST(self):
            host = self.headers.get("Host")
            if host not in allowed or self.headers.get("Origin") != f"http://{host}":
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if (
                    self.path != "/run"
                    or not 0 < size <= 16384
                    or self.headers.get_content_type() != "application/json"
                ):
                    return self.send_error(400)
                result = handle(graph, json.loads(self.rfile.read(size)))
            except ValidationError as exc:
                return self.send(400, {"error": exc.errors()[0]["msg"]})
            except (AttributeError, KeyError, TypeError, json.JSONDecodeError):
                return self.send(400, {"error": "Invalid request."})
            except ValueError as exc:
                return self.send(400, {"error": str(exc)})
            except Exception as exc:
                print("Run failed", type(exc).__name__)
                return self.send(
                    500, {"error": "Run failed. Check model access and start a new search."}
                )
            self.send(200, result)

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Scout is at http://127.0.0.1:{port}", flush=True)
        if launch:
            import webbrowser

            webbrowser.open(f"http://127.0.0.1:{port}/")
        server.serve_forever()
