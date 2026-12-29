#!/usr/bin/env python3
"""Build, smoke-test, and archive a standalone Termvane binary via PyInstaller."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _prepare_windows_icon(temp_dir: Path) -> Path | None:
    png_path = ROOT / "assets" / "termvane-icon.png"
    if not png_path.is_file():
        return None
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError:
        return None
    ico_path = temp_dir / "termvane.ico"
    with Image.open(png_path) as img:
        img.save(
            ico_path,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    return ico_path


def _smoke_test(binary: Path) -> None:
    print(f"Smoke testing {binary} --version ...", flush=True)
    ver = subprocess.run(
        [str(binary), "--version"],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    if "Termvane" not in (ver.stdout + ver.stderr):
        raise RuntimeError(f"Unexpected --version output: {ver.stdout!r} {ver.stderr!r}")

    with tempfile.TemporaryDirectory(prefix="termvane-smoke-") as tmp:
        db_path = Path(tmp) / "smoke.db"
        env = os.environ.copy()
        env["TERMVANE_NO_OPEN"] = "1"
        proc = subprocess.Popen(
            [str(binary), "--host", "127.0.0.1", "--port", "0", "--no-open", "--db", str(db_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
        found_url: dict[str, str] = {}
        collected: list[str] = []

        def read_output() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                collected.append(line)
                match = re.search(r"http://127\.0\.0\.1:(\d+)/", line)
                if match and "url" not in found_url:
                    found_url["url"] = match.group(0)

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        try:
            deadline = 20.0
            step = 0.1
            elapsed = 0.0
            while "url" not in found_url and proc.poll() is None and elapsed < deadline:
                reader.join(timeout=step)
                elapsed += step

            if "url" not in found_url:
                raise RuntimeError(
                    "Binary did not print a listening URL in time. Output:\n" + "".join(collected)
                )

            base_url = found_url["url"].rstrip("/")
            with urllib.request.urlopen(f"{base_url}/", timeout=10) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"GET / returned HTTP {resp.status}")
                html = resp.read().decode("utf-8", errors="replace")
                if "Termvane" not in html:
                    raise RuntimeError("GET / response did not contain 'Termvane'")

            with urllib.request.urlopen(f"{base_url}/api/meta", timeout=10) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"GET /api/meta returned HTTP {resp.status}")
                payload = json.loads(resp.read().decode("utf-8"))
                if not payload.get("version"):
                    raise RuntimeError(f"GET /api/meta missing version: {payload}")
            print(f"Smoke test OK ({base_url}, v{payload['version']}).", flush=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
            reader.join(timeout=2)


def _archive(binary: Path, target: str, dist_dir: Path) -> Path:
    readme = ROOT / "README.md"
    license_file = ROOT / "LICENSE"
    if target.startswith("windows-"):
        archive_path = dist_dir / f"termvane-{target}.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(binary, arcname=binary.name)
            if readme.is_file():
                zf.write(readme, arcname="README.md")
            if license_file.is_file():
                zf.write(license_file, arcname="LICENSE")
        return archive_path

    archive_path = dist_dir / f"termvane-{target}.tar.gz"
    with tarfile.open(archive_path, "w:gz") as tf:
        tf.add(binary, arcname=binary.name)
        if readme.is_file():
            tf.add(readme, arcname="README.md")
        if license_file.is_file():
            tf.add(license_file, arcname="LICENSE")
    return archive_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build standalone Termvane binary")
    parser.add_argument(
        "--target",
        required=True,
        help="Archive target suffix (e.g. darwin-arm64, darwin-x86_64, linux-x86_64, windows-x86_64)",
    )
    parser.add_argument(
        "--skip-smoke-test",
        action="store_true",
        help="Skip launching the built binary after compilation",
    )
    args = parser.parse_args()

    dist_dir = ROOT / "dist"
    build_dir = ROOT / "build"
    if dist_dir.exists():
        shutil.rmtree(dist_dir)
    if build_dir.exists():
        shutil.rmtree(build_dir)

    with tempfile.TemporaryDirectory(prefix="termvane-pyi-") as tmp:
        add_data = f"{ROOT / 'termvane' / 'static'}{os.pathsep}termvane/static"
        cmd = [
            sys.executable,
            "-m",
            "PyInstaller",
            "--onefile",
            "--clean",
            "--noconfirm",
            "--name",
            "termvane",
            "--add-data",
            add_data,
        ]
        if sys.platform == "win32":
            ico = _prepare_windows_icon(Path(tmp))
            if ico is not None:
                cmd.extend(["--icon", str(ico)])
        cmd.append(str(ROOT / "app.py"))

        print("Running:", " ".join(cmd), flush=True)
        subprocess.run(cmd, cwd=str(ROOT), check=True)

    exe_name = "termvane.exe" if sys.platform == "win32" else "termvane"
    binary = dist_dir / exe_name
    if not binary.is_file():
        raise FileNotFoundError(f"Expected built binary at {binary}")

    if not args.skip_smoke_test:
        _smoke_test(binary)

    archive_path = _archive(binary, args.target, dist_dir)
    print(f"Created release archive: {archive_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
