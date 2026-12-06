from dotenv import set_key
from pathlib import Path

def setup_env():

    env_path = Path(".env")
    env_path.touch(exist_ok=True)  # Creates the file if it doesn't exist

    spotify_email = input("Enter Spotify Email: ").strip()
    set_key(env_path, "SPOTIFY_EMAIL", spotify_email)

if __name__ == "__main__":

    setup_env()