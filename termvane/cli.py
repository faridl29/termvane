"""Command-line interface for Termvane."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser

from . import __version__
from .db import ASODatabase
from .server import create_server


def _safe_open_browser(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="termvane",
        description="Termvane local-first ASO workbench",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Bind port (default: 8000; use 0 to auto-select a free port)",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Optional SQLite database path (overrides TERMVANE_DB env var)",
    )
    browser_group = parser.add_mutually_exclusive_group()
    browser_group.add_argument(
        "--open",
        action="store_true",
        help="Open Termvane in the default web browser on startup",
    )
    browser_group.add_argument(
        "--no-open",
        action="store_true",
        help="Do not open a web browser automatically on startup",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"Termvane {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    db = ASODatabase(db_path=args.db)
    try:
        server = create_server(host=args.host, port=args.port, db=db)
    except OSError as exc:
        print(
            f"Error: could not bind to {args.host}:{args.port} ({exc}). "
            "Try a different port, e.g.: termvane --port 8080",
            file=sys.stderr,
            flush=True,
        )
        return 1

    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}/"
    print(
        f"Termvane v{__version__} listening at {url}\n"
        f"Database: {db.db_path}\n"
        "Press Ctrl+C to stop.",
        flush=True,
    )

    if args.open:
        should_open = True
    elif args.no_open or os.environ.get("TERMVANE_NO_OPEN") or os.environ.get("CI"):
        should_open = False
    else:
        should_open = bool(getattr(sys, "frozen", False) or sys.stdout.isatty())

    timer: threading.Timer | None = None
    if should_open:
        timer = threading.Timer(0.4, _safe_open_browser, args=(url,))
        timer.daemon = True
        timer.start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Termvane.")
    finally:
        if timer is not None:
            timer.cancel()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
