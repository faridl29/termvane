"""Local-only ThreadingHTTPServer serving static UI and JSON API endpoints."""

from __future__ import annotations

import csv
import io
import json
import mimetypes
import os
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import __version__, apple_api, gplay_api, optimizer
from .db import ASODatabase
from .storefronts import STARTER_PRESET_KEYWORDS, STOREFRONTS, normalize_country

def _resolve_static_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        frozen_dir = os.path.join(sys._MEIPASS, "termvane", "static")
        if os.path.isdir(frozen_dir):
            return frozen_dir
    package_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
    if os.path.isdir(package_dir):
        return package_dir
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "static",
    )


_STATIC_DIR = _resolve_static_dir()


def _split_keywords(raw: Any) -> list[str]:
    if isinstance(raw, list):
        items = [str(x) for x in raw]
    elif isinstance(raw, str):
        items = re.split(r"[\n,;]+", raw)
    else:
        return []
    return [s.strip() for s in items if s.strip()]


def _extract_title_keywords(rivals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    stop = {"the", "and", "for", "with", "app", "pro", "by", "in", "of", "to"}
    for r in rivals:
        name = str(r.get("name") or "")
        tokens = set(re.findall(r"[A-Za-z0-9]{3,}", name.lower()))
        for t in tokens:
            if t not in stop:
                counts[t] = counts.get(t, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:16]
    return [{"word": w, "count": c} for w, c in ranked]


def _parse_project_id(raw: Any) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    db: ASODatabase | None = None,
) -> ThreadingHTTPServer:
    """Create a configured local-only Termvane HTTP server."""
    database = db or ASODatabase()

    class ASORequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Keep terminal output quiet for routine polling.
            return

        def _send_bytes(
            self,
            status: int,
            body: bytes,
            content_type: str,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, raw, "application/json; charset=utf-8")

        def _read_json(self) -> dict[str, Any]:
            length_str = self.headers.get("Content-Length") or "0"
            try:
                length = int(length_str)
            except ValueError:
                return {}
            if length <= 0:
                return {}
            raw = self.rfile.read(min(length, 5 * 1024 * 1024))
            try:
                parsed = json.loads(raw.decode("utf-8"))
                return parsed if isinstance(parsed, dict) else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                return {}

        def _serve_static(self, rel_path: str) -> None:
            if not rel_path or rel_path == "/":
                rel_path = "index.html"
            rel_path = rel_path.lstrip("/")
            safe_path = os.path.normpath(os.path.join(_STATIC_DIR, rel_path))
            if not safe_path.startswith(os.path.abspath(_STATIC_DIR) + os.sep) and safe_path != os.path.join(_STATIC_DIR, "index.html"):
                self._send_json(403, {"error": "Forbidden"})
                return
            if not os.path.isfile(safe_path):
                self._send_json(404, {"error": "Not found"})
                return
            ctype, _ = mimetypes.guess_type(safe_path)
            if not ctype:
                ctype = "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype = f"{ctype}; charset=utf-8"
            with open(safe_path, "rb") as fh:
                self._send_bytes(200, fh.read(), ctype)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == "/api/meta":
                settings = database.get_settings()
                self._send_json(
                    200,
                    {
                        "version": __version__,
                        "storefronts": list(STOREFRONTS.values()),
                        "presets": STARTER_PRESET_KEYWORDS,
                        "projects": database.list_projects(),
                        "gplay": gplay_api.status(settings),
                    },
                )
                return

            if path == "/api/projects":
                self._send_json(200, {"items": database.list_projects()})
                return

            project_id = _parse_project_id(qs.get("project_id", [""])[0])

            if path == "/api/keywords/history":
                country = qs.get("country", [""])[0]
                q = qs.get("q", [""])[0]
                limit_raw = qs.get("limit", ["300"])[0]
                try:
                    limit = int(limit_raw)
                except ValueError:
                    limit = 300
                rows = database.list_snapshots(country=country, search=q, limit=limit, project_id=project_id)
                self._send_json(200, {"items": rows, "count": len(rows)})
                return

            if path == "/api/keywords/export.csv":
                country = qs.get("country", [""])[0]
                rows = database.list_snapshots(country=country, limit=2000, project_id=project_id)
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(
                    [
                        "keyword",
                        "country",
                        "demand_score",
                        "difficulty_score",
                        "opportunity_score",
                        "autocomplete_rank",
                        "result_count",
                        "top5_avg_reviews",
                        "top10_total_reviews",
                        "title_matches",
                        "strong_incumbents",
                        "top1_app",
                        "checked_at",
                    ]
                )
                for r in rows:
                    top1 = r["top_apps"][0]["name"] if r["top_apps"] else ""
                    writer.writerow(
                        [
                            r["keyword"],
                            r["country"],
                            r["demand_score"],
                            r["difficulty_score"],
                            r["opportunity_score"],
                            r["autocomplete_rank"] or "",
                            r["result_count"],
                            r["top5_avg_reviews"],
                            r["top10_total_reviews"],
                            r["title_matches"],
                            r["strong_incumbents"],
                            top1,
                            r["checked_at"],
                        ]
                    )
                self._send_bytes(
                    200,
                    buf.getvalue().encode("utf-8"),
                    "text/csv; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="termvane_keywords.csv"'},
                )
                return

            if path == "/api/listings":
                platform = qs.get("platform", [""])[0]
                items = database.list_listings(platform=platform, project_id=project_id)
                self._send_json(200, {"items": items})
                return

            if path == "/api/listings/export.md":
                items = database.list_listings(project_id=project_id)
                lines = ["# Termvane — Exported Listings", ""]
                for item in items:
                    lines.append(f"## {item['platform']} — `{item['locale']}`")
                    lines.append("")
                    if item["platform"] == "google_play":
                        lines.append(f"### Title ({len(item['title'])}/30)")
                        lines.append(f"```\n{item['title']}\n```")
                        lines.append(f"### Short Description ({len(item['short_desc'])}/80)")
                        lines.append(f"```\n{item['short_desc']}\n```")
                        lines.append(f"### Full Description ({len(item['full_desc'])}/4000)")
                        lines.append(f"```\n{item['full_desc']}\n```")
                        if item["release_notes"]:
                            lines.append(f"### Release Notes ({len(item['release_notes'])}/500)")
                            lines.append(f"```\n{item['release_notes']}\n```")
                    else:
                        lines.append(f"### Title ({len(item['title'])}/30)")
                        lines.append(f"```\n{item['title']}\n```")
                        lines.append(f"### Subtitle ({len(item['subtitle'])}/30)")
                        lines.append(f"```\n{item['subtitle']}\n```")
                        lines.append(f"### Keywords ({len(item['keywords'])}/100)")
                        lines.append(f"```\n{item['keywords']}\n```")
                    lines.append("")
                self._send_bytes(
                    200,
                    "\n".join(lines).encode("utf-8"),
                    "text/markdown; charset=utf-8",
                    {"Content-Disposition": 'attachment; filename="termvane_listings.md"'},
                )
                return

            if path == "/api/rivals":
                items = database.list_rivals(project_id=project_id)
                self._send_json(
                    200,
                    {"items": items, "title_keywords": _extract_title_keywords(items)},
                )
                return

            if path == "/api/settings":
                settings = database.get_settings()
                self._send_json(
                    200,
                    {"settings": settings, "gplay": gplay_api.status(settings)},
                )
                return

            self._serve_static(path)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            body = self._read_json()

            project_id = _parse_project_id(body.get("project_id"))

            if path == "/api/projects":
                try:
                    created = database.create_project(
                        name=str(body.get("name") or ""),
                        package_name=str(body.get("package_name") or ""),
                    )
                    self._send_json(200, {"item": created, "items": database.list_projects()})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            m_proj_upd = re.match(r"^/api/projects/(\d+)$", path)
            if m_proj_upd:
                try:
                    updated = database.update_project(
                        int(m_proj_upd.group(1)),
                        name=body.get("name"),
                        package_name=body.get("package_name"),
                    )
                    if not updated:
                        self._send_json(404, {"error": "Project not found."})
                        return
                    self._send_json(200, {"item": updated, "items": database.list_projects()})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if path == "/api/keywords/batch":
                keywords = _split_keywords(body.get("keywords"))
                countries_raw = body.get("countries") or ["us"]
                countries = [normalize_country(str(c)) for c in countries_raw] if isinstance(countries_raw, list) else ["us"]
                if not keywords:
                    self._send_json(400, {"error": "Provide at least one keyword."})
                    return
                results = apple_api.analyze_batch(keywords, countries)
                saved = 0
                for item in results:
                    if "error" not in item:
                        item["id"] = database.save_snapshot(item, project_id=project_id)
                        saved += 1
                self._send_json(
                    200,
                    {
                        "items": results,
                        "total": len(results),
                        "saved": saved,
                    },
                )
                return

            if path == "/api/keywords/clear":
                deleted = database.clear_snapshots(project_id=project_id)
                self._send_json(200, {"deleted": deleted})
                return

            if path == "/api/autocomplete":
                seed = str(body.get("seed") or "").strip()
                country = normalize_country(str(body.get("country") or "us"))
                alphabet = bool(body.get("alphabet"))
                if not seed:
                    self._send_json(400, {"error": "Seed keyword is required."})
                    return
                res = apple_api.expand_autocomplete(
                    seed=seed,
                    country=country,
                    include_alphabet=alphabet,
                )
                self._send_json(200, res)
                return

            if path == "/api/listings":
                saved = database.upsert_listing(body, project_id=project_id)
                self._send_json(200, {"item": saved})
                return

            if path == "/api/listings/analyze":
                platform = str(body.get("platform") or "google_play").strip()
                targets = _split_keywords(body.get("target_keywords"))
                if platform == "app_store":
                    report = optimizer.analyze_app_store(
                        title=str(body.get("title") or ""),
                        subtitle=str(body.get("subtitle") or ""),
                        keywords=str(body.get("keywords") or ""),
                        target_keywords=targets,
                    )
                else:
                    report = optimizer.analyze_google_play(
                        title=str(body.get("title") or ""),
                        short_desc=str(body.get("short_desc") or ""),
                        full_desc=str(body.get("full_desc") or ""),
                        release_notes=str(body.get("release_notes") or ""),
                        target_keywords=targets,
                    )
                self._send_json(200, report)
                return

            if path == "/api/rivals/search":
                term = str(body.get("term") or "").strip()
                country = normalize_country(str(body.get("country") or "us"))
                if not term:
                    self._send_json(400, {"error": "Search term is required."})
                    return
                try:
                    raw_apps = apple_api.fetch_itunes_search(term, country=country, limit=12)
                    apps = [apple_api._normalize_app(a) for a in raw_apps]
                    self._send_json(200, {"items": apps})
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                return

            if path == "/api/rivals":
                track_id_raw = body.get("track_id") or body.get("trackId")
                country = normalize_country(str(body.get("country") or "us"))
                if not track_id_raw:
                    self._send_json(400, {"error": "track_id is required."})
                    return
                try:
                    track_id = int(track_id_raw)
                except (TypeError, ValueError):
                    self._send_json(400, {"error": "Invalid track_id."})
                    return
                looked_up = apple_api.fetch_itunes_lookup(track_id, country=country)
                if looked_up:
                    norm = apple_api._normalize_app(looked_up)
                    saved = database.upsert_rival(
                        {
                            "track_id": track_id,
                            "country": country,
                            "name": norm["name"],
                            "seller": norm["seller"],
                            "rating": norm["rating"],
                            "reviews": norm["reviews"],
                            "price": norm["price"],
                            "version": norm["version"],
                            "icon": norm["icon"],
                            "url": norm["url"],
                            "bundle_id": norm["bundleId"],
                            "primary_genre": norm["primaryGenre"],
                        },
                        project_id=project_id,
                    )
                else:
                    saved = database.upsert_rival(
                        {
                            "track_id": track_id,
                            "country": country,
                            "name": str(body.get("name") or f"App {track_id}"),
                            "seller": str(body.get("seller") or ""),
                        },
                        project_id=project_id,
                    )
                self._send_json(200, {"item": saved})
                return

            if path == "/api/rivals/refresh":
                rivals = database.list_rivals(project_id=project_id)
                refreshed = 0
                errors: list[str] = []
                for r in rivals:
                    try:
                        looked = apple_api.fetch_itunes_lookup(
                            int(r["track_id"]), country=str(r["country"] or "us")
                        )
                        if not looked and r.get("name"):
                            hits = apple_api.fetch_itunes_search(
                                str(r["name"]), country=str(r["country"] or "us"), limit=1
                            )
                            looked = hits[0] if hits else None
                        if looked:
                            norm = apple_api._normalize_app(looked)
                            database.upsert_rival(
                                {
                                    "track_id": int(r["track_id"]),
                                    "country": str(r["country"] or "us"),
                                    "name": norm["name"] or r["name"],
                                    "seller": norm["seller"] or r["seller"],
                                    "rating": norm["rating"],
                                    "reviews": norm["reviews"],
                                    "price": norm["price"],
                                    "version": norm["version"],
                                    "icon": norm["icon"],
                                    "url": norm["url"],
                                    "bundle_id": norm["bundleId"],
                                    "primary_genre": norm["primaryGenre"],
                                },
                                project_id=project_id,
                            )
                            refreshed += 1
                    except Exception as exc:
                        errors.append(f"{r.get('name')}: {exc}")
                items = database.list_rivals(project_id=project_id)
                self._send_json(
                    200,
                    {
                        "refreshed": refreshed,
                        "errors": errors,
                        "items": items,
                        "title_keywords": _extract_title_keywords(items),
                    },
                )
                return

            if path == "/api/settings":
                for k in ("gplay_sa_path", "gplay_package"):
                    if k in body:
                        database.set_setting(k, str(body[k] or "").strip())
                settings = database.get_settings()
                self._send_json(
                    200,
                    {"settings": settings, "gplay": gplay_api.status(settings)},
                )
                return

            if path == "/api/gplay/pull":
                settings = database.get_settings()
                sa_path = str(body.get("sa_path") or settings.get("gplay_sa_path") or "")
                pkg = str(body.get("package_name") or settings.get("gplay_package") or "")
                res = gplay_api.pull_listings(sa_path, pkg)
                if res.get("ok"):
                    for entry in res.get("listings", []):
                        database.upsert_listing(
                            {
                                "platform": "google_play",
                                "locale": entry.get("language", "en-US"),
                                "title": entry.get("title", ""),
                                "short_desc": entry.get("shortDescription", ""),
                                "full_desc": entry.get("fullDescription", ""),
                            },
                            project_id=project_id,
                        )
                self._send_json(200 if res.get("ok") else 400, res)
                return

            if path == "/api/gplay/push":
                settings = database.get_settings()
                sa_path = str(body.get("sa_path") or settings.get("gplay_sa_path") or "")
                pkg = str(body.get("package_name") or settings.get("gplay_package") or "")
                res = gplay_api.push_listing(
                    sa_path=sa_path,
                    package_name=pkg,
                    locale=str(body.get("locale") or "en-US"),
                    title=str(body.get("title") or ""),
                    short_desc=str(body.get("short_desc") or ""),
                    full_desc=str(body.get("full_desc") or ""),
                )
                self._send_json(200 if res.get("ok") else 400, res)
                return

            if path == "/api/gplay/reviews":
                settings = database.get_settings()
                sa_path = str(body.get("sa_path") or settings.get("gplay_sa_path") or "")
                pkg = str(body.get("package_name") or settings.get("gplay_package") or "")
                res = gplay_api.fetch_reviews(sa_path, pkg)
                self._send_json(200 if res.get("ok") else 400, res)
                return

            self._send_json(404, {"error": "Endpoint not found"})

        def do_DELETE(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            m_proj_del = re.match(r"^/api/projects/(\d+)$", path)
            if m_proj_del:
                try:
                    ok = database.delete_project(int(m_proj_del.group(1)))
                    self._send_json(200 if ok else 404, {"deleted": ok, "items": database.list_projects()})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            m_hist = re.match(r"^/api/keywords/history/(\d+)$", path)
            if m_hist:
                ok = database.delete_snapshot(int(m_hist.group(1)))
                self._send_json(200 if ok else 404, {"deleted": ok})
                return

            m_rival = re.match(r"^/api/rivals/(\d+)$", path)
            if m_rival:
                ok = database.delete_rival(int(m_rival.group(1)))
                self._send_json(200 if ok else 404, {"deleted": ok})
                return

            m_listing = re.match(r"^/api/listings/(\d+)$", path)
            if m_listing:
                ok = database.delete_listing(int(m_listing.group(1)))
                self._send_json(200 if ok else 404, {"deleted": ok})
                return

            self._send_json(404, {"error": "Endpoint not found"})

    return ThreadingHTTPServer((host, port), ASORequestHandler)
