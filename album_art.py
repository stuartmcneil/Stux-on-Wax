#!/usr/bin/env python3
"""
Stux on Wax — album artwork links
=================================
Looks albums up in Apple's iTunes Search API (free, no key) and returns a 600px artwork URL
that a public web page is allowed to hot-link. Results are cached in art_cache.json so each
album is looked up once. Used by plex_to_stux.py (featured strips) and wishlist.py.

Apple allows roughly 20 lookups a minute, so new albums are fetched at ~3 s each.
"""
import json, re, time, sys
from pathlib import Path

try:
    import requests
except ImportError:
    sys.exit("pip install requests")

HERE = Path(__file__).resolve().parent
CACHE = HERE / "art_cache.json"
_cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def _clean(s):
    s = re.sub(r"\[.*?\]|\(.*?\)", " ", s or "")                 # [2003 Remaster], (Disc 1)
    s = re.sub(r"\b(disc|cd)\s*\d+\b|\b\d+lp\b|\bexplicit\b", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def artwork_url(artist, title, size=600):
    """Return an https artwork URL or None. Cached."""
    key = f"{artist}|{title}".lower()
    if key in _cache:
        return _cache[key] or None
    url = None
    try:
        term = f"{_clean(artist)} {_clean(title)}"
        r = requests.get("https://itunes.apple.com/search",
                         params={"term": term, "entity": "album", "limit": 8, "country": "gb"},
                         headers={"User-Agent": "StuxOnWax/1.0"}, timeout=20)
        if r.status_code == 403 or r.status_code == 429:
            time.sleep(20); r = requests.get(r.url, timeout=20)
        hits = r.json().get("results", []) if r.ok else []
        want_a, want_t = _norm(_clean(artist)), _norm(_clean(title))
        best, best_score = None, 0
        for h in hits:
            a, t = _norm(h.get("artistName")), _norm(h.get("collectionName"))
            score = (2 if want_a and (want_a in a or a in want_a) else 0) + (2 if want_t and (want_t in t or t in want_t) else 0)
            if score > best_score:
                best, best_score = h, score
        if best and best_score >= 3 and best.get("artworkUrl100"):
            url = best["artworkUrl100"].replace("100x100bb", f"{size}x{size}bb")
    except Exception as e:
        print(f"    artwork lookup failed for {artist} – {title}: {e}")
        return None            # don't cache a network failure
    _cache[key] = url or ""
    CACHE.write_text(json.dumps(_cache, ensure_ascii=False, indent=0), encoding="utf-8")
    time.sleep(3.1)
    return url


def fill(items, artist_key="artist", title_key="title", out_key="artUrl"):
    """Add artUrl to each dict in items (in place). Prints a one-line summary."""
    new = found = 0
    for it in items:
        k = f"{it[artist_key]}|{it[title_key]}".lower()
        if k not in _cache:
            new += 1
        u = artwork_url(it[artist_key], it[title_key])
        it[out_key] = u
        found += bool(u)
    print(f"Artwork links: {found}/{len(items)} found ({new} new lookups)")
    return items


if __name__ == "__main__":
    print(artwork_url(sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else "usage: album_art.py <artist> <album>")
