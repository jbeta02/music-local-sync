from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from pathlib import Path
from time import sleep
from time import time
import csv
import os
import re
import sys

# Shared with clean_up.py so both agree on the Downloads folder and the output folder name.
from download_path import OUTPUT_FOLDER_NAME, get_downloads_folder

DEFAULT_CSV = Path(__file__).resolve().parent / "songs_and_artists.csv"
TITLE_COLUMN = "YT Title"
ILLEGAL_CHARS = r'[<>:"/\\|?*]'   # not allowed in Windows file names


def is_file_ready(file_path, wait_seconds=1, timeout=60):
    path = Path(file_path)
    end_time = time() + timeout
    
    while time() < end_time:
        if path.exists():
            size_before = path.stat().st_size
            sleep(wait_seconds)
            size_after = path.stat().st_size
            
            if size_before == size_after and size_after > 0:
                return True
        else:
            sleep(0.5)
            


def download(song_url):

    # Initialize the browser
    driver = webdriver.Firefox()

    # Navigate to a URL
    driver.get("https://yt-to-mp3.net/")

    wait = WebDriverWait(driver, 10)

    # input link
    input_box = wait.until(EC.visibility_of_element_located((By.ID, "link")))
    input_box.send_keys(song_url)

    # click convet
    # <button type="submit">Convert</button>
    convert = driver.find_element(By.XPATH, "/html/body/form/div[3]/div[2]/button")
    convert.click()

    # wait for conversion to complete
    complete = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[2]")))
    wait_time = 30
    while not complete.text == "completed" and wait_time != 0:
        sleep(1)
        wait_time -= 1
        complete = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[2]")))

    if wait_time == 0:
        print("conversion not completed")

    # get title for download verification
    # /html/body/form/div[1]/label  text
    song_name = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[1]/label"))).text

    # click download
    # <button class="download" type="button">Download</button>
    download = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[3]/button[2]")))
    download.click()

    # wait for download to appear
    downloads_path = get_downloads_folder()
    target_file = downloads_path / f"{song_name}.mp3"
    if is_file_ready(target_file):
        print(f"{song_name} downloaded")
    else:
        print("song not downloaded")

    # Close the entire browser session
    driver.quit()


def read_titles(csv_path: Path) -> list[str]:
    """Read the 'YT Title' column, skipping blanks and duplicates."""
    with open(csv_path, newline="", encoding="utf-8-sig") as f:   # utf-8-sig handles Excel's BOM
        reader = csv.DictReader(f)
        if TITLE_COLUMN not in (reader.fieldnames or []):
            raise ValueError(f"Column '{TITLE_COLUMN}' not found in {csv_path}. "
                             f"Columns found: {reader.fieldnames}")
        titles = [(row.get(TITLE_COLUMN) or "").strip() for row in reader]

    seen, unique = set(), []
    for t in titles:
        if t and t not in seen:
            seen.add(t)
            unique.append(t)
    return unique


def candidate_filenames(title: str) -> list[str]:
    """File names the converter could have used for this title.

    Characters Windows doesn't allow get replaced when a file is saved, so the
    saved name can differ slightly from the title. We try yt-dlp's own
    sanitizer first (if installed), then look-alike and plain fallbacks.
    """
    names = []
    try:
        from yt_dlp.utils import sanitize_filename
        names.append(sanitize_filename(title))
    except Exception:
        pass
    # Recent yt-dlp swaps illegal characters for look-alike full-width ones
    # (e.g. "/" -> "⧸", ":" -> "：", "?" -> "？"); mimic that if yt-dlp isn't importable.
    table = {ord("/"): "⧸", ord("\\"): "⧹"}
    table.update({ord(c): chr(ord(c) + 0xFEE0) for c in '"*:<>?|'})
    names.append(title.translate(table))
    names.append(re.sub(ILLEGAL_CHARS, "_", title))
    if not re.search(ILLEGAL_CHARS, title):
        names.append(title)

    ordered = []
    for n in names:
        n = n.strip()
        if n and n + ".mp3" not in ordered:
            ordered.append(n + ".mp3")
    return ordered


def move_downloads(csv_path=None, downloads=None, output_name=OUTPUT_FOLDER_NAME,
                   dry_run=False, overwrite=True, verbose=True) -> dict:
    """Move the downloaded songs listed in the CSV into <Downloads>/youtube_downloader_output.

    The files are found by the 'YT Title' column of songs_and_artists.csv, as
    "<YT Title>.mp3" in the Downloads folder. Only those files are moved;
    everything else in Downloads is left alone.

    csv_path     CSV with a 'YT Title' column (default: songs_and_artists.csv next to this script)
    downloads    the Downloads folder (default: the user's real Downloads folder)
    output_name  name of the folder created inside Downloads
    dry_run      if True, only report what would be moved
    overwrite    if True, replace a file of the same name already in the output folder;
                 if False, leave that song in Downloads and report it as skipped
    verbose      if False, print nothing

    Returns {"moved": [file names], "missing": [titles with no file in Downloads],
             "skipped": [file names], "failed": [(file name, error), ...],
             "output_dir": Path}.

    Raises FileNotFoundError if the CSV or the Downloads folder doesn't exist,
    and ValueError if the CSV has no 'YT Title' column.
    """
    csv_path = Path(csv_path) if csv_path else DEFAULT_CSV
    downloads = Path(downloads) if downloads else get_downloads_folder()
    output_dir = downloads / output_name

    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV not found: {csv_path}")
    if not downloads.is_dir():
        raise FileNotFoundError(f"Downloads folder not found: {downloads}")

    def say(msg=""):
        if verbose:
            print(msg)

    verb = "Would move" if dry_run else "Moved"
    result = {"moved": [], "missing": [], "skipped": [], "failed": [], "output_dir": output_dir}

    say(f"Downloads: {downloads}")
    say(f"Moving to: {output_dir}")
    if dry_run:
        say("(dry run - nothing will actually be moved)")
    say()

    for title in read_titles(csv_path):
        source = None
        for name in candidate_filenames(title):
            path = downloads / name
            if path.parent == downloads and path.is_file():   # stay inside the folder
                source = path
                break

        if source is None:
            say(f"Not found: {title}.mp3")
            result["missing"].append(title)
            continue

        destination = output_dir / source.name
        if destination.exists() and not overwrite:
            say(f"Skipped:   {source.name} (already in {output_name})")
            result["skipped"].append(source.name)
            continue

        if not dry_run:
            try:
                output_dir.mkdir(parents=True, exist_ok=True)   # only created once there is a file to move
                os.replace(source, destination)
            except OSError as e:   # e.g. the file is still open in another program
                say(f"FAILED:    {source.name}  ({e})")
                result["failed"].append((source.name, str(e)))
                continue

        say(f"{verb}: {source.name}")
        result["moved"].append(source.name)

    say(f"\n{verb.lower()}: {len(result['moved'])} song(s) | not found: {len(result['missing'])} | "
        f"skipped: {len(result['skipped'])} | failed: {len(result['failed'])}")
    return result


if __name__ == "__main__":
    # python youtube_downloader.py URL [URL ...]   download each link, then move the files
    # python youtube_downloader.py                 only move what is already downloaded
    for url in sys.argv[1:]:
        download(url)
    move_downloads()