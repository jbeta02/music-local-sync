from dotenv import set_key
from pathlib import Path

import browser

def ask_browser() -> str:
    choices = ", ".join(browser.SUPPORTED_BROWSERS)
    while True:
        answer = input(f"Which browser do you use? ({choices}): ").strip().lower()
        if answer in browser.SUPPORTED_BROWSERS:
            return answer
        print(f"Please enter one of: {choices}")

def setup_env():

    env_path = Path(".env")
    env_path.touch(exist_ok=True)  # Creates the file if it doesn't exist

    spotify_email = input("Enter Spotify Email: ").strip()
    set_key(env_path, "SPOTIFY_EMAIL", spotify_email)

    set_key(env_path, browser.ENV_KEY, ask_browser())

if __name__ == "__main__":

    setup_env()
