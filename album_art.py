#!/usr/bin/env python3
"""
Stux on Wax — album artwork links
=================================
Looks albums up in Apple's iTunes Search API (free, no key) and returns a 600px artwork URL
that a public web page is allowed to hot-link. Results are cached in art_cache.json so each
album is looked up once. Used by plex_to_stux.py (featured strips) and wishlist.py.

Apple allows roughly 20 lookups a minute, so new albums are fetched at ~3 s each; rate-limit
replies are waited out, and a failed lookup is never cached (it simply retries next run).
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


def _search(term, country="gb"):
    """One iTunes search; waits and retries when rate-limited. Returns list or None on failure."""
    for attempt in range(4):
        try:
            r = requests.get("https://itunes.apple.com/search",
                             params={"term": term, "entity": "album", "limit": 10, "country": country},
                             headers={"User-Agent": "StuxOnWax/1.0"}, timeout=20)
        except Exception as e:
            print(f"    (network: {e.__class__.__name__}, retrying)"); time.sleep(10); continue
        if r.status_code in (403, 429, 503):
            wait = 25 * (attempt + 1)
            print(f"    (Apple rate limit — pausing {wait}s)"); time.sleep(wait); continue
        if not r.ok:
            return None
        try:
            return r.json().get("results", [])
        except ValueError:
            return None
    return None


def _best(hits, artist, title, min_score=3):
    want_a, want_t = _norm(_clean(artist)), _norm(_clean(title))
    best, best_score = None, 0
    for h in hits:
        a, t = _norm(h.get("artistName")), _norm(h.get("collectionName"))
        import difflib
        sa = 2 if want_a and a and (want_a in a or a in want_a or difflib.SequenceMatcher(None, want_a, a).ratio() >= 0.8) else 0
        st = 2 if want_t and t and (want_t in t or t in want_t) else 0
        if not st and want_t and t:
            if difflib.SequenceMatcher(None, want_t, t).ratio() >= 0.85:
                st = 1
        score = sa + st + (1 if want_t == t else 0)        # exact title gets a nudge
        if score > best_score:
            best, best_score = h, score
    return best if best and best_score >= min_score and best.get("artworkUrl100") else None


def artwork_url(artist, title, size=600):
    """Return an https artwork URL or None. Cached (failures are NOT cached, so they retry next run)."""
    key = f"{artist}|{title}".lower()
    if _cache.get(key):
        return _cache[key]
    if key in _cache and _cache[key] == "":      # looked up before, no match
        return None
    ca, ct = _clean(artist), _clean(title)
    if not ct:
        return None
    best = None
    tries = [(f"{ca} {ct}", "gb", 3), (f"{ca} {ct}", "us", 3), (ct, "gb", 3), (ct, "us", 3),
             (f"{ca} {ct}", "gb", 2)]            # last resort: title matches but Apple's artist credit is odd
    for term, country, need in tries:
        hits = _search(term, country)
        if hits is None:
            return None                            # network/rate failure: leave uncached, retry next run
        best = _best(hits, artist, title, need) if need == 3 else next(
            (h for h in hits if _norm(h.get("collectionName")) == _norm(_clean(title)) and h.get("artworkUrl100")), None)
        if best:
            break
        time.sleep(3.2)
    url = best["artworkUrl100"].replace("100x100bb", f"{size}x{size}bb") if best else None
    _cache[key] = url or ""
    CACHE.write_text(json.dumps(_cache, ensure_ascii=False, indent=0), encoding="utf-8")
    time.sleep(3.2)
    return url


def fill(items, artist_key="artist", title_key="title", out_key="artUrl"):
    """Add artUrl to each dict in items (in place). Prints a one-line summary."""
    new = found = 0
    for it in items:
        title = it.get(title_key) or it.get("folder") or ""      # untitled Plex albums: use the folder name
        k = f"{it[artist_key]}|{title}".lower()
        if k not in _cache:
            new += 1
        u = artwork_url(it[artist_key], title)
        it[out_key] = u
        found += bool(u)
    print(f"Artwork links: {found}/{len(items)} found ({new} new lookups)")
    return items


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: album_art.py <artist> <album>")
    term = f"{_clean(sys.argv[1])} {_clean(sys.argv[2])}"
    r = requests.get("https://itunes.apple.com/search", params={"term": term, "entity": "album", "limit": 10, "country": "gb"},
                     headers={"User-Agent": "StuxOnWax/1.0"}, timeout=20)
    print("HTTP", r.status_code, "|", r.headers.get("content-type"), "|", len(r.content), "bytes")
    body = r.text[:300].replace("\n", " ")
    try:
        hits = r.json().get("results", [])
        print(len(hits), "results")
        for h in hits[:5]:
            print("  -", h.get("artistName"), "/", h.get("collectionName"), "|", h.get("artworkUrl100", "")[:60])
    except ValueError:
        print("not JSON:", body)
    print("chosen:", artwork_url(sys.argv[1], sys.argv[2]))
