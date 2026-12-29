#!/usr/bin/env python3
"""Local entrypoint for Termvane."""

from __future__ import annotations

import argparse

from termvane.db import ASODatabase
from termvane.server import create_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Termvane local-first ASO workbench")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    parser.add_argument(
        "--db",
        default=None,
        help="Optional path to SQLite database file (default: data/termvane.db)",
    )
    args = parser.parse_args()

    db = ASODatabase(db_path=args.db) if args.db else ASODatabase()
    server = create_server(host=args.host, port=args.port, db=db)
    print(f"Termvane listening at http://{args.host}:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Termvane.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
