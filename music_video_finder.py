#!/usr/bin/env python3
"""
Find the official YouTube upload (music video or official audio) for a song,
using yt-dlp's search (metadata only, nothing is downloaded).

Setup:
    pip install yt-dlp
    (update it now and then: pip install -U yt-dlp)

Usage:
    python find_music_video_ytdlp.py "In Love with Myself"
    python find_music_video_ytdlp.py "In Love with Myself" "Petite Meller;Kalman Chodakiewitz;Eli Shiffman"

From other code:
    import find_music_video_ytdlp as find_music_video
    url, title = find_music_video.find(name, artist)   # (None, None) if not found

Features:
  * retries with backoff when YouTube returns an error or an empty result
  * a random 2-4 second pause after each real network lookup
  * results are cached in url_cache.json, so re-runs skip songs already found
  * one failing song never crashes the whole batch
"""

import json
import random
import re
import sys
import time
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

CACHE_FILE = Path("url_cache.json")
SEARCH_RESULTS = 10          # how many results to score per search
MAX_ATTEMPTS = 4             # tries per search before giving up
DELAY_RANGE = (2.0, 4.0)     # seconds to pause after each real lookup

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


# --------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------

# Characters that look like brackets but count as letters, e.g. "Call your name ᐸGvᐳ"
# (Canadian syllabics). Turned into real brackets so they are treated as punctuation.
_LOOKALIKE_BRACKETS = str.maketrans({"ᐸ": "<", "ᐳ": ">"})

# Bracketed parts of a title: (..), [..], <..> and full-width/CJK brackets.
_BRACKETED = re.compile(r"[\(\[<（［＜〈《「『【]([^\)\]>）］＞〉》」』】]+)[\)\]>）］＞〉》」』】]")


def normalize(s: str) -> str:
    """Lowercase and strip punctuation, keeping letters from any language
    (so Japanese, Portuguese etc. titles are not reduced to nothing)."""
    s = re.sub(r"[^\w\s]", " ", s.translate(_LOOKALIKE_BRACKETS).lower())
    return re.sub(r"\s+", " ", s).strip()


def title_tags(title: str) -> list[str]:
    """Bracketed tags of a track name, normalized: "Call Your Name (Gv)" -> ["gv"].

    Meant for a title already passed through clean_title, so "(feat. ...)",
    "(with ...)" and "(from ...)" are gone.
    """
    tags = (normalize(t) for t in _BRACKETED.findall(title.translate(_LOOKALIKE_BRACKETS)))
    return [t for t in tags if t]


def clean_title(title: str) -> str:
    """Drop '(feat. ...)', '(with ...)', '[...]' style extras from a track name."""
    title = re.sub(r"[\(\[]\s*(feat|ft|with|from)\b[^\)\]]*[\)\]]", " ", title, flags=re.I)
    return re.sub(r"\s+", " ", title).strip()


def parse_artists(arg: str) -> list[str]:
    """Split a semicolon-separated artist list; the first is the primary artist."""
    return [a.strip() for a in (arg or "").split(";") if a.strip()]


# --------------------------------------------------------------------------
# Searching with yt-dlp
# --------------------------------------------------------------------------

def search_once(query: str) -> list[dict]:
    import yt_dlp

    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,    # metadata only, no per-video page requests
        "skip_download": True,
        "socket_timeout": 15,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{SEARCH_RESULTS}:{query}", download=False)
    entries = (info or {}).get("entries") or []
    return [e for e in entries if e and e.get("id")]


def search(query: str) -> list[dict]:
    """Search with retries. Empty results are retried once, since they are
    often a temporary throttling symptom rather than a real 'no match'."""
    empty_retries = 1
    last_error = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            results = search_once(query)
            if results:
                return results
            if empty_retries == 0:
                return []
            empty_retries -= 1
        except ImportError:
            raise
        except Exception as e:  # network errors, bot checks, rate limits...
            last_error = e
        if attempt < MAX_ATTEMPTS - 1:
            wait = 3 * (2 ** attempt) + random.uniform(0, 2)   # ~3s, 6s, 12s
            time.sleep(wait)
    if last_error:
        raise RuntimeError(f"search failed after {MAX_ATTEMPTS} attempts: {last_error}")
    return []


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

RANK_POINTS = 50          # points for YouTube's own #1 result ...
RANK_STEP = 10            # ... and this many fewer for each place below it
AUTO_GENERATED_POINTS = 25
TAG_POINTS = 30           # Spotify title has a tag like "(Gv)": + if the video title has it, - if not
TITLE_MATCH_POINTS = 80   # x the share of the Spotify title's words found in the video title
MIN_TITLE_MATCH = 0.5     # below this share the video is treated as a different song:
                          # no artist, auto-generated, channel or "official" points
MIN_COMPACT_LENGTH = 8    # shortest title matched with spaces removed ("eat" is in "great")


def _fold(s: str) -> str:
    """normalize() plus accents removed, for comparing titles: "Bauklötze" -> "bauklotze"."""
    s = unicodedata.normalize("NFKD", normalize(s))
    return "".join(c for c in s if not unicodedata.combining(c))


def title_match(track: str, video_title: str) -> float:
    """Share (0-1) of the Spotify track's words that appear in the video title.

    Accents are ignored. A title written without spaces also counts
    ("You See Big Girl" matches "YouSeeBIGGIRL"), and so does only the part
    before " - " ("よふかしのうた - Yofukashino Uta" matches a video titled
    "よふかしのうた").
    """
    video = _fold(video_title)
    video_words = set(video.split())
    video_compact = video.replace(" ", "")

    candidates = [track]
    if " - " in track:
        candidates.append(track.split(" - ", 1)[0])

    best = 0.0
    for candidate in candidates:
        words = _fold(candidate).split()
        if not words:
            continue
        compact = "".join(words)
        if len(compact) >= MIN_COMPACT_LENGTH and compact in video_compact:
            return 1.0
        best = max(best, sum(w in video_words for w in words) / len(words))
    return best


def score(entry: dict, query: str, artists: list[str], rank: int = 0) -> float:
    """Score one search result; rank is its position in YouTube's results (0 = top)."""
    raw_title = entry.get("title") or ""
    channel = entry.get("channel") or entry.get("uploader") or ""
    channel_norm = normalize(channel)
    title = normalize(raw_title)
    q = normalize(query)
    s = 0.0

    # Title words first: is this the right song at all? Official uploads of a
    # different song by the same artist must not win on being official.
    match = title_match(query, raw_title)
    s += TITLE_MATCH_POINTS * match
    right_song = match >= MIN_TITLE_MATCH

    # Version tags from the Spotify title, e.g. "(Gv)", "(Remix)", "(Live)", "(demo)":
    # the video should be that version. Every word of the tag must be in the video title.
    title_words = set(title.split())
    for tag in title_tags(query):
        s += TAG_POINTS if set(tag.split()) <= title_words else -TAG_POINTS

    # Artist matching: the first listed artist is the primary one.
    for i, artist in enumerate(artists):
        a = normalize(artist)
        if not a:
            continue
        weight = 30 if i == 0 else 10
        if a in title or a in channel_norm:
            if right_song:
                s += weight
            title = title.replace(a, " ")   # don't let the artist dilute title similarity
    title = re.sub(r"\s+", " ", title).strip()

    # Title similarity (0-60).
    s += SequenceMatcher(None, q, title).ratio() * 60

    # YouTube's own ranking: its top result is usually the song.
    s += max(RANK_POINTS - RANK_STEP * rank, 0)

    # Official-upload signals, only for a video of the right song.
    lowered = raw_title.lower()
    if right_song:
        # Uploads auto-generated from the label's release ("Provided to YouTube by ...").
        if (entry.get("description") or "").lstrip().lower().startswith("provided to youtube by"):
            s += AUTO_GENERATED_POINTS
        for word, pts in BONUS_WORDS.items():
            if word in lowered:
                s += pts
                break
        chan_lower = channel.lower()
        if "vevo" in chan_lower:
            s += 20
        if chan_lower.endswith("- topic"):
            s += 20                     # auto-generated official uploads
        if entry.get("channel_is_verified"):
            s += 10

    # Unwanted-version penalties.
    for word, pts in PENALTY_WORDS.items():
        if word in lowered and word not in q:
            s -= pts

    # Popularity (small weight) and a sane duration for a song.
    views = entry.get("view_count") or 0
    if views > 0:
        s += min(len(str(int(views))) * 2, 20)
    secs = entry.get("duration") or 0
    if secs and not (90 <= secs <= 600):
        s -= 20
    return s


def find_music_video(query: str,
                     artists: list[str] | None = None) -> tuple[str | None, str | None]:
    """Return (url, title) of the best match, or (None, None) if nothing was found."""
    artists = artists or []
    query = clean_title(query) or query
    primary = artists[0] if artists else ""

    results = search(f"{query} {primary} song".replace("  ", " ").strip())
    if not results and primary:
        results = search(f"{query} song")
    if not results:
        return None, None

    # results are in YouTube's order, so the index is YouTube's ranking
    best = max(enumerate(results), key=lambda pair: score(pair[1], query, artists, pair[0]))[1]
    return f"https://www.youtube.com/watch?v={best['id']}", best.get("title")


# --------------------------------------------------------------------------
# Cache + public entry point
# --------------------------------------------------------------------------

def _load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict) -> None:
    try:
        CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    except OSError as e:
        print(f"  (could not write cache: {e})", file=sys.stderr)


def find(song_name: str, artist: str = "",
         use_cache: bool = True) -> tuple[str | None, str | None]:
    """Return (url, title) for the best YouTube match, or (None, None).

    Never raises on lookup errors. The title is YouTube's own video title,
    e.g. "Petite Meller - In Love With Myself (Official Video)".
    """
    print("Finding youtube url that matches extracted song name")
    artists = parse_artists(artist)
    key = f"{normalize(song_name)}|{normalize(';'.join(artists))}"

    cache = _load_cache() if use_cache else {}
    entry = cache.get(key)
    # Old-format cache entries were plain URL strings with no title; ignore
    # them so the song is looked up again and saved in the new format.
    if isinstance(entry, dict) and entry.get("url"):
        print(f"{entry['url']}  (cached)")
        print(f"{entry.get("title")}  (cached)")
        return entry["url"], entry.get("title")

    try:
        url, title = find_music_video(song_name, artists)
    except ImportError:
        print("yt-dlp is not installed. Run: pip install yt-dlp", file=sys.stderr)
        raise
    except Exception as e:
        print(f"skipped: {e}")
        time.sleep(random.uniform(*DELAY_RANGE))
        return None, None

    if url:
        print(url)
        if use_cache:
            cache[key] = {"url": url, "title": title}
            _save_cache(cache)
    else:
        print("No results found.")

    time.sleep(random.uniform(*DELAY_RANGE))
    return url, title


if __name__ == "__main__":
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        print(f'Usage: python {sys.argv[0]} "song title" ["artist1;artist2;..."]',
              file=sys.stderr)
        sys.exit(1)
    url, title = find(sys.argv[1].strip(), sys.argv[2] if len(sys.argv) == 3 else "")
    if title:
        print(f"Title: {title}")
    sys.exit(0 if url else 3)