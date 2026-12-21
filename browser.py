"""
browser.py - starts the web browser that Selenium controls.

Shared by exportify.py and youtube_downloader.py, so both use the browser chosen
in first time setup (saved as BROWSER in .env by setup_env.py).
"""

import os

from dotenv import load_dotenv
from selenium import webdriver

import download_path

ENV_KEY = "BROWSER"
SUPPORTED_BROWSERS = ("chrome", "edge", "firefox")
DEFAULT_BROWSER = "firefox"   # for a .env made before the browser could be chosen


def get_browser_name() -> str:
    """Return the browser saved in .env, or DEFAULT_BROWSER if none is saved."""
    load_dotenv()
    name = (os.getenv(ENV_KEY) or DEFAULT_BROWSER).strip().lower()
    if name not in SUPPORTED_BROWSERS:
        raise SystemExit(f"Unknown {ENV_KEY} '{name}' in .env; use one of: {', '.join(SUPPORTED_BROWSERS)}")
    return name


def create_driver(headless: bool = False):
    """Start the user's browser and return its Selenium driver.

    headless   if True, the browser window is not shown
    """
    name = get_browser_name()

    if name == "firefox":
        options = webdriver.FirefoxOptions()
        if headless:
            options.add_argument("-headless")
        return webdriver.Firefox(options=options)

    # Chrome and Edge are both Chromium, so they take the same options
    options = webdriver.ChromeOptions() if name == "chrome" else webdriver.EdgeOptions()
    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1366,768")   # same size as headless Firefox
    # save straight to the folder the scripts watch, without a "Save as" window
    options.add_experimental_option("prefs", {
        "download.default_directory": str(download_path.get_downloads_folder()),
        "download.prompt_for_download": False,
    })
    return webdriver.Chrome(options=options) if name == "chrome" else webdriver.Edge(options=options)
