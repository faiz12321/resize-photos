"""Local window for Resize Photos: a tiny web page served only to this computer."""
import json
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import core

HTML_PATH = Path(__file__).with_name("ui.html")


def _public_presets():
    return {k: v[0] for k, v in core.PRESETS.items()}


class App:
    def __init__(self):
        self.key = secrets.token_urlsafe(16)
        self.lock = threading.Lock()
        self.server = None

    # --- actions (return plain dicts) ---
    def do_scan(self, body):
        folder = Path(str(body.get("folder", "")).strip().strip('"'))
        core.check_folder_safe(folder)
        res = core.scan([folder], include_cloud=bool(body.get("include_cloud")))
        return {"count": len(res.files), "bytes": res.total_bytes,
                "skipped_cloud": res.skipped_cloud, "skipped_links": res.skipped_links,
                "skipped_unreadable": res.skipped_unreadable}

    def do_resize(self, body):
        folder = Path(str(body.get("folder", "")).strip().strip('"'))
        preset = body.get("preset")
        if preset not in core.PRESETS:
            raise ValueError("Pick a size first.")
        core.check_folder_safe(folder)
        res = core.scan([folder], include_cloud=bool(body.get("include_cloud")))
        _, mode, amount = core.PRESETS[preset]
        out = folder / core.OUTPUT_FOLDER_NAME
        s = core.convert(res.files, out, mode, amount)
        return {"converted": s.converted, "already_small": s.already_small,
                "not_smaller": s.not_smaller, "failed": s.failed,
                "failed_names": s.failed_names[:20], "out_dir": str(out)}

    def do_undo(self, body):
        folder = Path(str(body.get("folder", "")).strip().strip('"'))
        core.check_folder_safe(folder)
        out = folder / core.OUTPUT_FOLDER_NAME
        if not out.is_dir():
            raise ValueError("No 'Resized copies' folder found there.")
        s = core.undo(out)
        if s.refused:
            raise ValueError(s.refused)
        return {"removed": s.removed, "kept_changed": s.kept_changed,
                "kept_missing": s.kept_missing, "kept_foreign": s.kept_foreign}

    def make_handler(app):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _ok(self):
                host = (self.headers.get("Host") or "").split(":")[0]
                return (host in ("127.0.0.1", "localhost")
                        and secrets.compare_digest(self.headers.get("X-Key") or "", app.key))

            def _send(self, code, data, ctype="application/json"):
                b = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                host = (self.headers.get("Host") or "").split(":")[0]
                path, _, query = self.path.partition("?")
                given = [v[2:] for v in query.split("&") if v.startswith("k=")]
                if (host not in ("127.0.0.1", "localhost") or path != "/"
                        or not any(secrets.compare_digest(g, app.key) for g in given)):
                    return self._send(403, {"error": "forbidden"})
                html = HTML_PATH.read_text(encoding="utf-8").replace("__KEY__", app.key)
                html = html.replace("__PRESETS__", json.dumps(_public_presets()))
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")

            def do_POST(self):
                if not self._ok():
                    return self._send(403, {"error": "forbidden"})
                routes = {"/api/scan": app.do_scan, "/api/resize": app.do_resize, "/api/undo": app.do_undo}
                fn = routes.get(self.path)
                if not fn:
                    return self._send(404, {"error": "not found"})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n < 0 or n > 65536:
                        return self._send(413, {"error": "request too large"})
                    body = json.loads(self.rfile.read(n) or b"{}")
                    with app.lock:
                        self._send(200, fn(body))
                except (core.UnsafePathError, ValueError) as e:
                    self._send(400, {"error": str(e)})
                except Exception:
                    self._send(500, {"error": "Something went wrong. Nothing was changed in your originals."})
        return H


def start(open_browser=True):
    app = App()
    app.server = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler())
    url = f"http://127.0.0.1:{app.server.server_address[1]}/?k={app.key}"
    if open_browser:
        webbrowser.open(url)
    return app, url


def main():
    app, url = start()
    print("Resize Photos is open in your browser. Keep this window open. Close it to quit.")
    print(url)
    try:
        app.server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
