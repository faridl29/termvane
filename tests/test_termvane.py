"""Unit and HTTP integration tests for Termvane."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

from termvane import __version__, apple_api, cli, db as db_mod, optimizer
from termvane.db import ASODatabase
from termvane.server import create_server


class AppleScoringTests(unittest.TestCase):
    def test_score_keyword_bounds_and_monotonicity(self) -> None:
        weak_apps = [
            {"trackId": i, "trackName": f"Helper {i}", "averageUserRating": 3.8, "userRatingCount": 5}
            for i in range(5)
        ]
        strong_apps = [
            {"trackId": i, "trackName": f"Habit Tracker Pro {i}", "averageUserRating": 4.8, "userRatingCount": 50000}
            for i in range(10)
        ]

        easy = apple_api.score_keyword("habit tracker", weak_apps, ["habit tracker", "habit tracker daily"], country="us")
        hard = apple_api.score_keyword("habit tracker", strong_apps, ["unrelated"], country="us")

        for item in (easy, hard):
            self.assertGreaterEqual(item["demand_score"], 1)
            self.assertLessEqual(item["demand_score"], 100)
            self.assertGreaterEqual(item["difficulty_score"], 1)
            self.assertLessEqual(item["difficulty_score"], 100)
            self.assertGreaterEqual(item["opportunity_score"], 1)
            self.assertLessEqual(item["opportunity_score"], 100)

        self.assertEqual(easy["autocomplete_rank"], 1)
        self.assertGreater(hard["difficulty_score"], easy["difficulty_score"])
        self.assertEqual(hard["title_matches"], 5)
        self.assertEqual(hard["strong_incumbents"], 5)


class OptimizerTests(unittest.TestCase):
    def test_google_play_limits_fold_and_stuffing(self) -> None:
        stuffed = " ".join(["focus"] * 20 + ["timer"] * 10)
        report = optimizer.analyze_google_play(
            title="A" * 35,
            short_desc="Focus timer for daily work",
            full_desc=stuffed,
            release_notes="OK",
            target_keywords=["focus", "timer"],
        )
        self.assertTrue(report["limits"]["title"]["over_limit"])
        self.assertEqual(report["limits"]["title"]["remaining"], -5)
        self.assertEqual(report["above_fold_167"], stuffed[:167])
        self.assertTrue(len(report["stuffing_warnings"]) >= 1)
        self.assertLess(report["score"], 80)

    def test_app_store_duplicates_and_limit(self) -> None:
        report = optimizer.analyze_app_store(
            title="FocusPulse: Focus Timer",
            subtitle="Focus Habit Planner",
            keywords="focus, habit, " + "x" * 100,
            target_keywords=["focus timer", "habit planner", "missingterm"],
        )
        self.assertTrue(report["limits"]["keywords"]["over_limit"])
        self.assertTrue(report["spaces_after_comma"])
        self.assertIn("focus", report["duplicate_tokens"])
        self.assertIn("habit", report["duplicate_tokens"])
        cov = {x["keyword"]: x["covered"] for x in report["target_coverage"]}
        self.assertTrue(cov["focus timer"])
        self.assertTrue(cov["habit planner"])
        self.assertFalse(cov["missingterm"])


class DatabaseAndServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp.name, "test.db")
        self.db = ASODatabase(db_path=self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_db_seeds_generic_starter_data_and_crud(self) -> None:
        gp_listings = self.db.list_listings(platform="google_play")
        ios_listings = self.db.list_listings(platform="app_store")
        self.assertEqual([x["locale"] for x in gp_listings], ["en-US"])
        self.assertEqual([x["locale"] for x in ios_listings], ["en-US"])
        self.assertEqual(self.db.list_rivals(), [])
        self.assertEqual(self.db.get_settings().get("gplay_package", ""), "")

        snap_id = self.db.save_snapshot(
            {
                "keyword": "habit tracker",
                "country": "us",
                "demand_score": 80,
                "difficulty_score": 30,
                "opportunity_score": 76,
                "autocomplete_rank": 1,
                "result_count": 20,
                "top5_avg_reviews": 120,
                "top10_total_reviews": 2400,
                "title_matches": 1,
                "strong_incumbents": 1,
                "top_apps": [{"name": "Sample Habit App", "reviews": 120}],
                "suggestions": ["habit tracker"],
            }
        )
        rows = self.db.list_snapshots(country="us", search="habit")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], snap_id)
        self.assertTrue(self.db.delete_snapshot(snap_id))
        self.assertEqual(len(self.db.list_snapshots()), 0)

    def test_multi_app_project_isolation(self) -> None:
        projects = self.db.list_projects()
        self.assertEqual(len(projects), 1)
        p1 = projects[0]["id"]

        p2 = self.db.create_project("HabitFlow", "com.example.habitflow")
        self.assertNotEqual(p1, p2["id"])

        self.db.save_snapshot(
            {
                "keyword": "app one kw",
                "country": "us",
                "demand_score": 70,
                "difficulty_score": 25,
                "opportunity_score": 72,
            },
            project_id=p1,
        )
        self.db.save_snapshot(
            {
                "keyword": "app two kw",
                "country": "us",
                "demand_score": 80,
                "difficulty_score": 30,
                "opportunity_score": 76,
            },
            project_id=p2["id"],
        )

        self.assertEqual([r["keyword"] for r in self.db.list_snapshots(project_id=p1)], ["app one kw"])
        self.assertEqual([r["keyword"] for r in self.db.list_snapshots(project_id=p2["id"])], ["app two kw"])

        self.db.upsert_listing(
            {"platform": "google_play", "locale": "en-US", "title": "App Two Title"},
            project_id=p2["id"],
        )
        p1_title = self.db.list_listings(platform="google_play", project_id=p1)[0]["title"]
        p2_title = self.db.list_listings(platform="google_play", project_id=p2["id"])[0]["title"]
        self.assertNotEqual(p1_title, p2_title)
        self.assertEqual(p2_title, "App Two Title")

        self.assertTrue(self.db.delete_project(p2["id"]))
        self.assertEqual(len(self.db.list_projects()), 1)
        with self.assertRaises(ValueError):
            self.db.delete_project(p1)

    def test_server_endpoints_with_mocked_apple_api(self) -> None:
        server = create_server(host="127.0.0.1", port=0, db=self.db)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("Termvane", r.read().decode("utf-8"))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/styles.css", timeout=5) as r:
                self.assertEqual(r.status, 200)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/app.js", timeout=5) as r:
                self.assertEqual(r.status, 200)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/favicon.svg", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("image/svg+xml", r.headers.get("Content-Type", ""))

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/listings?platform=google_play", timeout=5) as r:
                self.assertEqual(r.status, 200)
                data = json.loads(r.read().decode())
                self.assertEqual(len(data["items"]), 1)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/listings/export.md", timeout=5) as r:
                self.assertEqual(r.status, 200)
                md_text = r.read().decode()
                self.assertIn("# Termvane", md_text)

            fake_batch = [
                {
                    "keyword": f"kw-{i}",
                    "country": "us",
                    "demand_score": 60,
                    "difficulty_score": 20,
                    "opportunity_score": 70,
                    "autocomplete_rank": i,
                    "partial_hint_match": False,
                    "result_count": 10,
                    "top5_avg_reviews": 25,
                    "top10_avg_reviews": 30,
                    "top10_total_reviews": 300,
                    "title_matches": 1,
                    "strong_incumbents": 0,
                    "top_apps": [{"name": "Test App", "reviews": 25}],
                    "suggestions": [f"kw-{i}"],
                    "checked_at": "2026-12-29T00:00:00+00:00",
                }
                for i in range(1, 5)
            ]
            with mock.patch.object(apple_api, "analyze_batch", return_value=fake_batch):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/keywords/batch",
                    data=json.dumps({"keywords": ["kw-1", "kw-2", "kw-3", "kw-4"], "countries": ["us"]}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    res = json.loads(r.read().decode())
                    self.assertEqual(res["saved"], 4)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/keywords/export.csv", timeout=5) as r:
                csv_text = r.read().decode()
                self.assertIn("keyword,country,demand_score", csv_text)
                self.assertIn("kw-4", csv_text)

            with mock.patch.object(
                apple_api,
                "expand_autocomplete",
                return_value={"seed": "habit", "country": "us", "terms": ["habit tracker"], "groups": []},
            ):
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/autocomplete",
                    data=json.dumps({"seed": "habit", "country": "us", "alphabet": False}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    ac = json.loads(r.read().decode())
                    self.assertEqual(ac["terms"], ["habit tracker"])
        finally:
            server.shutdown()
            server.server_close()


class PackagingAndCliTests(unittest.TestCase):
    def test_default_db_path_env_source_and_frozen(self) -> None:
        with mock.patch.dict(os.environ, {"TERMVANE_DB": "~/custom-termvane/test.db"}, clear=False):
            self.assertEqual(
                db_mod.default_db_path(),
                os.path.expanduser("~/custom-termvane/test.db"),
            )

        clean_env = {k: v for k, v in os.environ.items() if k != "TERMVANE_DB"}
        with mock.patch.dict(os.environ, clean_env, clear=True):
            source_path = db_mod.default_db_path()
            self.assertTrue(source_path.endswith(os.path.join("data", "termvane.db")))

            with mock.patch.object(sys, "frozen", True, create=True):
                frozen_path = db_mod.default_db_path()
                self.assertTrue(frozen_path.endswith("termvane.db"))
                self.assertNotEqual(frozen_path, source_path)

    def test_cli_version_flag(self) -> None:
        stdout = io.StringIO()
        with mock.patch.object(sys, "stdout", stdout):
            with self.assertRaises(SystemExit) as ctx:
                cli.main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn(f"Termvane {__version__}", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
