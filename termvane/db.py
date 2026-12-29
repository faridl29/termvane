"""SQLite persistence layer with clean generic starter listing drafts."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from datetime import datetime, timezone
from typing import Any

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


class ASODatabase:
    """Thread-safe SQLite wrapper using WAL mode."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or default_db_path()
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._lock = threading.Lock()
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS keyword_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                CREATE INDEX IF NOT EXISTS idx_kw_country_time
                    ON keyword_snapshots(country, checked_at DESC);

                CREATE TABLE IF NOT EXISTS listings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                    UNIQUE(platform, locale)
                );

                CREATE TABLE IF NOT EXISTS rivals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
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
                    UNIQUE(track_id, country)
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

            count_listings = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
            if count_listings == 0:
                now = _now_iso()
                for item in _SEED_GOOGLE_PLAY_LISTINGS:
                    conn.execute(
                        """
                        INSERT INTO listings
                            (platform, locale, title, short_desc, full_desc, release_notes,
                             subtitle, keywords, target_keywords, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, '', '', ?, ?)
                        """,
                        (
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
                        (platform, locale, title, short_desc, full_desc, release_notes,
                         subtitle, keywords, target_keywords, updated_at)
                    VALUES ('app_store', 'en-US', ?, '', '', '', ?, ?, ?, ?)
                    """,
                    (
                        "FocusPulse: Focus & Habits",
                        "Pomodoro Timer & Daily Planner",
                        "pomodoro,habit,tracker,focus,timer,planner,routine,study,work,tasks,checklist,goals",
                        "focus timer, habit tracker, pomodoro, daily planner",
                        now,
                    ),
                )

            conn.commit()

    def save_snapshot(self, item: dict[str, Any]) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO keyword_snapshots (
                    keyword, country, demand_score, difficulty_score, opportunity_score,
                    autocomplete_rank, partial_hint_match, result_count,
                    top5_avg_reviews, top10_avg_reviews, top10_total_reviews,
                    title_matches, strong_incumbents, top_apps_json, suggestions_json, checked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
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
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if country.strip():
            clauses.append("country = ?")
            params.append(country.strip().lower())
        if search.strip():
            clauses.append("LOWER(keyword) LIKE ?")
            params.append(f"%{search.strip().lower()}%")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        safe_limit = max(1, min(int(limit), 2000))
        params.append(safe_limit)
        with self._lock, self._connect() as conn:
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

    def clear_snapshots(self) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM keyword_snapshots")
            conn.commit()
            return cur.rowcount

    def list_listings(self, platform: str = "") -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if platform.strip():
                rows = conn.execute(
                    "SELECT * FROM listings WHERE platform = ? ORDER BY locale ASC",
                    (platform.strip(),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM listings ORDER BY platform ASC, locale ASC"
                ).fetchall()
            return [dict(r) for r in rows]

    def upsert_listing(self, data: dict[str, Any]) -> dict[str, Any]:
        platform = str(data.get("platform") or "google_play").strip()
        locale = str(data.get("locale") or "en-US").strip()
        now = _now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO listings (
                    platform, locale, title, short_desc, full_desc, release_notes,
                    subtitle, keywords, target_keywords, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(platform, locale) DO UPDATE SET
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
                "SELECT * FROM listings WHERE platform = ? AND locale = ?",
                (platform, locale),
            ).fetchone()
            return dict(row)

    def delete_listing(self, listing_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM listings WHERE id = ?", (int(listing_id),))
            conn.commit()
            return cur.rowcount > 0

    def list_rivals(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM rivals ORDER BY reviews DESC, name ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_rival(self, data: dict[str, Any]) -> dict[str, Any]:
        track_id = int(data["track_id"])
        country = str(data.get("country") or "us").strip().lower()
        now = _now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO rivals (
                    track_id, country, name, seller, rating, reviews, price,
                    version, icon, url, bundle_id, primary_genre, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(track_id, country) DO UPDATE SET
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
                "SELECT * FROM rivals WHERE track_id = ? AND country = ?",
                (track_id, country),
            ).fetchone()
            return dict(row)

    def delete_rival(self, rival_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM rivals WHERE id = ?", (int(rival_id),))
            conn.commit()
            return cur.rowcount > 0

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
