"""Serve the dashboards on this computer only (127.0.0.1) and open the browser.

    python serve.py          # http://127.0.0.1:8770/
    python serve.py 9000     # another port

Standard library only. The pages read data/events.json, which browsers refuse
to load from file://, hence this tiny server.
"""
import functools
import http.server
import socketserver
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8770


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def main() -> int:
    handler = functools.partial(Handler, directory=str(ROOT))
    url = f"http://127.0.0.1:{PORT}/"
    try:
        server = Server(("127.0.0.1", PORT), handler)
    except OSError:
        print(f"Port {PORT} is busy: is it already running? Opening {url}")
        webbrowser.open(url)
        return 0
    with server:
        print(f"Planta demo at {url}  (Ctrl+C to stop)")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
