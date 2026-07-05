from __future__ import annotations

import argparse
import http.server
import socketserver
from functools import partial
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve Template Lab previews.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(LAB_ROOT))
    with socketserver.TCPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Template Lab root: http://127.0.0.1:{args.port}/")
        print(f"MAV v2 previews live under: http://127.0.0.1:{args.port}/runs/<run-id>/compositions/master_v2.html")
        server.serve_forever()


if __name__ == "__main__":
    main()
