"""Google Play and Apple App Store listing ASO analyzers."""

from __future__ import annotations

import re
from typing import Any

_STOP_WORDS = {
    "a", "an", "and", "or", "the", "for", "of", "to", "in", "on", "with",
    "by", "is", "it", "as", "at", "be", "my", "no", "up", "vs", "de", "en",
    "het", "een", "van", "voor", "der", "die", "das", "und", "für", "mit",
    "zu", "in", "auf", "bei", "von", "je", "op", "met",
}

_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")
_TOKEN_RE = re.compile(r"[a-zA-Z0-9\u00c0-\u024f]+")


def _is_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text))


def _latin_tokens(text: str) -> list[str]:
    return [
        t.lower()
        for t in _TOKEN_RE.findall(text)
        if len(t) >= 2 and t.lower() not in _STOP_WORDS
    ]


def _count_occurrences(haystack: str, needle: str) -> int:
    if not haystack or not needle:
        return 0
    if _is_cjk(needle):
        return haystack.lower().count(needle.lower())
    pattern = r"\b" + re.escape(needle.strip().lower()) + r"\b"
    matches = re.findall(pattern, haystack.lower())
    if matches:
        return len(matches)
    return haystack.lower().count(needle.strip().lower())


def _limit_info(value: str, limit: int) -> dict[str, Any]:
    length = len(value)
    return {
        "length": length,
        "limit": limit,
        "remaining": limit - length,
        "over_limit": length > limit,
        "pct": round(length / limit * 100, 1) if limit else 0.0,
    }


def analyze_google_play(
    title: str = "",
    short_desc: str = "",
    full_desc: str = "",
    release_notes: str = "",
    target_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Validate Google Play character limits, above-the-fold preview, density, and waste."""
    title = title or ""
    short_desc = short_desc or ""
    full_desc = full_desc or ""
    release_notes = release_notes or ""
    targets = [str(k).strip() for k in (target_keywords or []) if str(k).strip()]

    word_tokens = _TOKEN_RE.findall(full_desc)
    word_count = len(word_tokens)
    full_is_cjk = _is_cjk(full_desc)

    title_tokens = set(_latin_tokens(title))
    short_tokens = set(_latin_tokens(short_desc))
    wasted_overlap = sorted(title_tokens & short_tokens)

    keyword_stats: list[dict[str, Any]] = []
    stuffing_warnings: list[str] = []

    for kw in targets:
        in_title = _count_occurrences(title, kw)
        in_short = _count_occurrences(short_desc, kw)
        in_full = _count_occurrences(full_desc, kw)
        in_fold = _count_occurrences(full_desc[:167], kw)

        kw_words = max(1, len(_TOKEN_RE.findall(kw))) if not _is_cjk(kw) else 1
        if _is_cjk(kw) or full_is_cjk:
            density = round((in_full * len(kw)) / max(1, len(full_desc)) * 100, 2)
            stuffed = in_full > 14 and len(full_desc) < 1500
        else:
            density = round((in_full * kw_words) / max(1, word_count) * 100, 2)
            stuffed = in_full >= 3 and density > 3.5

        if stuffed:
            stuffing_warnings.append(
                f'"{kw}" appears {in_full}x ({density}%) — risk of keyword stuffing.'
            )

        keyword_stats.append(
            {
                "keyword": kw,
                "in_title": in_title,
                "in_short": in_short,
                "in_fold_167": in_fold,
                "in_full": in_full,
                "density_pct": density,
                "stuffing_warning": stuffed,
            }
        )

    score = 100
    for field_name, val, lim in [
        ("title", title, 30),
        ("short_desc", short_desc, 80),
        ("full_desc", full_desc, 4000),
        ("release_notes", release_notes, 500),
    ]:
        if len(val) > lim:
            score -= 20
        elif field_name in ("title", "short_desc") and len(val) < int(lim * 0.65):
            score -= 5
    score -= min(20, len(wasted_overlap) * 4)
    score -= min(20, len(stuffing_warnings) * 10)
    if targets:
        missing_primary = sum(
            1 for k in keyword_stats[:3] if k["in_title"] == 0 and k["in_short"] == 0
        )
        score -= missing_primary * 6
    score = max(0, min(100, score))

    return {
        "platform": "google_play",
        "score": score,
        "limits": {
            "title": _limit_info(title, 30),
            "short_desc": _limit_info(short_desc, 80),
            "full_desc": _limit_info(full_desc, 4000),
            "release_notes": _limit_info(release_notes, 500),
        },
        "above_fold_167": full_desc[:167],
        "word_count": word_count,
        "wasted_overlap": wasted_overlap,
        "keyword_stats": keyword_stats,
        "stuffing_warnings": stuffing_warnings,
    }


def analyze_app_store(
    title: str = "",
    subtitle: str = "",
    keywords: str = "",
    target_keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Validate Apple App Store limits (30/30/100), duplicate tokens, and comma spacing."""
    title = title or ""
    subtitle = subtitle or ""
    keywords = keywords or ""
    targets = [str(k).strip() for k in (target_keywords or []) if str(k).strip()]

    title_toks = _latin_tokens(title)
    subtitle_toks = _latin_tokens(subtitle)
    kw_raw_parts = [p.strip() for p in keywords.split(",") if p.strip()]
    kw_toks = [t for p in kw_raw_parts for t in _latin_tokens(p)]

    title_set = set(title_toks)
    sub_set = set(subtitle_toks)
    kw_set = set(kw_toks)

    seen_in_kw: set[str] = set()
    dup_within_kw: list[str] = []
    for t in kw_toks:
        if t in seen_in_kw and t not in dup_within_kw:
            dup_within_kw.append(t)
        seen_in_kw.add(t)

    duplicates = sorted(
        (title_set & sub_set)
        | (title_set & kw_set)
        | (sub_set & kw_set)
        | set(dup_within_kw)
    )
    spaces_after_comma = bool(re.search(r",\s+", keywords))

    combined_index = f"{title} {subtitle} {' '.join(kw_raw_parts)}".lower()
    target_coverage = []
    for kw in targets:
        if _is_cjk(kw):
            covered = kw.lower() in combined_index
        else:
            toks = _latin_tokens(kw)
            covered = all(t in (title_set | sub_set | kw_set) for t in toks) if toks else False
        target_coverage.append({"keyword": kw, "covered": covered})

    score = 100
    for val, lim in [(title, 30), (subtitle, 30), (keywords, 100)]:
        if len(val) > lim:
            score -= 22
    score -= min(25, len(duplicates) * 5)
    if spaces_after_comma:
        score -= 8
    if targets:
        uncovered = sum(1 for item in target_coverage if not item["covered"])
        score -= min(20, uncovered * 4)
    score = max(0, min(100, score))

    return {
        "platform": "app_store",
        "score": score,
        "limits": {
            "title": _limit_info(title, 30),
            "subtitle": _limit_info(subtitle, 30),
            "keywords": _limit_info(keywords, 100),
        },
        "duplicate_tokens": duplicates,
        "spaces_after_comma": spaces_after_comma,
        "keyword_count": len(kw_raw_parts),
        "target_coverage": target_coverage,
    }
