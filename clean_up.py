#!/usr/bin/env python3
"""
clean_up.py - undo a run of the song downloader.

Every run deletes all three of these (there is no way to pick only some):
  1. the youtube_downloader_output folder (inside your Windows Downloads folder,
     where youtube_downloader.py moves the songs) together with everything in it
  2. url_cache.json (it lives next to this script)
  3. Liked_Songs.csv (in your Downloads folder)

Nothing else is touched. You can change which output folder is deleted

From the command line:
    python clean_up.py                  # delete for real
    python clean_up.py --dry-run        # just show what would be deleted
    python clean_up.py --folder "D:\\Music\\youtube_downloader_output"

From another Python file:
    import clean_up

    result = clean_up.run()                 # defaults
    result = clean_up.run(dry_run=True)     # preview only
    result = clean_up.run(verbose=False)    # no printing

    result["folder"]               # the folder that was (or would be) deleted
    result["folder_deleted"]       # True if the folder existed and was deleted
    result["deleted"]              # files that were inside it
    result["cache_deleted"]        # True if url_cache.json was deleted
    result["liked_songs_deleted"]  # True if Liked_Songs.csv was deleted
    result["failed"]               # [(path, error message), ...]
"""

import argparse
import os
import shutil
import stat
import sys
from pathlib import Path

from download_path import OUTPUT_FOLDER_NAME, get_downloads_folder, get_output_folder

SCRIPT_DIR = Path(__file__).resolve().parent
CACHE_FILE = SCRIPT_DIR / "url_cache.json"
LIKED_SONGS = get_downloads_folder() / "Liked_Songs.csv"


# --------------------------------------------------------------------------
# Deleting
# --------------------------------------------------------------------------

def delete_file(path: Path, dry_run: bool) -> str | None:
    """Delete one file. Returns None on success, or an error message."""
    if dry_run:
        return None
    try:
        path.unlink()
        return None
    except OSError as e:   # e.g. the file is open in a music player
        return str(e)


def _clear_readonly_and_retry(func, path, _exc) -> None:
    """rmtree error handler: clear the read-only flag (Windows) and try again."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def delete_folder(folder: Path, dry_run: bool) -> str | None:
    """Delete a folder and everything in it. Returns None on success, or an error message."""
    if dry_run:
        return None
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(folder, onexc=_clear_readonly_and_retry)
        else:
            shutil.rmtree(folder, onerror=_clear_readonly_and_retry)
        return None
    except OSError as e:   # e.g. a file inside is open in a music player
        return str(e)


def check_safe_to_delete(folder: Path) -> None:
    """Raise ValueError if this folder is a drive root, your home folder or your Downloads folder."""
    resolved = folder.resolve()
    protected = {Path(resolved.anchor).resolve(), Path.home().resolve(),
                 get_downloads_folder().resolve()}
    if resolved in protected:
        raise ValueError(f"Refusing to delete '{folder}': it is a drive root, your home "
                         f"folder or your Downloads folder.")


def run(downloads: str | Path | None = None,
        dry_run: bool = False,
        verbose: bool = True) -> dict:
    """Delete the output folder (with everything in it), url_cache.json and Liked_Songs.csv.

    All three are always deleted; only the output folder can be changed.

    downloads     output folder to delete
                  (default: the youtube_downloader_output folder inside your Downloads folder)
    dry_run       if True, only report what would be deleted
    verbose       if False, print nothing

    Returns {"folder": Path, "folder_deleted": bool, "deleted": [file names inside the
             folder], "cache_deleted": bool, "liked_songs_deleted": bool,
             "failed": [(path, error), ...]}.
    In a dry run, the "..._deleted" values and "deleted" show what *would* be deleted.

    Something that doesn't exist is not an error (there is just nothing to delete).
    Raises ValueError if the folder is a drive root, your home folder or your Downloads
    folder, and NotADirectoryError if the folder path exists but is a file.
    """
    print("Cleaning up temporary files and folders created during run")
    folder = Path(downloads) if downloads else get_output_folder()
    check_safe_to_delete(folder)

    def say(msg: str = "") -> None:
        if verbose:
            print(msg)

    verb = "Would delete" if dry_run else "Deleted"
    result = {"folder": folder, "folder_deleted": False, "deleted": [],
              "cache_deleted": False, "liked_songs_deleted": False, "failed": []}

    say(f"Folder: {folder}")
    if dry_run:
        say("(dry run - nothing will actually be deleted)")
    say()

    if folder.exists() and not folder.is_dir():
        raise NotADirectoryError(f"Not a folder: {folder}")

    # 1. The output folder and everything in it.
    if folder.is_dir():
        files = sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())
        say(f"Contains {len(files)} file(s):")
        for name in files:
            say(f"  - {name}")

        error = delete_folder(folder, dry_run)
        if error:
            say(f"FAILED:    {folder.name}  ({error})")
            say("           (some files inside may already have been deleted)")
            result["failed"].append((str(folder), error))
        else:
            say(f"{verb}: {folder.name}  (folder and everything in it)")
            result["folder_deleted"] = True
            result["deleted"] = files
    else:
        say(f"Not found: {folder} (nothing to delete)")

    # 2. and 3. The URL cache (next to this script) and Liked_Songs.csv (in Downloads).
    def remove_file(path: Path, key: str) -> None:
        if not path.is_file():
            say(f"Not found: {path.name} (nothing to delete)")
            return
        error = delete_file(path, dry_run)
        if error:
            say(f"FAILED:    {path.name}  ({error})")
            result["failed"].append((str(path), error))
        else:
            say(f"{verb}: {path.name}")
            result[key] = True

    remove_file(CACHE_FILE, "cache_deleted")
    remove_file(LIKED_SONGS, "liked_songs_deleted")

    parts = []
    if result["folder_deleted"]:
        parts.append(f"folder ({len(result['deleted'])} file(s))")
    if result["cache_deleted"]:
        parts.append(CACHE_FILE.name)
    if result["liked_songs_deleted"]:
        parts.append(LIKED_SONGS.name)
    say(f"\n{verb.lower()}: {' + '.join(parts) if parts else 'nothing'} | "
        f"failed: {len(result['failed'])}")
    return result


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description=f"Delete the {OUTPUT_FOLDER_NAME} folder (with everything in it), "
                    f"{CACHE_FILE.name} and {LIKED_SONGS.name}.")
    parser.add_argument("--folder", "--downloads", dest="folder", type=Path, default=None,
                        help=f"Output folder to delete (default: the {OUTPUT_FOLDER_NAME} "
                             f"folder inside your Downloads folder)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be deleted without deleting anything")
    args = parser.parse_args()

    try:
        result = run(downloads=args.folder, dry_run=args.dry_run)
    except (ValueError, NotADirectoryError) as e:
        print(e, file=sys.stderr)
        return 2
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())