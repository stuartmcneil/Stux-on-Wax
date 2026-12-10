#!/usr/bin/env python3
"""
Stux on Wax — match vinyl records to Plex albums
================================================
Links each Discogs record in index.html to the Plex album that holds it, tolerating the usual
differences between the two (artist spellings, "Super Fly" vs "Superfly", Discogs "(2)"
disambiguators, Plex-truncated titles, untitled Plex albums named from their folder…).

Writes  plex_matches.js      — what the page uses: {discogs_id: plex_key}
        plex_matches_review.csv — borderline matches to glance at; wrong ones go in the manual file

Manual overrides (always win):  plex_matches_manual.json
        { "1144126": "123456",      # discogs id -> plex key
          "4974445": null }         # null = never match this record

Runs automatically from Refresh Plex.bat; run by hand any time: python match_vinyl_plex.py
"""
import csv, json, re, sys, difflib
from pathlib import Path
from collections import defaultdict

HERE = Path(__file__).resolve().parent
ALIASES = {"various": "various artists", "ost": "original soundtrack"}


def nk(s):
    s = str(s or "").lower().replace("&", "and").replace("+", "and")
    s = re.sub(r"\s*\(\d+\)\s*$", "", s)                 # discogs "Cream (2)"
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"\b(feat|ft|featuring)\b.*$", " ", s)
    s = re.sub(r"^(the|a|an)\s+", "", s.strip())
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)


def tight(s):
    return nk(s).replace(" ", "")


def title_score(v, p):
    """0..1 how well a vinyl title matches a plex title."""
    if not v or not p:
        return 0
    if v == p or tight(v) == tight(p):
        return 1.0
    tv, tp = tight(v), tight(p)
    if len(tp) >= 10 and tv.startswith(tp):      # plex truncated ("sgt pepper s lonely hearts cl")
        return 0.95
    if len(tv) >= 10 and tp.startswith(tv):      # vinyl title shorter ("static traveller" vs "... ep")
        return 0.9
    r = difflib.SequenceMatcher(None, tv, tp).ratio()
    return r if r >= 0.86 else 0


def main():
    html = (HERE / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    recs = json.loads(m.group(1).replace("<\\/", "</"))
    t = (HERE / "plex_library.js").read_text(encoding="utf-8")
    plex = json.loads(t[t.index("{"):t.rindex("}") + 1])["albums"]
    manual = json.loads((HERE / "plex_matches_manual.json").read_text()) if (HERE / "plex_matches_manual.json").exists() else {}

    by_artist = defaultdict(list)
    for a in plex:
        title = a.get("title", "").strip() or a.get("folder", "")
        if title:
            by_artist[nk(a["artist"])].append((nk(title), a))
    artists = list(by_artist)

    matches, review = {}, []
    for r in recs:
        rid = str(r["id"])
        if rid in manual:
            if manual[rid]:
                matches[rid] = str(manual[rid])
            continue
        va, vt = nk(r["artist"]), nk(r["title"])
        # candidate artists: exact, then close spellings, then each half of "A, B" / "A and B"
        cands = [va] if va in by_artist else []
        cands += [x for x in difflib.get_close_matches(va, artists, n=3, cutoff=0.85) if x not in cands]
        for part in re.split(r",| and ", va):
            part = part.strip()
            if part and part in by_artist and part not in cands:
                cands.append(part)
        best = None
        for ca in cands:
            ascore = 1.0 if ca == va else difflib.SequenceMatcher(None, ca, va).ratio()
            titles = [vt] + ([vt.split(" / ")[0]] if " / " in r["title"] else [])
            for pt, a in by_artist[ca]:
                ts = max(title_score(x, pt) for x in titles)
                if ts:
                    score = ts * (0.5 + 0.5 * ascore)
                    if not best or score > best[0]:
                        best = (score, a, ca, pt)
        if best:
            score, a, ca, pt = best
            matches[rid] = a["key"]
            if score < 0.97:
                review.append([f"{score:.2f}", r["artist"], r["title"], "→", a["artist"], a.get("title") or a.get("folder", ""), rid, a["key"]])

    (HERE / "plex_matches.js").write_text("window.PLEX_MATCH = " + json.dumps(matches, separators=(",", ":")) + ";\n", encoding="utf-8")
    with (HERE / "plex_matches_review.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["confidence", "vinyl artist", "vinyl title", "", "plex artist", "plex album", "discogs_id", "plex_key"])
        w.writerows(sorted(review))
    print(f"{len(matches)} of {len(recs)} vinyl records matched to Plex "
          f"({len(review)} borderline — see plex_matches_review.csv; wrong ones go in plex_matches_manual.json)")


if __name__ == "__main__":
    main()
