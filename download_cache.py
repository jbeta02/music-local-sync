"""
download_cache.py - remembers which songs have already been downloaded.

The cache is download_cache.json next to this script. clean_up.py never
deletes it, so a re-run (after a failure, or later with a new Spotify list)
can skip songs that were downloaded before. local_sync.py deletes it only when
you choose to redownload everything.

Songs are keyed by Spotify track name + artist, so the same song still counts
as downloaded even if the YouTube search picks a different video next time.

    import download_cache
    download_cache.has(song)                       # song: dict with "Track Name" and "Artist Name(s)"
    download_cache.add(song, url, "file.mp3")      # saved to disk right away
    download_cache.get(song)                       # {"url", "file_name", "downloaded_at"} or None
    download_cache.rename_file("old.mp3", "new.mp3")
    download_cache.clear()
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

CACHE_FILE = Path(__file__).resolve().parent / "download_cache.json"
TRACK_COLUMN = "Track Name"
ARTIST_COLUMN = "Artist Name(s)"


def key(song: dict) -> str:
    track = " ".join((song.get(TRACK_COLUMN) or "").split()).casefold()
    artist = " ".join((song.get(ARTIST_COLUMN) or "").split()).casefold()
    return f"{track}|{artist}"


def load(cache_file: Path = CACHE_FILE) -> dict:
    try:
        data = json.loads(Path(cache_file).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(cache: dict, cache_file: Path = CACHE_FILE) -> None:
    """Write through a temp file so a crash can't leave a half-written cache."""
    cache_file = Path(cache_file)
    tmp = cache_file.with_name(cache_file.name + ".tmp")
    try:
        tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, cache_file)
    except OSError as e:
        print(f"  (could not write {cache_file.name}: {e})", file=sys.stderr)


def get(song: dict, cache_file: Path = CACHE_FILE) -> dict | None:
    return load(cache_file).get(key(song))


def has(song: dict, cache_file: Path = CACHE_FILE) -> bool:
    return get(song, cache_file) is not None


def add(song: dict, url: str, file_name: str, cache_file: Path = CACHE_FILE) -> None:
    cache = load(cache_file)
    cache[key(song)] = {"url": url, "file_name": file_name,
                        "downloaded_at": datetime.now().isoformat(timespec="seconds")}
    save(cache, cache_file)


def rename_file(old_name: str, new_name: str, cache_file: Path = CACHE_FILE) -> None:
    """Point entries at a file's new name (used by metadata_matcher after renaming)."""
    cache = load(cache_file)
    changed = False
    for entry in cache.values():
        if isinstance(entry, dict) and entry.get("file_name") == old_name:
            entry["file_name"] = new_name
            changed = True
    if changed:
        save(cache, cache_file)


def clear(cache_file: Path = CACHE_FILE) -> None:
    try:
        Path(cache_file).unlink()
    except FileNotFoundError:
        pass
