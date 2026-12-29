#!/usr/bin/env python3
"""Local source and PyInstaller entrypoint for Termvane."""

from __future__ import annotations

from termvane.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
