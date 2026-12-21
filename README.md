# Music Local Sync

Music Local Sync is a command line tool that syncs your phone's local music library with your Spotify Liked Songs list. It finds each liked song on YouTube, downloads it as an MP3, adds the song details from Spotify, and copies it to your phone over USB.

# Requirements

- A Windows PC
- Chrome, Edge, or Firefox, which the app uses to export your Liked Songs and download the music
- Python 3.12 or newer (see [Download Python](#download-python))
- A Spotify account that you can log in to with an email and password
- An Android phone and a USB cable that supports file transfer

# Setup

## Download Python

1. Go to https://www.python.org/downloads/ and click **Download Python install manager**.

   ![Python downloads page with the install manager button](Screenshots/Website.png)

2. Open the downloaded file and click **Install Python**. Keep **Launch when ready** checked.

   <p align="center">
     <img src="Screenshots/Installer.png" alt="Python install manager installer" width="80%">
   </p>

3. When asked to add the commands directory to your PATH, answer `y`.

   ![Prompt to add Python to PATH](Screenshots/Add_Path.png)

4. When asked to install CPython, answer `y`.

   ![Prompt to install CPython](Screenshots/cPython.png)

5. Close the terminal and open a new one so that the PATH change takes effect.

## First Time Setup Script

Move the `music-local-sync` folder to wherever you want to keep it. Then open a terminal in that folder and run:

```
python first_time_setup.py
```

The script creates a virtual environment, installs the required packages, and asks for your Spotify email and which browser you use (`chrome`, `edge`, or `firefox`). Your answers are saved in a file named `.env` in the same folder. To change them later, edit that file or run the script again.

# Usage

> **Start with your phone unplugged.** The app finds your phone by watching for a newly connected device, so wait until it asks before plugging it in.

1. Open a terminal in the `music-local-sync` folder and run:

   ```
   python run.py
   ```

2. Answer the two questions:

   | Question | First run | Later runs |
   | --- | --- | --- |
   | Pull a new or updated list? | `y` | `y` if your Liked Songs changed, otherwise `n` to reuse the last list |
   | Redownload songs that were already downloaded? | `n` | `n` to download only new songs, or `y` to download everything again |

3. If you are pulling a new list, enter your Spotify password. Nothing appears on screen as you type. The password is only used to log in to Spotify and is not saved.

4. Your browser opens and exports your Liked Songs. Leave the window alone until it closes. The app then finds and downloads the songs in the background, which can take a while for a long list.

5. When asked, plug in your phone, unlock it, and set the USB mode to **File transfer**. If your phone has more than one storage volume, choose which one to use.

The songs are copied to the `Music` folder on your phone. Once they have all been copied, the app deletes the copies on your PC.

## Good to Know

- Songs are only ever added to your phone. Unliking a song on Spotify does not remove it from your phone.
- Songs that are already on your phone are skipped. To replace one with a new download, delete it from your phone first.

# Troubleshooting

| Problem | What to do |
| --- | --- |
| The app stops partway through the downloads | Run it again and answer `n` to both questions. It continues with the songs that are left. |
| A song says "not downloaded? Please verify" | Run the app again. Songs that failed are retried. |
| The phone is not detected | Unplug it, plug it in again, unlock it, and select **File transfer**. The app keeps waiting until it finds the phone. |
| Some files could not be copied or confirmed | Check the listed files on your phone and delete any that are incomplete. Unplug the phone and run the app again, answering `n` to both questions. The songs are kept on your PC until the transfer succeeds. |
| The Spotify export fails | Check the email in `.env` and your password, then try again. |

The app depends on the Exportify, Spotify login, and yt-to-mp3 web pages. If one of those sites changes its layout, that step may stop working until the script is updated.

# Design

`run.py` starts `local_sync.py` inside the virtual environment, which runs these steps in order:

1. **Export the list.** `exportify.py` logs in to [Exportify](https://exportify.net/) with your Spotify account and downloads your Liked Songs as a CSV file. `liked_songs_parser.py` reads the track and artist names from it.
2. **Find each song.** `music_video_finder.py` searches YouTube with yt-dlp and scores the results. It favors matching titles and artists and official uploads, and avoids covers, remixes, live versions, and similar.
3. **Download.** `youtube_downloader.py` converts each video to an MP3 through [yt-to-mp3.net](https://yt-to-mp3.net/) using a hidden browser window. It then moves the files to `youtube_downloader_output` in your Downloads folder.
4. **Tag and rename.** `metadata_matcher.py` writes the title, artist, album, date, genre, and ISRC from Spotify to each file, and renames it to `Artist - Track Name.mp3`.
5. **Copy to the phone.** `send-music.ps1` copies the files over USB using features built in to Windows, so the phone does not need an app or developer mode.
6. **Clean up.** `clean_up.py` deletes the `youtube_downloader_output` folder after a successful transfer.

Three helper modules are shared between the steps: `browser.py` starts the browser you chose, `download_path.py` locates the Downloads folder, and `download_cache.py` keeps track of downloaded songs.

## Saved Files

These files stay in the project folder between runs so that work is not repeated. They are ignored by Git.

| File | Contents |
| --- | --- |
| `.env` | Your Spotify email and browser |
| `Liked_Songs.csv` | The last export from Spotify |
| `songs_and_artists.csv` | Each song with its YouTube link and MP3 file name |
| `url_cache.json` | YouTube search results. To search for a song again, delete its entry. |
| `download_cache.json` | Songs that have already been downloaded |
