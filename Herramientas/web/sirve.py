"""Sirve la carpeta Web en este PC para probarla: http://localhost:8123/juego/

Uso:  python Herramientas/web/sirve.py [puerto]
"""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Pagina(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".webp": "image/webp", ".bin": "application/octet-stream", ".mp3": "audio/mpeg", ".mp4": "video/mp4",
                      ".webmanifest": "application/manifest+json", ".woff2": "font/woff2", ".apk": "application/vnd.android.package-archive"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, formato, *a):
        if len(a) > 1 and str(a[1]) >= "400":
            super().log_message(formato, *a)


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8123), partial(Pagina, directory=str(Path(__file__).resolve().parents[2] / "Web"))).serve_forever()
