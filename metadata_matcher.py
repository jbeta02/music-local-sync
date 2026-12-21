#!/usr/bin/env python3
"""
metadata_matcher.py - give the downloaded songs their Spotify names and tags.

Runs after youtube_downloader.move_downloads() and before the songs are sent to
the phone. For every mp3 in the output folder it:
  1. finds the Spotify song it belongs to, using the file_name column of
     songs_and_artists.csv (filled in by youtube_downloader.download()); mp3s
     that no row points to are matched by comparing their name with
     "<Artist> - <Track Name>" of the liked songs
  2. writes the ID3 tags (title, artist, album, date, genre, ISRC) from
     Liked_Songs.csv
  3. renames the file to "<Artist> - <Track Name>.mp3" and records the new
     name in songs_and_artists.csv

Files that cannot be matched are left as they are and reported.

From the command line:
    python metadata_matcher.py              # tag and rename for real
    python metadata_matcher.py --dry-run    # only show what would happen

From another Python file:
    import metadata_matcher
    result = metadata_matcher.match_and_tag()
"""

import argparse
import csv
import os
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3NoHeaderError

import download_cache
import download_path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_SONGS_CSV = SCRIPT_DIR / "songs_and_artists.csv"
DEFAULT_LIKED_CSV = SCRIPT_DIR / "Liked_Songs.csv"   # local_sync.py keeps the Spotify export here
TRACK_COLUMN = "Track Name"
ARTIST_COLUMN = "Artist Name(s)"
FILE_NAME_COLUMN = "file_name"

FUZZY_THRESHOLD = 0.6     # minimum similarity for a name-only match
MAX_STEM_LENGTH = 150     # keep file names well under the Windows path limit

# "(Official Music Video)", "[Lyrics]", "(HD)" ... added by YouTube uploaders
_NOISE = re.compile(
    r"[\(\[][^\)\]]*\b(official|video|audio|lyrics?|visuali[sz]er|hd|hq|4k|mv|m/v)\b[^\)\]]*[\)\]]",
    re.IGNORECASE)
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


# --------------------------------------------------------------------------
# Reading the CSVs
# --------------------------------------------------------------------------

def _key(track: str, artist: str) -> tuple[str, str]:
    return (track or "").strip().casefold(), (artist or "").strip().casefold()


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    """Return (column names, rows) of a CSV file."""
    with open(path, newline="", encoding="utf-8-sig") as f:   # utf-8-sig handles Excel's BOM
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    """Write the rows through a temp file so a failure can't leave a half-written CSV."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------

def normalize(text: str) -> str:
    """Lowercase, drop accents, YouTube noise like "(Official Video)" and punctuation."""
    text = _NOISE.sub(" ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^\w\s]", " ", text.casefold())
    return " ".join(text.split())


def best_match(stem: str, candidates: list[dict]) -> dict | None:
    """Return the liked song whose "<Artist> - <Track>" is most like stem, or None."""
    wanted = normalize(stem)
    best, best_score = None, 0.0
    for song in candidates:
        artist = display_artist(song[ARTIST_COLUMN])
        names = (f"{artist} - {song[TRACK_COLUMN]}", f"{song[TRACK_COLUMN]} - {artist}")
        score = max(SequenceMatcher(None, wanted, normalize(n)).ratio() for n in names)
        if score > best_score:
            best, best_score = song, score
    return best if best_score >= FUZZY_THRESHOLD else None


# --------------------------------------------------------------------------
# Tagging and renaming
# --------------------------------------------------------------------------

def split_artists(artist: str) -> list[str]:
    """Spotify separates multiple artists with ';'."""
    return [a.strip() for a in (artist or "").split(";") if a.strip()]


def display_artist(artist: str) -> str:
    """'A;B;C' -> 'A, B, C'."""
    return ", ".join(split_artists(artist))


def safe_file_stem(artist: str, track: str) -> str:
    """'<Artist> - <Track>' with characters Windows does not allow in file names replaced."""
    stem = _INVALID_CHARS.sub("_", f"{display_artist(artist)} - {track}")
    stem = " ".join(stem.split())[:MAX_STEM_LENGTH]
    return stem.rstrip(" .") or "untitled"


def unique_destination(source: Path, stem: str) -> Path:
    """source's folder / stem.mp3, adding " (2)", " (3)"... if another file has that name."""
    folder = source.parent
    candidate = folder / f"{stem}.mp3"
    n = 2
    while candidate.exists() and not _same_file(candidate, source):
        candidate = folder / f"{stem} ({n}).mp3"
        n += 1
    return candidate


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def write_tags(path: Path, song: dict) -> None:
    """Replace the mp3's title/artist/album/date/genre/ISRC tags with the Spotify data."""
    try:
        tags = EasyID3(path)
    except ID3NoHeaderError:     # the file has no ID3 tags yet
        tags = EasyID3()

    def put(tag, value):
        if isinstance(value, str):
            value = value.strip()
        if value:
            tags[tag] = value
        elif tag in tags:
            del tags[tag]

    artists = split_artists(song.get(ARTIST_COLUMN, ""))
    put("title", song.get(TRACK_COLUMN, ""))
    put("artist", ", ".join(artists))
    put("albumartist", artists[0] if artists else "")   # first artist, so albums group together
    put("album", song.get("Album Name", ""))
    put("date", song.get("Release Date", ""))
    put("genre", [g.strip() for g in (song.get("Genres") or "").split(",") if g.strip()])
    put("isrc", song.get("ISRC", ""))
    tags.save(path)


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------

def match_and_tag(output_dir=None, liked_csv=None, songs_csv=None,
                  dry_run=False, verbose=True) -> dict:
    """Tag and rename every mp3 in the output folder using the Spotify liked-songs data.

    output_dir   folder with the mp3s (default: <Downloads>/youtube_downloader_output)
    liked_csv    the Spotify export (default: Liked_Songs.csv next to this script)
    songs_csv    CSV with Track Name, Artist Name(s) and file_name columns
                 (default: songs_and_artists.csv next to this script)
    dry_run      if True, only report what would be done
    verbose      if False, print nothing

    Returns {"tagged": [new file names], "renamed": [(old, new), ...],
             "unmatched": [file names], "failed": [(file name, error), ...]}.

    Raises FileNotFoundError if the output folder or Liked_Songs.csv doesn't exist.
    songs_and_artists.csv is optional: without it every file is matched by name.
    """
    output_dir = Path(output_dir) if output_dir else download_path.get_output_folder()
    liked_csv = Path(liked_csv) if liked_csv else DEFAULT_LIKED_CSV
    songs_csv = Path(songs_csv) if songs_csv else DEFAULT_SONGS_CSV

    if not output_dir.is_dir():
        raise FileNotFoundError(f"Output folder not found: {output_dir}")
    if not liked_csv.is_file():
        raise FileNotFoundError(f"Liked songs CSV not found: {liked_csv}")

    def say(msg=""):
        if verbose:
            # song names can hold characters the Windows console can't show; never crash on them
            encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
            print(msg.encode(encoding, errors="replace").decode(encoding))

    result = {"tagged": [], "renamed": [], "unmatched": [], "failed": []}
    say("Matching downloaded songs to Spotify metadata")
    say(f"Folder: {output_dir}")
    if dry_run:
        say("(dry run - nothing will actually be changed)")
    say()

    # Spotify data by (track, artist)
    _, liked_rows = read_csv(liked_csv)
    liked = {}
    for row in liked_rows:
        liked.setdefault(_key(row.get(TRACK_COLUMN), row.get(ARTIST_COLUMN)), row)

    # file_name -> songs_and_artists row (the exact link made at download time)
    songs_fields, songs_rows = (read_csv(songs_csv) if songs_csv.is_file() else ([], []))
    by_file = {}
    for row in songs_rows:
        name = (row.get(FILE_NAME_COLUMN) or "").strip()
        if name:
            by_file.setdefault(name.casefold(), []).append(row)

    mp3s = sorted(p for p in output_dir.glob("*.mp3") if p.is_file())

    # 1. exact matches through file_name
    plan = []          # (path, liked row, songs_and_artists rows to update)
    unlinked = []
    claimed = set()
    for path in mp3s:
        rows = by_file.get(path.name.casefold(), [])
        song = next((liked.get(_key(r.get(TRACK_COLUMN), r.get(ARTIST_COLUMN))) for r in rows
                     if _key(r.get(TRACK_COLUMN), r.get(ARTIST_COLUMN)) in liked), None)
        if song is None:
            unlinked.append(path)
            continue
        plan.append((path, song, rows))
        claimed.add(_key(song[TRACK_COLUMN], song[ARTIST_COLUMN]))

    # 2. name-only matches for files no row points to
    for path in unlinked:
        candidates = [s for k, s in liked.items() if k not in claimed]
        song = best_match(path.stem, candidates)
        if song is None:
            say(f"No match:  {path.name}")
            result["unmatched"].append(path.name)
            continue
        key = _key(song[TRACK_COLUMN], song[ARTIST_COLUMN])
        claimed.add(key)
        rows = [r for r in songs_rows if _key(r.get(TRACK_COLUMN), r.get(ARTIST_COLUMN)) == key]
        say(f"Matched by name: {path.name}  ->  {display_artist(song[ARTIST_COLUMN])} - {song[TRACK_COLUMN]}")
        plan.append((path, song, rows))

    # 3. tag and rename
    csv_changed = False
    for path, song, rows in plan:
        destination = unique_destination(path, safe_file_stem(song[ARTIST_COLUMN], song[TRACK_COLUMN]))
        try:
            if not dry_run:
                write_tags(path, song)
                if destination.name != path.name:
                    os.replace(path, destination)
                    download_cache.rename_file(path.name, destination.name)
        except Exception as e:   # e.g. the file is open in a music player, or not a real mp3
            say(f"FAILED:    {path.name}  ({e})")
            result["failed"].append((path.name, str(e)))
            continue

        if destination.name != path.name:
            say(f"{'Would rename' if dry_run else 'Renamed'}: {path.name}  ->  {destination.name}")
            result["renamed"].append((path.name, destination.name))
        else:
            say(f"{'Would tag' if dry_run else 'Tagged'}:    {path.name}")
        result["tagged"].append(destination.name)

        for row in rows:
            if row.get(FILE_NAME_COLUMN) != destination.name:
                row[FILE_NAME_COLUMN] = destination.name
                csv_changed = True

    # keep songs_and_artists.csv pointing at the renamed files
    if csv_changed and not dry_run:
        if FILE_NAME_COLUMN not in songs_fields:
            songs_fields.append(FILE_NAME_COLUMN)
        try:
            write_csv(songs_csv, songs_fields, songs_rows)
        except OSError as e:   # e.g. the CSV is open in Excel
            say(f"---> could not update {songs_csv.name} ({e})")
            result["failed"].append((songs_csv.name, str(e)))

    say(f"\n{'would tag' if dry_run else 'tagged'}: {len(result['tagged'])} song(s) | "
        f"renamed: {len(result['renamed'])} | no match: {len(result['unmatched'])} | "
        f"failed: {len(result['failed'])}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Rename the downloaded mp3s to their Spotify titles and write their ID3 tags.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be done without changing anything")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Folder with the mp3s (default: youtube_downloader_output in Downloads)")
    parser.add_argument("--liked-csv", type=Path, default=None,
                        help="Spotify export (default: Liked_Songs.csv next to this script)")
    parser.add_argument("--songs-csv", type=Path, default=None,
                        help="songs_and_artists.csv (default: next to this script)")
    args = parser.parse_args()

    try:
        result = match_and_tag(args.output_dir, args.liked_csv, args.songs_csv, dry_run=args.dry_run)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 2
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
