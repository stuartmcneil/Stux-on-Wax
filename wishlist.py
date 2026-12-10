#!/usr/bin/env python3
"""
Stux on Wax — Records to Buy
============================
Builds a priority list of 150 albums you listen to on Plex but don't own on vinyl, so the
collection's gaps are ranked by what you actually play.

Priority = the album's own Plex play count (×5) plus the square root of the artist's total plays,
so what you actually play comes first, and a heavily-played artist's other albums follow.
Excluded: anything matched to a record in the collection (plex_matches.js), Various Artists /
soundtracks, untitled entries, and albums of 3 tracks or fewer.

Writes  plex_wishlist.js          — the list the page shows
        covers/wishlist/<key>.jpg — 300px covers for those 50 (fetched from Plex; ~1 MB)

Runs from Refresh Plex.bat after the matcher; or by hand: python wishlist.py
"""
import json, re, sys, difflib
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from plex_to_stux import cfg, connect, fetch, SESSION   # noqa: E402  (reuses the Plex connection code)
from match_vinyl_plex import nk, title_score               # noqa: E402  (same fuzzy rules as the matcher)

N = 150
SKIP_ARTISTS = {"various artists", "various", "soundtrack", "original soundtrack", "ost", "unknown artist", ""}


TITLE_ALIASES = {"white album": "beatles"}     # nicknames that hide a duplicate (add more as you spot them)


def dedupe_key(title):
    t = nk(re.sub(r"[\(\[][^\)\]]*$", " ", title))     # drop an unclosed "(Dis" / "[Euro" fragment
    t = re.sub(r"\b(disc|disk|cd|part|pt|vol|volume)\s*\d+\b", " ", t)
    t = re.sub(r"\b(\d+\s*lp|explicit|remaster(ed)?|deluxe|edition|mfsl|euro|us|uk)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return TITLE_ALIASES.get(t, t)


def main():
    t = (HERE / "plex_library.js").read_text(encoding="utf-8")
    plex = json.loads(t[t.index("{"):t.rindex("}") + 1])
    albums = plex["albums"]
    mt = (HERE / "plex_matches.js").read_text(encoding="utf-8") if (HERE / "plex_matches.js").exists() else "{}"
    owned_keys = set(json.loads(mt[mt.index("{"):mt.rindex("}") + 1]).values())
    tt = (HERE / "plex_tracks.js").read_text(encoding="utf-8") if (HERE / "plex_tracks.js").exists() else "{}"
    tracklists = json.loads(tt[tt.index("{"):tt.rindex("}") + 1])
    def ntracks(a):
        tl = tracklists.get(a["key"])
        return len(tl["t"]) if tl else a.get("tracks", 0)

    # vinyl artists you already collect (to show "you own N of theirs")
    html = (HERE / "index.html").read_text(encoding="utf-8")
    recs = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    vinyl_by_artist = defaultdict(int)
    vinyl_titles = defaultdict(list)          # nk(artist) -> [nk(title)...] for the "do I own this?" test
    for r in recs:
        vinyl_by_artist[r["artist"].lower().strip()] += 1
        vinyl_titles[nk(r["artist"])].append(nk(r["title"]))
    vinyl_artists = list(vinyl_titles)

    def owned(a):
        """True if any record in the collection is this album (any pressing, any Plex copy)."""
        if a["key"] in owned_keys:
            return True
        pa, pt = nk(a["artist"]), dedupe_key(a.get("title") or "")
        # artists: same, close spelling, or one contains the other ("massive attack" ⊂ "massive attack and mad professor")
        arts = set([pa] if pa in vinyl_titles else [])
        arts |= set(difflib.get_close_matches(pa, vinyl_artists, n=3, cutoff=0.85))
        arts |= {va for va in vinyl_artists if len(va) >= 6 and len(pa) >= 6 and (va in pa or pa in va)}
        for ca in arts:
            for vt0 in vinyl_titles[ca]:
                vt = dedupe_key(vt0)
                # Discogs sometimes prefixes the artist in the title ("parliament live p funk earth tour")
                vt2 = re.sub(r"^" + re.escape(ca) + r"\s+", "", vt)
                for cand in {vt, vt2}:
                    if title_score(cand, pt) >= 0.86 or (len(cand) >= 8 and len(pt) >= 8 and (cand in pt or pt in cand)):
                        return True
        return False

    artist_plays = defaultdict(int)
    for a in albums:
        artist_plays[a["artist"].lower().strip()] += a.get("plays", 0)

    cands = []
    for a in albums:
        art = a["artist"].lower().strip()
        title = (a.get("title") or "").strip()
        if art in SKIP_ARTISTS or not title or ntracks(a) <= 3 or owned(a):
            continue
        plays = a.get("plays", 0)
        ap = artist_plays[art]
        if plays == 0 and ap == 0:
            continue
        score = plays * 5 + ap ** 0.5        # plays dominate; artist boost breaks ties / lifts unplayed albums gently
        cands.append((score, a, plays, ap))
    cands.sort(key=lambda c: (-c[0], -c[2], c[1]["artist"].lower(), c[1]["title"].lower()))

    # at most 3 per artist so one favourite band doesn't fill the list
    per_artist, picked, seen_titles = defaultdict(int), [], defaultdict(list)
    for score, a, plays, ap in cands:
        art = a["artist"].lower().strip()
        dk = dedupe_key(a["title"])
        same = lambda x, y: x == y or (len(x) >= 6 and len(y) >= 6 and (x in y or y in x)) or title_score(x, y) >= 0.8
        if per_artist[art] >= 5 or any(same(dk, k) for k in seen_titles[art]):
            continue
        seen_titles[art].append(dk)
        per_artist[art] += 1
        picked.append({"key": a["key"], "artist": a["artist"], "title": a["title"], "year": a.get("year"),
                       "plays": plays, "artistPlays": ap, "ownVinyl": vinyl_by_artist.get(art, 0),
                       "tracks": ntracks(a), "score": round(score, 1)})
        if len(picked) >= N:
            break

    # covers
    out_dir = HERE / "covers" / "wishlist"; out_dir.mkdir(parents=True, exist_ok=True)
    thumbs = {a["key"]: a.get("thumb") for a in albums}
    need = [p for p in picked if not (out_dir / f"{p['key']}.jpg").exists()]
    if need:
        try:
            base, token = cfg(); base = connect(base, token)
        except SystemExit as e:
            print(f"  (covers skipped — {e})"); need = []
        # thumb paths aren't kept in plex_library.js, so look them up again
        for p in need:
            try:
                r = fetch(f"{base}/library/metadata/{p['key']}", {"X-Plex-Token": token})
                m = re.search(r'thumb="([^"]+)"', r.text)
                if not m:
                    continue
                img = fetch(f"{base}/photo/:/transcode", {"width": 300, "height": 300, "minSize": 1, "upscale": 1,
                                                          "url": m.group(1), "X-Plex-Token": token})
                if img.ok and img.headers.get("content-type", "").startswith("image"):
                    (out_dir / f"{p['key']}.jpg").write_bytes(img.content)
            except Exception as e:
                print(f"  x cover {p['artist']} – {p['title']}: {e}")
    keep = {p["key"] for p in picked}
    for old in out_dir.glob("*.jpg"):
        if old.stem not in keep:
            try: old.unlink()
            except OSError: pass
    for p in picked:
        p["art"] = (out_dir / f"{p['key']}.jpg").exists()

    try:
        from album_art import fill as _fill_art
        _fill_art(picked)
    except Exception as e:
        print(f"  artwork links skipped: {e}")
    (HERE / "plex_wishlist.js").write_text("window.PLEX_WISHLIST = " + json.dumps(picked, ensure_ascii=False, separators=(",", ":")) + ";\n",
                                           encoding="utf-8")
    print(f"Records to buy: {len(picked)} albums listed, {sum(p['art'] for p in picked)} with covers")


if __name__ == "__main__":
    main()
