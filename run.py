import subprocess
from pathlib import Path

VENV_DIR=".venv"
VENV_PATH = Path(VENV_DIR)
# BIN_DIR =  (
#     "Scripts"
#     if (VENV_PATH / "Scripts").exists()
#     else "bin"
# ) # Not needed since I am expecting only Windows users
BIN_DIR = "Scripts"


PYTHON_EXE = VENV_PATH / BIN_DIR / "python.exe"

subprocess.run([str(PYTHON_EXE), "local_sync.py"], check=True)