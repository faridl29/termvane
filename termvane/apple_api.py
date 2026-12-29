"""Public Apple iTunes Search, Lookup, and Search Hints API client + scoring."""

from __future__ import annotations

import concurrent.futures
import json
import math
import plistlib
import string
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .storefronts import STOREFRONTS, normalize_country

_USER_AGENT = "Termvane/1.0 (Local ASO Research Tool)"
_TIMEOUT_SECONDS = 10


def _http_get_bytes(url: str, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {"User-Agent": _USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=_TIMEOUT_SECONDS) as resp:
        return resp.read()


def fetch_search_hints(term: str, country: str = "us") -> list[str]:
    """Fetch ordered autocomplete hints from Apple Search Hints plist endpoint."""
    code = normalize_country(country)
    sf = STOREFRONTS[code]["apple_storefront"]
    query = urllib.parse.urlencode({"clientApplication": "Software", "term": term})
    url = f"https://search.itunes.apple.com/WebObjects/MZSearchHints.woa/wa/hints?{query}"
    raw = _http_get_bytes(url, headers={"X-Apple-Store-Front": sf})
    parsed = plistlib.loads(raw)
    hints_raw = parsed.get("hints", []) if isinstance(parsed, dict) else []
    results: list[str] = []
    seen: set[str] = set()
    for item in hints_raw:
        if not isinstance(item, dict):
            continue
        t = str(item.get("term", "")).strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            results.append(t)
    return results


def fetch_itunes_search(
    term: str,
    country: str = "us",
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Fetch software search results from Apple's public iTunes Search API."""
    code = normalize_country(country)
    safe_limit = max(1, min(int(limit), 50))
    query = urllib.parse.urlencode(
        {
            "term": term,
            "country": code,
            "entity": "software",
            "limit": safe_limit,
        }
    )
    url = f"https://itunes.apple.com/search?{query}"
    raw = _http_get_bytes(url)
    payload = json.loads(raw.decode("utf-8"))
    results = payload.get("results", [])
    return [r for r in results if isinstance(r, dict)]


def fetch_itunes_lookup(track_id: int, country: str = "us") -> dict[str, Any] | None:
    """Lookup a single app by numeric App Store trackId."""
    code = normalize_country(country)
    query = urllib.parse.urlencode({"id": int(track_id), "country": code})
    url = f"https://itunes.apple.com/lookup?{query}"
    raw = _http_get_bytes(url)
    payload = json.loads(raw.decode("utf-8"))
    results = payload.get("results", [])
    if results and isinstance(results[0], dict):
        return results[0]
    return None


def _normalize_app(app: dict[str, Any]) -> dict[str, Any]:
    return {
        "trackId": app.get("trackId"),
        "name": str(app.get("trackName") or app.get("name") or ""),
        "seller": str(app.get("sellerName") or app.get("artistName") or ""),
        "rating": round(float(app.get("averageUserRating") or 0.0), 2),
        "reviews": int(app.get("userRatingCount") or 0),
        "price": str(app.get("formattedPrice") or ("Free" if (app.get("price") or 0) == 0 else app.get("price"))),
        "icon": str(app.get("artworkUrl100") or app.get("artworkUrl60") or ""),
        "version": str(app.get("version") or ""),
        "url": str(app.get("trackViewUrl") or ""),
        "bundleId": str(app.get("bundleId") or ""),
        "primaryGenre": str(app.get("primaryGenreName") or ""),
    }


def _clamp_score(value: float) -> int:
    return max(1, min(100, int(round(value))))


def score_keyword(
    keyword: str,
    apps: list[dict[str, Any]],
    hints: list[str],
    country: str = "us",
) -> dict[str, Any]:
    """Compute transparent Demand, Difficulty, and Opportunity scores (1-100)."""
    kw_clean = keyword.strip()
    kw_lower = kw_clean.lower()

    autocomplete_rank: int | None = None
    partial_hint_match = False
    for idx, h in enumerate(hints, start=1):
        hl = h.strip().lower()
        if hl == kw_lower:
            autocomplete_rank = idx
            break
        if kw_lower in hl:
            partial_hint_match = True

    top5 = apps[:5]
    top10 = apps[:10]

    top5_reviews = [int(a.get("userRatingCount") or 0) for a in top5]
    top10_reviews = [int(a.get("userRatingCount") or 0) for a in top10]
    top5_avg_reviews = int(round(sum(top5_reviews) / len(top5_reviews))) if top5_reviews else 0
    top10_avg_reviews = int(round(sum(top10_reviews) / len(top10_reviews))) if top10_reviews else 0
    top10_total_reviews = sum(top10_reviews)

    title_matches = sum(
        1 for a in top5 if kw_lower and kw_lower in str(a.get("trackName") or "").lower()
    )
    strong_incumbents = sum(
        1
        for a in top5
        if float(a.get("averageUserRating") or 0.0) >= 4.5
        and int(a.get("userRatingCount") or 0) >= 100
    )

    if autocomplete_rank == 1:
        hint_points = 45
    elif autocomplete_rank is not None and 2 <= autocomplete_rank <= 3:
        hint_points = 35
    elif autocomplete_rank is not None and 4 <= autocomplete_rank <= 6:
        hint_points = 25
    elif autocomplete_rank is not None and 7 <= autocomplete_rank <= 10:
        hint_points = 15
    elif partial_hint_match:
        hint_points = 10
    else:
        hint_points = 0

    demand_score = _clamp_score(
        hint_points
        + min(20, round(len(apps) * 0.8))
        + min(35, round(math.log10(max(1, top10_total_reviews)) * 7))
    )
    difficulty_score = _clamp_score(
        min(55, round(math.log10(max(1, top5_avg_reviews)) * 12.5))
        + title_matches * 7
        + strong_incumbents * 2
    )
    opportunity_score = _clamp_score(demand_score * 0.55 + (100 - difficulty_score) * 0.45)

    return {
        "keyword": kw_clean,
        "country": normalize_country(country),
        "demand_score": demand_score,
        "difficulty_score": difficulty_score,
        "opportunity_score": opportunity_score,
        "autocomplete_rank": autocomplete_rank,
        "partial_hint_match": partial_hint_match,
        "result_count": len(apps),
        "top5_avg_reviews": top5_avg_reviews,
        "top10_avg_reviews": top10_avg_reviews,
        "top10_total_reviews": top10_total_reviews,
        "title_matches": title_matches,
        "strong_incumbents": strong_incumbents,
        "top_apps": [_normalize_app(a) for a in top10],
        "suggestions": hints[:10],
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def analyze_keyword(keyword: str, country: str = "us") -> dict[str, Any]:
    """Fetch live Apple Search + Hints data for one keyword and return scored result."""
    kw = keyword.strip()
    code = normalize_country(country)
    if not kw:
        return {"keyword": kw, "country": code, "error": "Empty keyword"}

    errors: list[str] = []
    apps: list[dict[str, Any]] = []
    hints: list[str] = []

    try:
        apps = fetch_itunes_search(kw, country=code, limit=25)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        errors.append(f"iTunes Search error: {exc}")

    try:
        hints = fetch_search_hints(kw, country=code)
    except (urllib.error.URLError, TimeoutError, plistlib.InvalidFileException, ValueError) as exc:
        errors.append(f"Search Hints error: {exc}")

    if not apps and not hints and errors:
        return {
            "keyword": kw,
            "country": code,
            "error": "; ".join(errors),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    scored = score_keyword(kw, apps, hints, country=code)
    if errors:
        scored["warning"] = "; ".join(errors)
    return scored


def analyze_batch(
    keywords: list[str],
    countries: list[str],
    max_workers: int = 5,
) -> list[dict[str, Any]]:
    """Run an unlimited deduplicated keyword x country batch concurrently."""
    seen_kw: set[str] = set()
    clean_keywords: list[str] = []
    for raw in keywords:
        kw = str(raw).strip()
        if not kw:
            continue
        key = kw.lower()
        if key not in seen_kw:
            seen_kw.add(key)
            clean_keywords.append(kw)

    seen_c: set[str] = set()
    clean_countries: list[str] = []
    for raw_c in countries:
        c = normalize_country(str(raw_c))
        if c not in seen_c:
            seen_c.add(c)
            clean_countries.append(c)

    if not clean_countries:
        clean_countries = ["us"]

    tasks = [(kw, c) for c in clean_countries for kw in clean_keywords]
    if not tasks:
        return []

    workers = max(1, min(int(max_workers), len(tasks)))
    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {
            pool.submit(analyze_keyword, kw, c): (kw, c) for kw, c in tasks
        }
        for fut in concurrent.futures.as_completed(future_map):
            kw, c = future_map[fut]
            try:
                results.append(fut.result())
            except Exception as exc:
                results.append(
                    {
                        "keyword": kw,
                        "country": c,
                        "error": str(exc),
                        "checked_at": datetime.now(timezone.utc).isoformat(),
                    }
                )

    results.sort(
        key=lambda r: (
            0 if "error" not in r else 1,
            -int(r.get("opportunity_score") or 0),
            -int(r.get("demand_score") or 0),
            str(r.get("keyword") or "").lower(),
        )
    )
    return results


def expand_autocomplete(
    seed: str,
    country: str = "us",
    include_alphabet: bool = False,
    max_workers: int = 6,
) -> dict[str, Any]:
    """Fetch base autocomplete hints and optional a-z suffix expansions."""
    clean_seed = seed.strip()
    code = normalize_country(country)
    if not clean_seed:
        return {"seed": "", "country": code, "terms": [], "groups": []}

    queries = [clean_seed]
    if include_alphabet:
        queries.extend(f"{clean_seed} {ch}" for ch in string.ascii_lowercase)

    groups: list[dict[str, Any]] = []
    seen_terms: set[str] = set()
    all_terms: list[str] = []

    def _run(q: str) -> tuple[str, list[str], str | None]:
        try:
            return q, fetch_search_hints(q, country=code), None
        except Exception as exc:
            return q, [], str(exc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(queries)))) as pool:
        ordered = list(pool.map(_run, queries))

    for q, hints, err in ordered:
        new_terms = []
        for h in hints:
            hl = h.lower()
            if hl not in seen_terms:
                seen_terms.add(hl)
                all_terms.append(h)
                new_terms.append(h)
        groups.append({"query": q, "hints": hints, "new_count": len(new_terms), "error": err})

    return {
        "seed": clean_seed,
        "country": code,
        "include_alphabet": bool(include_alphabet),
        "total_unique": len(all_terms),
        "terms": all_terms,
        "groups": groups,
    }
