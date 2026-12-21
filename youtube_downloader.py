from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from pathlib import Path
from time import sleep
from time import time
import csv
import os
import sys

# Shared with clean_up.py so both agree on the Downloads folder and the output folder name.
import download_path

DEFAULT_CSV = Path(__file__).resolve().parent / "songs_and_artists.csv"
URL_COLUMN = "URL"
TITLE_COLUMN = "YT Title"          # only used for display in messages
FILE_NAME_COLUMN = "file_name"     # name of the mp3 that was actually saved in Downloads
HEADLESS = True                     # False shows the Firefox window, to see what goes wrong


def wait_for_new_mp3(folder: Path, before: set, timeout=60, interval=1):
    """Return the new, finished .mp3 in folder (a Path), or None on timeout.

    before   names of the .mp3 files that were already in folder before the
             download was started; those are ignored.

    A file counts as finished when it has no .part file next to it and its
    size is unchanged between two checks.
    """
    deadline = time() + timeout
    last_size = {}
    while time() < deadline:
        for p in folder.glob("*.mp3"):
            if p.name in before or Path(str(p) + ".part").exists():
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size > 0 and last_size.get(p) == size:
                return p
            last_size[p] = size
        sleep(interval)
    return None


def record_file_name(song_url, file_name, csv_path=None) -> int:
    """Write file_name into the 'file_name' column of every CSV row whose URL matches.

    Creates the column if it doesn't exist yet. Returns the number of rows updated.
    """
    csv_path = Path(csv_path) if csv_path else DEFAULT_CSV
    with open(csv_path, newline="", encoding="utf-8-sig") as f:   # utf-8-sig handles Excel's BOM
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    if URL_COLUMN not in fieldnames:
        raise ValueError(f"Column '{URL_COLUMN}' not found in {csv_path}. Columns found: {fieldnames}")
    if FILE_NAME_COLUMN not in fieldnames:
        fieldnames.append(FILE_NAME_COLUMN)

    updated = 0
    for row in rows:
        if (row.get(URL_COLUMN) or "").strip() == song_url.strip():
            row[FILE_NAME_COLUMN] = file_name
            updated += 1

    # Write to a temp file first so a failure can't leave a half-written CSV
    tmp = csv_path.with_name(csv_path.name + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)   # missing values are written as ""
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, csv_path)
    return updated


def download(song_url, csv_path=None):
    """Convert and download one song, record the saved file name in the CSV.

    Returns the Path of the downloaded mp3, or None if it was not downloaded.
    """
    downloads_path = download_path.get_downloads_folder()

    # Initialize the browser
    options = webdriver.FirefoxOptions()
    if HEADLESS:
        options.add_argument("-headless")
    driver = webdriver.Firefox(options=options)
    try:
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

        # title as shown by the converter (display only, never used to build a path)
        # /html/body/form/div[1]/label  text
        song_name = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[1]/label"))).text

        # remember which mp3 files exist BEFORE clicking download
        before = {p.name for p in downloads_path.glob("*.mp3")}

        # click download
        # <button class="download" type="button">Download</button>
        download_button = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[3]/button[2]")))
        download_button.click()

        # the new mp3 that appears is the song; its real name is whatever was saved on disk
        saved = wait_for_new_mp3(downloads_path, before)
    finally:
        # Close the entire browser session, even if something above failed
        driver.quit()

    if saved is None:
        print(f"---> {song_name} | not downloaded? Please verify")
        return None

    print(f"{song_name} | downloaded as {saved.name}")
    try:
        rows = record_file_name(song_url, saved.name, csv_path)
        if rows == 0:
            print(f"---> no CSV row has URL {song_url}; file_name not recorded")
    except OSError as e:   # e.g. the CSV is open in Excel
        print(f"---> could not update the CSV ({e}); {saved.name} was downloaded but not recorded")
    return saved


def read_file_names(csv_path: Path) -> list[tuple[str, str]]:
    """Return [(title, file_name), ...] from the CSV, skipping duplicate file names.

    file_name is "" for songs that have not been downloaded yet.
    """
    with open(csv_path, newline="", encoding="utf-8-sig") as f:   # utf-8-sig handles Excel's BOM
        reader = csv.DictReader(f)
        if FILE_NAME_COLUMN not in (reader.fieldnames or []):
            raise ValueError(f"Column '{FILE_NAME_COLUMN}' not found in {csv_path}. "
                             f"Columns found: {reader.fieldnames}")
        rows = [((row.get(TITLE_COLUMN) or "").strip(), (row.get(FILE_NAME_COLUMN) or "").strip())
                for row in reader]

    seen, unique = set(), []
    for title, file_name in rows:
        if file_name:
            if file_name in seen:
                continue
            seen.add(file_name)
        unique.append((title, file_name))
    return unique


def move_downloads(csv_path=None, downloads=None, output_name=download_path.OUTPUT_FOLDER_NAME,
                   dry_run=False, overwrite=True, verbose=True) -> dict:
    """Move the downloaded songs listed in the CSV into <Downloads>/youtube_downloader_output.

    The files are found by the 'file_name' column of songs_and_artists.csv, which
    download() fills in with the exact name of the saved mp3. Only those files
    are moved; everything else in Downloads is left alone.

    csv_path     CSV with a 'file_name' column (default: songs_and_artists.csv next to this script)
    downloads    the Downloads folder (default: the user's real Downloads folder)
    output_name  name of the folder created inside Downloads
    dry_run      if True, only report what would be moved
    overwrite    if True, replace a file of the same name already in the output folder;
                 if False, leave that song in Downloads and report it as skipped
    verbose      if False, print nothing

    Returns {"moved": [file names], "missing": [titles with no file_name or no file in Downloads],
             "skipped": [file names], "failed": [(file name, error), ...],
             "output_dir": Path}.

    Raises FileNotFoundError if the CSV or the Downloads folder doesn't exist,
    and ValueError if the CSV has no 'file_name' column.
    """
    csv_path = Path(csv_path) if csv_path else DEFAULT_CSV
    downloads = Path(downloads) if downloads else download_path.get_downloads_folder()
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

    for title, file_name in read_file_names(csv_path):
        label = title or file_name or "(untitled row)"

        if not file_name:
            say(f"No file_name yet: {label}")
            result["missing"].append(label)
            continue

        source = downloads / file_name
        if source.parent != downloads:   # file_name must be a bare name, stay inside the folder
            say(f"FAILED:    {file_name}  (not a plain file name)")
            result["failed"].append((file_name, "not a plain file name"))
            continue
        if not source.is_file():
            say(f"Not found: {file_name}")
            result["missing"].append(label)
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