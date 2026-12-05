#!/usr/bin/env python3
"""
clean_up.py - undo a run of the song downloader.

It does two things:
  1. Deletes the youtube_downloader_output folder (inside your Windows Downloads
     folder, where youtube_downloader.py moves the songs) together with
     everything in it.
  2. Deletes url_cache.json (it lives next to this script).

Nothing outside that folder is touched.

This script does not depend on youtube_downloader.py. It only shares
download_paths.py with it (the Downloads folder lookup and the folder name).

From the command line:
    python clean_up.py                  # delete for real
    python clean_up.py --dry-run        # just show what would be deleted
    python clean_up.py --folder "D:\\Music\\youtube_downloader_output"

From another Python file:
    import clean_up

    result = clean_up.run()                 # defaults
    result = clean_up.run(dry_run=True)     # preview only
    result = clean_up.run(verbose=False)    # no printing

    result["folder"]          # the folder that was (or would be) deleted
    result["folder_deleted"]  # True if the folder existed and was deleted
    result["deleted"]         # files that were inside it
    result["cache_deleted"]   # True if url_cache.json was deleted
    result["failed"]          # [(path, error message), ...]

Deleted files do NOT go to the Recycle Bin, so use dry_run / --dry-run first if unsure.

Safety: the folder must be named "youtube_downloader_output" (pass force=True /
--force to delete a folder with another name), and your Downloads folder, your
home folder and drive roots are never deleted.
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


def check_safe_to_delete(folder: Path, force: bool = False) -> None:
    """Raise ValueError if this folder must not be deleted."""
    resolved = folder.resolve()
    protected = {Path(resolved.anchor).resolve(), Path.home().resolve(),
                 get_downloads_folder().resolve()}
    if resolved in protected:
        raise ValueError(f"Refusing to delete '{folder}': it is a drive root, your home "
                         f"folder or your Downloads folder.")
    if resolved.name.lower() != OUTPUT_FOLDER_NAME.lower() and not force:
        raise ValueError(f"Refusing to delete '{folder}': its name is not "
                         f"'{OUTPUT_FOLDER_NAME}'. Pass force=True (--force) to delete it anyway.")


def run(downloads: str | Path | None = None,
        dry_run: bool = False,
        delete_cache: bool = True,
        cache_file: str | Path | None = None,
        force: bool = False,
        verbose: bool = True) -> dict:
    """Delete the youtube_downloader_output folder with everything in it, and the URL cache.

    downloads     folder to delete
                  (default: the youtube_downloader_output folder inside your Downloads folder)
    dry_run       if True, only report what would be deleted
    delete_cache  if False, leave url_cache.json alone
    cache_file    cache to delete (default: url_cache.json next to this script)
    force         allow deleting a folder that is not named youtube_downloader_output
    verbose       if False, print nothing

    Returns {"folder": Path, "folder_deleted": bool, "deleted": [file names inside the
             folder], "cache_deleted": bool, "failed": [(path, error), ...]}.
    In a dry run, "folder_deleted", "deleted" and "cache_deleted" show what *would* be deleted.

    A folder that doesn't exist is not an error (there is just nothing to delete); the cache
    is still removed. Raises ValueError if the folder is not safe to delete (see top of file)
    and NotADirectoryError if the path exists but is a file.
    """
    folder = Path(downloads) if downloads else get_output_folder()
    cache_file = Path(cache_file) if cache_file else CACHE_FILE
    check_safe_to_delete(folder, force)

    def say(msg: str = "") -> None:
        if verbose:
            print(msg)

    verb = "Would delete" if dry_run else "Deleted"
    result = {"folder": folder, "folder_deleted": False, "deleted": [],
              "cache_deleted": False, "failed": []}

    say(f"Folder: {folder}")
    if dry_run:
        say("(dry run - nothing will actually be deleted)")
    say()

    if folder.exists() and not folder.is_dir():
        raise NotADirectoryError(f"Not a folder: {folder}")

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

    # The URL cache, next to this script.
    if delete_cache:
        if cache_file.is_file():
            error = delete_file(cache_file, dry_run)
            if error:
                say(f"FAILED:    {cache_file.name}  ({error})")
                result["failed"].append((str(cache_file), error))
            else:
                say(f"{verb}: {cache_file.name}")
                result["cache_deleted"] = True
        else:
            say(f"Not found: {cache_file.name} (nothing to delete)")

    folder_note = f"folder ({len(result['deleted'])} file(s))" if result["folder_deleted"] else "no folder"
    cache_note = f" + {cache_file.name}" if result["cache_deleted"] else ""
    say(f"\n{verb.lower()}: {folder_note}{cache_note} | failed: {len(result['failed'])}")
    return result


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(
        description=f"Delete the {OUTPUT_FOLDER_NAME} folder (with everything in it) and the URL cache.")
    parser.add_argument("--folder", "--downloads", dest="folder", type=Path, default=None,
                        help=f"Folder to delete (default: the {OUTPUT_FOLDER_NAME} "
                             f"folder inside your Downloads folder)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would be deleted without deleting anything")
    parser.add_argument("--force", action="store_true",
                        help=f"Allow deleting a folder that is not named {OUTPUT_FOLDER_NAME}")
    args = parser.parse_args()

    try:
        result = run(downloads=args.folder, dry_run=args.dry_run, force=args.force)
    except (ValueError, NotADirectoryError) as e:
        print(e, file=sys.stderr)
        return 2
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())