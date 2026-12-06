import subprocess
import venv
from pathlib import Path
import subprocess

VENV_DIR=".venv"
REQ_FILE="requirements.txt"

VENV_PATH = Path(VENV_DIR)
# BIN_DIR =  (
#     "Scripts"
#     if (VENV_PATH / "Scripts").exists()
#     else "bin"
# ) # Not needed since I am expecting only Windows users
BIN_DIR = "Scripts"


PYTHON_EXE = VENV_PATH / BIN_DIR / "python.exe"

def setup_venv():

    # 1. Create the virtual environment with pip included
    print(f"Creating virtual environment in {VENV_PATH}...")
    subprocess.run(["py", "-m", "venv", ".venv"], check=True)

    # 2. Install requirements.txt using the venv's Python/pip
    if Path(REQ_FILE).exists():
        print(f"Installing packages from {REQ_FILE}...")
        print(f"Running python from {PYTHON_EXE}")
        subprocess.run(
            [str(PYTHON_EXE), "-m", "pip", "install", "-r", REQ_FILE],
            check=True,
        )
    else:
        print(f"No {REQ_FILE} found, skipping package installation.")


if __name__ == "__main__":
    setup_venv()

    subprocess.run([str(PYTHON_EXE), "setup_env.py"], check=True)