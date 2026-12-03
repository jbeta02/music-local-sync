#!/usr/bin/env python3
"""
Find the official YouTube upload (music video or official audio) that best matches
a song title (optionally with artist).

Usage:
    python find_music_video.py "In Love with Myself"
    python find_music_video.py "In Love with Myself" "Petite Meller;Kalman Chodakiewitz;Eli Shiffman"

The optional second argument is a semicolon-separated list of artists
(the first one is treated as the primary artist).

Uses only the Python standard library (no API key, no pip installs).
"""

import json
import re
import sys
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
import time

SEARCH_URL = "https://www.youtube.com/results?search_query={query}&hl=en"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Words in a title that usually mean "not the original song".
PENALTY_WORDS = {
    "karaoke": 40, "instrumental": 30, "cover": 30, "remix": 25,
    "reaction": 40, "reacts": 40, "live": 15, "slowed": 30, "reverb": 30,
    "sped up": 30, "nightcore": 40, "8d": 30, "tutorial": 40, "lesson": 40,
    "piano": 15, "acoustic": 10, "shorts": 30, "mashup": 30, "review": 30,
    "full album": 40, "lyrics": 10, "lyric": 10,
}
# Words that usually mean "the official release" (video OR audio).
BONUS_WORDS = {
    "official audio": 40, "official music video": 40, "official video": 35,
    "official lyric video": 30, "official visualizer": 30, "official": 20,
    "music video": 20,
}


def fetch_results(query: str) -> list[dict]:
    url = SEARCH_URL.format(query=urllib.parse.quote_plus(query))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    match = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", html, re.DOTALL)
    if not match:
        with open(f"fail_{int(time.time())}.html", "w", encoding="utf-8") as f:
            f.write(html)
        print(f"len={len(html)} consent={'consent' in html} traffic={'unusual traffic' in html}")
        raise RuntimeError(...)
    data = json.loads(match.group(1))

    videos = []

    def walk(node):
        if isinstance(node, dict):
            if "videoRenderer" in node:
                v = node["videoRenderer"]
                try:
                    title = "".join(r["text"] for r in v["title"]["runs"])
                    channel = "".join(r["text"] for r in v["ownerText"]["runs"])
                    videos.append({
                        "id": v["videoId"],
                        "title": title,
                        "channel": channel,
                        "length": v.get("lengthText", {}).get("simpleText", ""),
                        "views": parse_views(v.get("viewCountText", {}).get("simpleText", "")),
                    })
                except KeyError:
                    pass
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(data)
    return videos


def parse_views(text: str) -> int:
    m = re.search(r"([\d,]+)", text or "")
    return int(m.group(1).replace(",", "")) if m else 0


def length_seconds(text: str) -> int:
    if not text:
        return 0
    parts = [int(p) for p in text.split(":") if p.isdigit()]
    secs = 0
    for p in parts:
        secs = secs * 60 + p
    return secs


def normalize(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).strip()


def score(video: dict, query: str, artists: list[str]) -> float:
    title = normalize(video["title"])
    q = normalize(query)
    channel = video["channel"].lower()
    channel_norm = normalize(video["channel"])
    s = 0.0

    # Artist matching: the first listed artist is the primary one.
    for i, artist in enumerate(artists):
        a = normalize(artist)
        if not a:
            continue
        weight = 30 if i == 0 else 10
        if a in title or a in channel_norm:
            s += weight
            # Strip the artist name so it doesn't dilute the title similarity below.
            title = title.replace(a, " ")
    title = re.sub(r"\s+", " ", title).strip()

    # Title similarity (0-60) and containment of the query text.
    s += SequenceMatcher(None, q, title).ratio() * 60
    if q in title:
        s += 30
    q_words = set(q.split())
    s += 20 * len(q_words & set(title.split())) / max(len(q_words), 1)

    # Music-video signals / penalties.
    raw_title = video["title"].lower()
    for word, pts in BONUS_WORDS.items():
        if word in raw_title:
            s += pts
            break
    for word, pts in PENALTY_WORDS.items():
        if word in raw_title and word not in q:
            s -= pts

    # Artist-channel signals.
    if "vevo" in channel:
        s += 20
    if channel.endswith("- topic"):
        s += 20  # auto-generated official uploads from the label/distributor

    # Popularity (log-scaled, small weight) and sane duration for a song/video.
    if video["views"] > 0:
        s += min(len(str(video["views"])) * 2, 20)
    secs = length_seconds(video["length"])
    if secs and not (90 <= secs <= 600):
        s -= 20
    return s


def find_music_video(query: str, artists: list[str] | None = None) -> str | None:
    artists = artists or []
    primary = artists[0] if artists else ""
    candidates = fetch_results(f"{query} {primary} official".replace("  ", " "))
    if not candidates and primary:
        candidates = fetch_results(f"{query} official")
    if not candidates:
        return None
    best = max(candidates, key=lambda v: score(v, query, artists))
    return f"https://www.youtube.com/watch?v={best['id']}"


def parse_artists(arg: str) -> list[str]:
    """Split a semicolon-separated artist list; the first is the primary artist."""
    return [a.strip() for a in arg.split(";") if a.strip()]


def find(song_name, artist):
    artists = parse_artists(artist)

    url = find_music_video(song_name, artists)

    if url:
        print(url)
    else:
        print("No results found.")

    return url


if __name__ == "__main__":
    find()