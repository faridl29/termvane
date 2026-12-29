"""SQLite persistence layer with multi-app (project) scoping and safe migrations."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator


def default_db_path() -> str:
    """Resolve the default SQLite path for source checkouts and installed builds."""
    env_path = os.environ.get("TERMVANE_DB", "").strip()
    if env_path:
        return os.path.expanduser(env_path)

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not getattr(sys, "frozen", False) and (
        os.path.isfile(os.path.join(repo_root, "app.py"))
        or os.path.isdir(os.path.join(repo_root, "data"))
    ):
        return os.path.join(repo_root, "data", "termvane.db")

    if sys.platform == "darwin":
        return os.path.join(
            os.path.expanduser("~"),
            "Library",
            "Application Support",
            "Termvane",
            "termvane.db",
        )
    if sys.platform == "win32" or os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"),
            "AppData",
            "Local",
        )
        return os.path.join(base, "Termvane", "termvane.db")

    base = os.environ.get("XDG_DATA_HOME") or os.path.join(
        os.path.expanduser("~"),
        ".local",
        "share",
    )
    return os.path.join(base, "termvane", "termvane.db")


_SEED_GOOGLE_PLAY_LISTINGS: list[dict[str, str]] = [
    {
        "platform": "google_play",
        "locale": "en-US",
        "title": "FocusPulse: Pomodoro & Habits",
        "short_desc": "Offline focus timer, daily planner, and calm habit streaks with zero ads.",
        "full_desc": (
            "Build steady routines with FocusPulse, a lightweight focus timer and habit tracker "
            "designed for calm, distraction-free work. Plan your day, run clean Pomodoro sessions, "
            "and track daily progress without accounts, cloud lock-in, or noisy gamification.\n\n"
            "WHY FOCUSPULSE?\n"
            "Most productivity apps bury simple timers behind subscriptions and heavy dashboards. "
            "FocusPulse pairs a crisp Pomodoro timer with a daily planner and flexible habit tracker "
            "so you can stay focused in seconds.\n\n"
            "KEY FEATURES\n"
            "• Flexible Pomodoro & Focus Timer\n"
            "  Run classic 25/5 intervals or customize deep-work blocks for studying, writing, "
            "or coding. Gentle chimes keep sessions on track without jarring alarms.\n\n"
            "• Calm Habit Tracker & Streaks\n"
            "  Check off daily routines, weekly goals, and personal habits with visual heatmaps "
            "that reward consistency rather than punishing missed days.\n\n"
            "• Simple Daily Planner\n"
            "  Pick three priority tasks each morning, attach focus sessions directly to each item, "
            "and review finished work at the end of the day.\n\n"
            "• Private & Offline-First\n"
            "  • Works 100% offline with local storage on your device.\n"
            "  • No account registration required.\n"
            "  • Zero ads and zero third-party tracking SDKs."
        ),
        "release_notes": (
            "FocusPulse 1.0.0:\n"
            "• Flexible Pomodoro & custom deep-work timer blocks.\n"
            "• Offline habit tracker with gentle weekly streaks.\n"
            "• Daily planner checklist linked to focus sessions."
        ),
        "target_keywords": "focus timer, habit tracker, pomodoro, daily planner, productivity",
    },
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


class ASODatabase:
    """Thread-safe SQLite wrapper using WAL mode with multi-app project isolation."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or default_db_path()
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._lock = threading.Lock()
        self.init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _default_project_id_locked(self, conn: sqlite3.Connection) -> int:
        row = conn.execute("SELECT id FROM projects ORDER BY id ASC LIMIT 1").fetchone()
        if row:
            return int(row[0])
        now = _now_iso()
        cur = conn.execute(
            "INSERT INTO projects (name, package_name, created_at) VALUES (?, '', ?)",
            ("FocusPulse", now),
        )
        return int(cur.lastrowid)

    def _resolve_project_id(self, conn: sqlite3.Connection, project_id: int | None) -> int:
        if project_id is not None:
            row = conn.execute("SELECT id FROM projects WHERE id = ?", (int(project_id),)).fetchone()
            if row:
                return int(row[0])
        return self._default_project_id_locked(conn)

    def init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    package_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS keyword_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL DEFAULT 1,
                    keyword TEXT NOT NULL,
                    country TEXT NOT NULL,
                    demand_score INTEGER NOT NULL DEFAULT 0,
                    difficulty_score INTEGER NOT NULL DEFAULT 0,
                    opportunity_score INTEGER NOT NULL DEFAULT 0,
                    autocomplete_rank INTEGER,
                    partial_hint_match INTEGER NOT NULL DEFAULT 0,
                    result_count INTEGER NOT NULL DEFAULT 0,
                    top5_avg_reviews INTEGER NOT NULL DEFAULT 0,
                    top10_avg_reviews INTEGER NOT NULL DEFAULT 0,
                    top10_total_reviews INTEGER NOT NULL DEFAULT 0,
                    title_matches INTEGER NOT NULL DEFAULT 0,
                    strong_incumbents INTEGER NOT NULL DEFAULT 0,
                    top_apps_json TEXT NOT NULL DEFAULT '[]',
                    suggestions_json TEXT NOT NULL DEFAULT '[]',
                    checked_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS listings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL DEFAULT 1,
                    platform TEXT NOT NULL,
                    locale TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    short_desc TEXT NOT NULL DEFAULT '',
                    full_desc TEXT NOT NULL DEFAULT '',
                    release_notes TEXT NOT NULL DEFAULT '',
                    subtitle TEXT NOT NULL DEFAULT '',
                    keywords TEXT NOT NULL DEFAULT '',
                    target_keywords TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    UNIQUE(project_id, platform, locale)
                );

                CREATE TABLE IF NOT EXISTS rivals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL DEFAULT 1,
                    track_id INTEGER NOT NULL,
                    country TEXT NOT NULL DEFAULT 'us',
                    name TEXT NOT NULL DEFAULT '',
                    seller TEXT NOT NULL DEFAULT '',
                    rating REAL NOT NULL DEFAULT 0,
                    reviews INTEGER NOT NULL DEFAULT 0,
                    price TEXT NOT NULL DEFAULT '',
                    version TEXT NOT NULL DEFAULT '',
                    icon TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL DEFAULT '',
                    bundle_id TEXT NOT NULL DEFAULT '',
                    primary_genre TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL,
                    UNIQUE(project_id, track_id, country)
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

            # Safe migration for pre-multi-app databases.
            if "project_id" not in _table_columns(conn, "keyword_snapshots"):
                conn.execute(
                    "ALTER TABLE keyword_snapshots ADD COLUMN project_id INTEGER NOT NULL DEFAULT 1"
                )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_kw_project_country_time
                    ON keyword_snapshots(project_id, country, checked_at DESC)
                """
            )

            if "project_id" not in _table_columns(conn, "listings"):
                conn.executescript(
                    """
                    CREATE TABLE listings_new (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_id INTEGER NOT NULL DEFAULT 1,
                        platform TEXT NOT NULL,
                        locale TEXT NOT NULL,
                        title TEXT NOT NULL DEFAULT '',
                        short_desc TEXT NOT NULL DEFAULT '',
                        full_desc TEXT NOT NULL DEFAULT '',
                        release_notes TEXT NOT NULL DEFAULT '',
                        subtitle TEXT NOT NULL DEFAULT '',
                        keywords TEXT NOT NULL DEFAULT '',
                        target_keywords TEXT NOT NULL DEFAULT '',
                        updated_at TEXT NOT NULL,
                        UNIQUE(project_id, platform, locale)
                    );
                    INSERT INTO listings_new (
                        id, project_id, platform, locale, title, short_desc, full_desc,
                        release_notes, subtitle, keywords, target_keywords, updated_at
                    )
                    SELECT id, 1, platform, locale, title, short_desc, full_desc,
                           release_notes, subtitle, keywords, target_keywords, updated_at
                    FROM listings;
                    DROP TABLE listings;
                    ALTER TABLE listings_new RENAME TO listings;
                    """
                )

            if "project_id" not in _table_columns(conn, "rivals"):
                conn.executescript(
                    """
                    CREATE TABLE rivals_new (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_id INTEGER NOT NULL DEFAULT 1,
                        track_id INTEGER NOT NULL,
                        country TEXT NOT NULL DEFAULT 'us',
                        name TEXT NOT NULL DEFAULT '',
                        seller TEXT NOT NULL DEFAULT '',
                        rating REAL NOT NULL DEFAULT 0,
                        reviews INTEGER NOT NULL DEFAULT 0,
                        price TEXT NOT NULL DEFAULT '',
                        version TEXT NOT NULL DEFAULT '',
                        icon TEXT NOT NULL DEFAULT '',
                        url TEXT NOT NULL DEFAULT '',
                        bundle_id TEXT NOT NULL DEFAULT '',
                        primary_genre TEXT NOT NULL DEFAULT '',
                        updated_at TEXT NOT NULL,
                        UNIQUE(project_id, track_id, country)
                    );
                    INSERT INTO rivals_new (
                        id, project_id, track_id, country, name, seller, rating,
                        reviews, price, version, icon, url, bundle_id, primary_genre, updated_at
                    )
                    SELECT id, 1, track_id, country, name, seller, rating,
                           reviews, price, version, icon, url, bundle_id, primary_genre, updated_at
                    FROM rivals;
                    DROP TABLE rivals;
                    ALTER TABLE rivals_new RENAME TO rivals;
                    """
                )

            # Seed initial project 1 smartly based on existing listings.
            project_count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            if project_count == 0:
                now = _now_iso()
                pkg_row = conn.execute(
                    "SELECT value FROM settings WHERE key = 'gplay_package'"
                ).fetchone()
                pkg_val = str(pkg_row[0]).strip() if pkg_row and pkg_row[0] else ""
                first_listing = conn.execute(
                    "SELECT title FROM listings ORDER BY id ASC LIMIT 1"
                ).fetchone()
                if first_listing and first_listing[0]:
                    raw_title = str(first_listing[0]).split(":")[0].split("-")[0].strip()
                    default_name = raw_title or "Default App"
                else:
                    default_name = "FocusPulse"
                conn.execute(
                    "INSERT INTO projects (id, name, package_name, created_at) VALUES (1, ?, ?, ?)",
                    (default_name, pkg_val, now),
                )

            count_listings = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
            if count_listings == 0:
                now = _now_iso()
                pid = self._default_project_id_locked(conn)
                for item in _SEED_GOOGLE_PLAY_LISTINGS:
                    conn.execute(
                        """
                        INSERT INTO listings
                            (project_id, platform, locale, title, short_desc, full_desc,
                             release_notes, subtitle, keywords, target_keywords, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, '', '', ?, ?)
                        """,
                        (
                            pid,
                            item["platform"],
                            item["locale"],
                            item["title"],
                            item["short_desc"],
                            item["full_desc"],
                            item["release_notes"],
                            item["target_keywords"],
                            now,
                        ),
                    )
                conn.execute(
                    """
                    INSERT INTO listings
                        (project_id, platform, locale, title, short_desc, full_desc,
                         release_notes, subtitle, keywords, target_keywords, updated_at)
                    VALUES (?, 'app_store', 'en-US', ?, '', '', '', ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        "FocusPulse: Focus & Habits",
                        "Pomodoro Timer & Daily Planner",
                        "pomodoro,habit,tracker,focus,timer,planner,routine,study,work,tasks,checklist,goals",
                        "focus timer, habit tracker, pomodoro, daily planner",
                        now,
                    ),
                )

            conn.commit()

    # --- Projects ---

    def list_projects(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT p.id, p.name, p.package_name, p.created_at,
                       (SELECT COUNT(*) FROM keyword_snapshots k WHERE k.project_id = p.id) AS keyword_count,
                       (SELECT COUNT(*) FROM listings l WHERE l.project_id = p.id) AS listing_count,
                       (SELECT COUNT(*) FROM rivals r WHERE r.project_id = p.id) AS rival_count
                FROM projects p
                ORDER BY p.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def create_project(self, name: str, package_name: str = "") -> dict[str, Any]:
        clean_name = str(name or "").strip()
        if not clean_name:
            raise ValueError("Project name is required.")
        clean_pkg = str(package_name or "").strip()
        now = _now_iso()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO projects (name, package_name, created_at) VALUES (?, ?, ?)",
                (clean_name, clean_pkg, now),
            )
            pid = int(cur.lastrowid)
            # Create clean blank en-US drafts so Listings opens ready to edit.
            conn.execute(
                """
                INSERT INTO listings (project_id, platform, locale, title, updated_at)
                VALUES (?, 'google_play', 'en-US', ?, ?)
                """,
                (pid, clean_name[:30], now),
            )
            conn.execute(
                """
                INSERT INTO listings (project_id, platform, locale, title, updated_at)
                VALUES (?, 'app_store', 'en-US', ?, ?)
                """,
                (pid, clean_name[:30], now),
            )
            conn.commit()
            row = conn.execute(
                "SELECT id, name, package_name, created_at FROM projects WHERE id = ?",
                (pid,),
            ).fetchone()
            out = dict(row)
            out["keyword_count"] = 0
            out["listing_count"] = 2
            out["rival_count"] = 0
            return out

    def update_project(
        self,
        project_id: int,
        name: str | None = None,
        package_name: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT id, name, package_name, created_at FROM projects WHERE id = ?",
                (int(project_id),),
            ).fetchone()
            if not existing:
                return None
            new_name = str(name).strip() if name is not None else existing["name"]
            if not new_name:
                raise ValueError("Project name cannot be empty.")
            new_pkg = (
                str(package_name).strip()
                if package_name is not None
                else existing["package_name"]
            )
            conn.execute(
                "UPDATE projects SET name = ?, package_name = ? WHERE id = ?",
                (new_name, new_pkg, int(project_id)),
            )
            conn.commit()
            row = conn.execute(
                "SELECT id, name, package_name, created_at FROM projects WHERE id = ?",
                (int(project_id),),
            ).fetchone()
            return dict(row)

    def delete_project(self, project_id: int) -> bool:
        with self._lock, self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            if total <= 1:
                raise ValueError("Cannot delete the last remaining app.")
            pid = int(project_id)
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (pid,))
            if cur.rowcount == 0:
                return False
            conn.execute("DELETE FROM keyword_snapshots WHERE project_id = ?", (pid,))
            conn.execute("DELETE FROM listings WHERE project_id = ?", (pid,))
            conn.execute("DELETE FROM rivals WHERE project_id = ?", (pid,))
            conn.commit()
            return True

    # --- Keywords ---

    def save_snapshot(self, item: dict[str, Any], project_id: int | None = None) -> int:
        with self._lock, self._connect() as conn:
            pid = self._resolve_project_id(conn, project_id if project_id is not None else item.get("project_id"))
            cur = conn.execute(
                """
                INSERT INTO keyword_snapshots (
                    project_id, keyword, country, demand_score, difficulty_score, opportunity_score,
                    autocomplete_rank, partial_hint_match, result_count,
                    top5_avg_reviews, top10_avg_reviews, top10_total_reviews,
                    title_matches, strong_incumbents, top_apps_json, suggestions_json, checked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    str(item.get("keyword", "")),
                    str(item.get("country", "us")),
                    int(item.get("demand_score", 0)),
                    int(item.get("difficulty_score", 0)),
                    int(item.get("opportunity_score", 0)),
                    item.get("autocomplete_rank"),
                    1 if item.get("partial_hint_match") else 0,
                    int(item.get("result_count", 0)),
                    int(item.get("top5_avg_reviews", 0)),
                    int(item.get("top10_avg_reviews", 0)),
                    int(item.get("top10_total_reviews", 0)),
                    int(item.get("title_matches", 0)),
                    int(item.get("strong_incumbents", 0)),
                    json.dumps(item.get("top_apps", [])),
                    json.dumps(item.get("suggestions", [])),
                    str(item.get("checked_at") or _now_iso()),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def _row_to_snapshot(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "keyword": row["keyword"],
            "country": row["country"],
            "demand_score": row["demand_score"],
            "difficulty_score": row["difficulty_score"],
            "opportunity_score": row["opportunity_score"],
            "autocomplete_rank": row["autocomplete_rank"],
            "partial_hint_match": bool(row["partial_hint_match"]),
            "result_count": row["result_count"],
            "top5_avg_reviews": row["top5_avg_reviews"],
            "top10_avg_reviews": row["top10_avg_reviews"],
            "top10_total_reviews": row["top10_total_reviews"],
            "title_matches": row["title_matches"],
            "strong_incumbents": row["strong_incumbents"],
            "top_apps": json.loads(row["top_apps_json"] or "[]"),
            "suggestions": json.loads(row["suggestions_json"] or "[]"),
            "checked_at": row["checked_at"],
        }

    def list_snapshots(
        self,
        country: str = "",
        search: str = "",
        limit: int = 300,
        project_id: int | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            pid = self._resolve_project_id(conn, project_id)
            clauses: list[str] = ["project_id = ?"]
            params: list[Any] = [pid]
            if country.strip():
                clauses.append("country = ?")
                params.append(country.strip().lower())
            if search.strip():
                clauses.append("LOWER(keyword) LIKE ?")
                params.append(f"%{search.strip().lower()}%")
            where = f"WHERE {' AND '.join(clauses)}"
            safe_limit = max(1, min(int(limit), 2000))
            params.append(safe_limit)
            rows = conn.execute(
                f"SELECT * FROM keyword_snapshots {where} ORDER BY checked_at DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
            return [self._row_to_snapshot(r) for r in rows]

    def delete_snapshot(self, snapshot_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM keyword_snapshots WHERE id = ?", (int(snapshot_id),))
            conn.commit()
            return cur.rowcount > 0

    def clear_snapshots(self, project_id: int | None = None) -> int:
        with self._lock, self._connect() as conn:
            pid = self._resolve_project_id(conn, project_id)
            cur = conn.execute("DELETE FROM keyword_snapshots WHERE project_id = ?", (pid,))
            conn.commit()
            return cur.rowcount

    # --- Listings ---

    def list_listings(self, platform: str = "", project_id: int | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            pid = self._resolve_project_id(conn, project_id)
            if platform.strip():
                rows = conn.execute(
                    "SELECT * FROM listings WHERE project_id = ? AND platform = ? ORDER BY locale ASC",
                    (pid, platform.strip()),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM listings WHERE project_id = ? ORDER BY platform ASC, locale ASC",
                    (pid,),
                ).fetchall()
            return [dict(r) for r in rows]

    def upsert_listing(self, data: dict[str, Any], project_id: int | None = None) -> dict[str, Any]:
        platform = str(data.get("platform") or "google_play").strip()
        locale = str(data.get("locale") or "en-US").strip()
        now = _now_iso()
        with self._lock, self._connect() as conn:
            pid = self._resolve_project_id(conn, project_id if project_id is not None else data.get("project_id"))
            conn.execute(
                """
                INSERT INTO listings (
                    project_id, platform, locale, title, short_desc, full_desc,
                    release_notes, subtitle, keywords, target_keywords, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, platform, locale) DO UPDATE SET
                    title = excluded.title,
                    short_desc = excluded.short_desc,
                    full_desc = excluded.full_desc,
                    release_notes = excluded.release_notes,
                    subtitle = excluded.subtitle,
                    keywords = excluded.keywords,
                    target_keywords = excluded.target_keywords,
                    updated_at = excluded.updated_at
                """,
                (
                    pid,
                    platform,
                    locale,
                    str(data.get("title") or ""),
                    str(data.get("short_desc") or ""),
                    str(data.get("full_desc") or ""),
                    str(data.get("release_notes") or ""),
                    str(data.get("subtitle") or ""),
                    str(data.get("keywords") or ""),
                    str(data.get("target_keywords") or ""),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM listings WHERE project_id = ? AND platform = ? AND locale = ?",
                (pid, platform, locale),
            ).fetchone()
            return dict(row)

    def delete_listing(self, listing_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM listings WHERE id = ?", (int(listing_id),))
            conn.commit()
            return cur.rowcount > 0

    # --- Rivals ---

    def list_rivals(self, project_id: int | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            pid = self._resolve_project_id(conn, project_id)
            rows = conn.execute(
                "SELECT * FROM rivals WHERE project_id = ? ORDER BY reviews DESC, name ASC",
                (pid,),
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_rival(self, data: dict[str, Any], project_id: int | None = None) -> dict[str, Any]:
        track_id = int(data["track_id"])
        country = str(data.get("country") or "us").strip().lower()
        now = _now_iso()
        with self._lock, self._connect() as conn:
            pid = self._resolve_project_id(conn, project_id if project_id is not None else data.get("project_id"))
            conn.execute(
                """
                INSERT INTO rivals (
                    project_id, track_id, country, name, seller, rating, reviews, price,
                    version, icon, url, bundle_id, primary_genre, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, track_id, country) DO UPDATE SET
                    name = excluded.name,
                    seller = excluded.seller,
                    rating = excluded.rating,
                    reviews = excluded.reviews,
                    price = excluded.price,
                    version = excluded.version,
                    icon = excluded.icon,
                    url = excluded.url,
                    bundle_id = excluded.bundle_id,
                    primary_genre = excluded.primary_genre,
                    updated_at = excluded.updated_at
                """,
                (
                    pid,
                    track_id,
                    country,
                    str(data.get("name") or ""),
                    str(data.get("seller") or ""),
                    float(data.get("rating") or 0.0),
                    int(data.get("reviews") or 0),
                    str(data.get("price") or ""),
                    str(data.get("version") or ""),
                    str(data.get("icon") or ""),
                    str(data.get("url") or ""),
                    str(data.get("bundle_id") or ""),
                    str(data.get("primary_genre") or ""),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM rivals WHERE project_id = ? AND track_id = ? AND country = ?",
                (pid, track_id, country),
            ).fetchone()
            return dict(row)

    def delete_rival(self, rival_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM rivals WHERE id = ?", (int(rival_id),))
            conn.commit()
            return cur.rowcount > 0

    # --- Settings ---

    def get_settings(self) -> dict[str, str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {r["key"]: r["value"] for r in rows}

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(key), str(value)),
            )
            conn.commit()
