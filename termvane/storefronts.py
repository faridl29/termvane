"""Storefront metadata and generic starter keyword packs."""

from __future__ import annotations

STOREFRONTS: dict[str, dict[str, str]] = {
    "us": {
        "code": "us",
        "name": "United States",
        "apple_storefront": "143441-1,29",
        "default_locale": "en-US",
    },
    "gb": {
        "code": "gb",
        "name": "United Kingdom",
        "apple_storefront": "143444-2,29",
        "default_locale": "en-GB",
    },
    "de": {
        "code": "de",
        "name": "Germany",
        "apple_storefront": "143443-4,29",
        "default_locale": "de-DE",
    },
    "nl": {
        "code": "nl",
        "name": "Netherlands",
        "apple_storefront": "143452-1,29",
        "default_locale": "nl-NL",
    },
    "jp": {
        "code": "jp",
        "name": "Japan",
        "apple_storefront": "143462-9,29",
        "default_locale": "ja-JP",
    },
    "id": {
        "code": "id",
        "name": "Indonesia",
        "apple_storefront": "143476-1,29",
        "default_locale": "id-ID",
    },
    "au": {
        "code": "au",
        "name": "Australia",
        "apple_storefront": "143460-1,29",
        "default_locale": "en-AU",
    },
    "ca": {
        "code": "ca",
        "name": "Canada",
        "apple_storefront": "143455-1,29",
        "default_locale": "en-CA",
    },
    "fr": {
        "code": "fr",
        "name": "France",
        "apple_storefront": "143442-3,29",
        "default_locale": "fr-FR",
    },
    "es": {
        "code": "es",
        "name": "Spain",
        "apple_storefront": "143454-1,29",
        "default_locale": "es-ES",
    },
}

STARTER_PRESET_KEYWORDS: dict[str, list[str]] = {
    "us": [
        "habit tracker",
        "focus timer",
        "pomodoro timer",
        "daily planner",
        "offline notes",
        "expense tracker",
        "task manager",
        "budget planner",
    ],
    "gb": [
        "habit tracker",
        "focus timer",
        "pomodoro timer",
        "daily planner",
        "budget planner",
        "expense tracker",
        "offline notes",
        "revision timer",
    ],
    "de": [
        "gewohnheiten tracker",
        "fokus timer",
        "pomodoro timer",
        "tagesplaner",
        "haushaltsbuch",
        "notizen offline",
        "aufgabenplaner",
        "lern timer",
    ],
    "nl": [
        "gewoonte tracker",
        "focus timer",
        "pomodoro timer",
        "dagplanner",
        "huishoudboekje",
        "notities offline",
        "takenlijst",
        "studie timer",
    ],
    "jp": [
        "習慣化",
        "集中タイマー",
        "ポモドーロ",
        "デイリープランナー",
        "オフラインメモ",
        "家計簿",
        "タスク管理",
        "勉強タイマー",
    ],
    "id": [
        "pelacak kebiasaan",
        "timer fokus",
        "pomodoro timer",
        "perencana harian",
        "catatan offline",
        "pencatat keuangan",
        "manajemen tugas",
        "timer belajar",
    ],
}


def normalize_country(country: str) -> str:
    code = (country or "us").strip().lower()
    return code if code in STOREFRONTS else "us"
