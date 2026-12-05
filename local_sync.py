import get_list_exportify
import parse_liked_songs
import find_music_video_yt_dlp as find_music_video
import youtube_downloader
import clean_up
from time import sleep
import subprocess


# extract from spotify
# get_list_exportify.extract() # out: Liked_Songs.csv
songs = parse_liked_songs.read_songs("Liked_Songs_copy.csv") 

# find url
for song in songs:
    name = song["Track Name"]
    print(name)
    artist = song["Artist Name(s)"]
    url, title = find_music_video.find(name, artist) # find url and youtube title using extracted data in songs dict
    song["URL"] = url
    song["YT Title"] = title
    sleep(1)
parse_liked_songs.write_songs(songs) # out: songs_and_artists.csv

# download from youtube
for song in songs:
    youtube_downloader.download(song["URL"])
youtube_downloader.move_downloads()

# move to phone
result = subprocess.run(
    [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", str("send-music.ps1"),
        # "-Source", r"C:\Users\me\Music\Mixes",
        # "-DestFolder", r"Music\Mixes",
    ]
)

if result.returncode == 0:
    print("All files copied.")
else:
    print(f"Script failed or some files were unconfirmed (exit code {result.returncode}).")


# clean up 
result = clean_up.run(dry_run=True) # dry_run=True