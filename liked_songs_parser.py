#!/usr/bin/env python3
"""Extract track name and artist name(s) from a Spotify liked-songs export.

Command line:
    python parse_liked_songs.py
    python parse_liked_songs.py input.csv output.csv

From another script:
    from parse_liked_songs import read_songs, write_songs, strip_quotes
"""
import csv
import sys

FIELDS = ["Track Name", "Artist Name(s)"]


def read_songs(input_file="Liked_Songs.csv"):
    """Return a list of {"Track Name": ..., "Artist Name(s)": ...} dicts."""
    print("Reading from exported csv")
    # utf-8-sig strips the BOM that the export puts before the first column name
    with open(input_file, newline="", encoding="utf-8-sig") as src:
        return [
            {field: row[field].strip() for field in FIELDS}
            for row in csv.DictReader(src)
        ]


def read_saved_songs(input_file="songs_and_artists.csv"):
    """Return every row (all columns: URL, YT Title, file_name ...) of a CSV written by write_songs."""
    print(f"Reading saved songs from {input_file}")
    with open(input_file, newline="", encoding="utf-8-sig") as src:
        return [dict(row) for row in csv.DictReader(src)]


def write_songs(songs, output_file="songs_and_artists.csv"):
    """Write a list of song dicts to a CSV file (double quotes removed)."""
    print(f"Creating filtered csv: {output_file}")
    # Use the keys of the dicts (in order) so any columns you add are saved too
    fieldnames = list(songs[0].keys()) if songs else FIELDS
    with open(output_file, "w", newline="", encoding="utf-8") as dst:
        writer = csv.DictWriter(dst, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(songs)


def main():
    input_file = sys.argv[1] if len(sys.argv) > 1 else "Liked_Songs.csv"
    output_file = sys.argv[2] if len(sys.argv) > 2 else "songs_and_artists.csv"
    songs = read_songs(input_file)
    write_songs(songs, output_file)
    print(f"Wrote {len(songs)} songs to {output_file}")


if __name__ == "__main__":
    main()