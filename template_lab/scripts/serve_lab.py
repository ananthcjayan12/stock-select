from __future__ import annotations

import http.server
import socketserver
from functools import partial

from lab_common import PROJECT_DIR


def main() -> None:
    port = 8765
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(PROJECT_DIR))
    with socketserver.TCPServer(("127.0.0.1", port), handler) as server:
        print(f"Template Lab preview: http://127.0.0.1:{port}/gallery.html")
        server.serve_forever()


if __name__ == "__main__":
    main()
