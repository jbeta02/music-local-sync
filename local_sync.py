import shutil
import subprocess
from pathlib import Path
from time import sleep

import clean_up
import download_cache
import download_path
import exportify
import liked_songs_parser
import metadata_matcher
import music_video_finder
import youtube_downloader

SCRIPT_DIR = Path(__file__).resolve().parent
SONGS_CSV = SCRIPT_DIR / "songs_and_artists.csv"   # songs + YouTube URLs from the last pull
LIKED_CSV = SCRIPT_DIR / "Liked_Songs.csv"         # saved copy of the Spotify export


def ask_yes_no(question: str, default: bool = False) -> bool:
    hint = "[y/N]" if not default else "[Y/n]"
    while True:
        answer = input(f"{question} {hint} ").strip().lower()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer y or n.")


def pull_new_list() -> list[dict]:
    """Export Liked Songs from Spotify, keep a copy, find a YouTube URL for each song."""
    exported = download_path.get_downloads_folder() / "Liked_Songs.csv"
    # an old export would make exportify's wait return at once, and the browser
    # would save the new one as "Liked_Songs(1).csv"
    exported.unlink(missing_ok=True)

    exportify.extract()
    if not exported.is_file():
        raise SystemExit(f"Spotify export not found at {exported}; stopping.")
    # keep it next to the scripts for the next run and for metadata_matcher
    shutil.copy2(exported, LIKED_CSV)
    exported.unlink()

    songs = liked_songs_parser.read_songs(LIKED_CSV)
    for song in songs:
        print(song["Track Name"])
        url, title = music_video_finder.find(song["Track Name"], song["Artist Name(s)"])
        song["URL"] = url
        song["YT Title"] = title
        sleep(1)
    liked_songs_parser.write_songs(songs, SONGS_CSV)
    return songs


def download_songs(songs: list[dict], redownload: bool) -> None:
    """Download every song not in the download cache (or all of them when redownload)."""
    if redownload:
        print("Deleting the download cache; every song will be downloaded again")
        download_cache.clear()

    downloads = download_path.get_downloads_folder()
    print("Downloading songs")
    skipped = 0
    for song in songs:
        label = f"{song['Track Name']} - {song['Artist Name(s)']}"
        cached = download_cache.get(song)
        if cached:
            skipped += 1
            # a run that failed before moving it left the file in Downloads:
            # record its name so it is still moved, tagged and sent
            file_name = cached.get("file_name") or ""
            if file_name and (downloads / file_name).is_file() and cached.get("url"):
                youtube_downloader.record_file_name(cached["url"], file_name, SONGS_CSV)
                print(f"Already downloaded, still in Downloads: {file_name}")
            continue

        url = (song.get("URL") or "").strip()
        if not url:
            print(f"---> no YouTube URL for {label}; skipped")
            continue

        saved = youtube_downloader.download(url, SONGS_CSV)
        if saved is not None:
            download_cache.add(song, url, saved.name)   # saved right away, so a crash keeps it

    print(f"Skipped {skipped} song(s) downloaded in earlier runs")


def main():
    # questions first, before the Spotify password prompt
    pull = ask_yes_no("Has your Spotify Liked Songs list changed since the last run? Pull a new or updated list?")
    if not pull and not (SONGS_CSV.is_file() and LIKED_CSV.is_file()):
        missing = SONGS_CSV.name if not SONGS_CSV.is_file() else LIKED_CSV.name
        print(f"No saved {missing} from a previous run, so a new list will be pulled.")
        pull = True
    redownload = ask_yes_no("Redownload songs that were already downloaded in earlier runs?")

    if pull:
        songs = pull_new_list()   # out: songs_and_artists.csv
    else:
        songs = liked_songs_parser.read_saved_songs(SONGS_CSV)

    download_songs(songs, redownload)
    youtube_downloader.move_downloads(SONGS_CSV)

    output_dir = download_path.get_output_folder()
    if not output_dir.is_dir() or not any(output_dir.glob("*.mp3")):
        print("Nothing new to send to the phone.")
        clean_up.run()
        return

    # rename the files to their Spotify titles and write the ID3 tags from Liked_Songs.csv
    metadata_matcher.match_and_tag(output_dir, LIKED_CSV, SONGS_CSV)

    # move to phone
    print("Moving songs to phone")
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy", "Bypass",
            "-File", str(SCRIPT_DIR / "send-music.ps1"),
            # "-Source", r"C:\Users\me\Music\Mixes",
            # "-DestFolder", r"Music\Mixes",
        ]
    )

    if result.returncode != 0:
        # keep the songs: they are in the download cache, so a re-run won't download
        # them again; it sends what is still in the output folder instead
        print(f"Script failed or some files were unconfirmed (exit code {result.returncode}).")
        print(f"The songs were kept in {output_dir}. Run the app again to retry sending them.")
        return

    print("All files copied.")
    # clean up (keeps the caches and the saved song lists for the next run)
    clean_up.run()


if __name__ == "__main__":
    main()
