import exportify
import liked_songs_parser
import music_video_finder
import youtube_downloader
import clean_up
from time import sleep
import subprocess
import download_path

# extract from spotify
exportify.extract()
songs = liked_songs_parser.read_songs(download_path.get_downloads_folder() / "Liked_Songs.csv") 

# find url
for song in songs:
    name = song["Track Name"]
    print(name)
    artist = song["Artist Name(s)"]
    url, title = music_video_finder.find(name, artist) # find url and youtube title using extracted data in songs dict
    song["URL"] = url
    song["YT Title"] = title
    sleep(1)
liked_songs_parser.write_songs(songs) # out: songs_and_artists.csv

# download from youtube
print("Downloading songs")
for song in songs:
    youtube_downloader.download(song["URL"])
youtube_downloader.move_downloads()

# move to phone
print("Moving songs to phone")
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
result = clean_up.run() # dry_run=True