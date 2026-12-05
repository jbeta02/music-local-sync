"""
download_paths.py - where the song downloader keeps its files.

Small shared module used by both youtube_downloader.py and clean_up.py, so the
two scripts agree on the Downloads folder and the output folder's name without
importing each other. It imports neither of them.
"""

import sys
import uuid
from pathlib import Path

OUTPUT_FOLDER_NAME = "youtube_downloader_output"   # created inside Downloads


def get_downloads_folder() -> Path:
    """Return the user's Downloads folder.

    On Windows this asks the system for the real location (it can be moved
    away from C:\\Users\\<name>\\Downloads); if that fails, or on other
    systems, it falls back to ~/Downloads.
    """
    if sys.platform == "win32":
        try:
            import ctypes

            # FOLDERID_Downloads
            guid = (ctypes.c_ubyte * 16).from_buffer_copy(
                uuid.UUID("{374DE290-123F-4565-9164-39C4925E467B}").bytes_le)
            path_ptr = ctypes.c_wchar_p()
            result = ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(guid), 0, None, ctypes.byref(path_ptr))
            if result == 0 and path_ptr.value:
                path = path_ptr.value
                ctypes.windll.ole32.CoTaskMemFree(path_ptr)
                return Path(path)
        except Exception:
            pass
    return Path.home() / "Downloads"


def get_output_folder() -> Path:
    """The folder the songs live in: <Downloads>/youtube_downloader_output."""
    return get_downloads_folder() / OUTPUT_FOLDER_NAME