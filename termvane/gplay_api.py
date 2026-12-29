"""Optional official Google Play Developer API (androidpublisher v3) wrapper."""

from __future__ import annotations

import importlib.util
import os
from typing import Any

_SCOPES = ["https://www.googleapis.com/auth/androidpublisher"]


def is_available() -> bool:
    """Return True only when optional Google API Python client libs are installed."""
    return (
        importlib.util.find_spec("googleapiclient") is not None
        and importlib.util.find_spec("google.oauth2") is not None
    )


def status(settings: dict[str, str]) -> dict[str, Any]:
    sa_path = (settings.get("gplay_sa_path") or "").strip()
    package_name = (settings.get("gplay_package") or "").strip()
    libs_ok = is_available()
    key_exists = bool(sa_path and os.path.isfile(os.path.expanduser(sa_path)))
    return {
        "libs_installed": libs_ok,
        "sa_path": sa_path,
        "sa_file_exists": key_exists,
        "package_name": package_name,
        "ready": libs_ok and key_exists and bool(package_name),
        "install_hint": "pip install -r requirements-gplay.txt",
    }


def _build_service(sa_path: str) -> tuple[Any | None, str | None]:
    if not is_available():
        return None, (
            "Optional Google API libraries are not installed. "
            "Run: pip install -r requirements-gplay.txt"
        )
    expanded = os.path.expanduser((sa_path or "").strip())
    if not expanded or not os.path.isfile(expanded):
        return None, "Service Account JSON file not found. Check the path in settings."
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(
            expanded, scopes=_SCOPES
        )
        service = build("androidpublisher", "v3", credentials=creds, cache_discovery=False)
        return service, None
    except Exception as exc:
        return None, f"Failed to initialize Google Play API client: {exc}"


def pull_listings(sa_path: str, package_name: str) -> dict[str, Any]:
    """Fetch all published store listings from Google Play Developer API."""
    service, err = _build_service(sa_path)
    if err or service is None:
        return {"ok": False, "error": err or "Service unavailable"}
    pkg = (package_name or "").strip()
    if not pkg:
        return {"ok": False, "error": "Package name is required."}

    try:
        edits = service.edits()
        edit_id = edits.insert(packageName=pkg, body={}).execute()["id"]
        try:
            resp = edits.listings().list(packageName=pkg, editId=edit_id).execute()
            listings = resp.get("listings", [])
            return {"ok": True, "package_name": pkg, "listings": listings}
        finally:
            try:
                edits.delete(packageName=pkg, editId=edit_id).execute()
            except Exception:
                pass
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def push_listing(
    sa_path: str,
    package_name: str,
    locale: str,
    title: str,
    short_desc: str,
    full_desc: str,
) -> dict[str, Any]:
    """Update a single locale listing via Google Play Developer API."""
    service, err = _build_service(sa_path)
    if err or service is None:
        return {"ok": False, "error": err or "Service unavailable"}
    pkg = (package_name or "").strip()
    if not pkg or not locale:
        return {"ok": False, "error": "Package name and locale are required."}
    if len(title) > 30 or len(short_desc) > 80 or len(full_desc) > 4000:
        return {"ok": False, "error": "Listing exceeds Google Play character limits (30/80/4000)."}

    try:
        edits = service.edits()
        edit_id = edits.insert(packageName=pkg, body={}).execute()["id"]
        body = {
            "language": locale,
            "title": title,
            "shortDescription": short_desc,
            "fullDescription": full_desc,
        }
        updated = edits.listings().update(
            packageName=pkg,
            editId=edit_id,
            language=locale,
            body=body,
        ).execute()
        edits.commit(packageName=pkg, editId=edit_id).execute()
        return {"ok": True, "package_name": pkg, "locale": locale, "listing": updated}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fetch_reviews(
    sa_path: str,
    package_name: str,
    max_results: int = 30,
) -> dict[str, Any]:
    """Fetch recent user reviews from Google Play Developer API."""
    service, err = _build_service(sa_path)
    if err or service is None:
        return {"ok": False, "error": err or "Service unavailable"}
    pkg = (package_name or "").strip()
    if not pkg:
        return {"ok": False, "error": "Package name is required."}

    try:
        safe_max = max(1, min(int(max_results), 100))
        resp = service.reviews().list(packageName=pkg, maxResults=safe_max).execute()
        reviews = []
        for item in resp.get("reviews", []):
            comments = item.get("comments", [])
            user_comment = comments[0].get("userComment", {}) if comments else {}
            reviews.append(
                {
                    "reviewId": item.get("reviewId"),
                    "author": item.get("authorName", "Anonymous"),
                    "rating": user_comment.get("starRating"),
                    "text": user_comment.get("text", ""),
                    "language": user_comment.get("reviewerLanguage", ""),
                    "appVersion": user_comment.get("appVersionName", ""),
                    "device": user_comment.get("device", ""),
                }
            )
        return {"ok": True, "package_name": pkg, "reviews": reviews}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
