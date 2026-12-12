"""Paths and helper commands shared by source and frozen Windows builds."""
import os
from pathlib import Path
import sys

ASSET_ROOT = Path(__file__).resolve().parent
APP_ROOT = Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else ASSET_ROOT
DATA_ROOT = Path(os.environ.get("SINGMARK_DATA_DIR",str(APP_ROOT/".local")))

def worker_command(module):
    if module not in {"vocal_separation","youtube_audio"}:
        raise ValueError("Unknown worker")
    if getattr(sys,"frozen",False):
        return str(APP_ROOT/"SingMark-worker.exe"),["--worker",module]
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        executable = executable.with_name("python.exe")
    return str(executable),[str(ASSET_ROOT/(module+".py"))]

def prepare_runtime():
    binary_dir = ASSET_ROOT/"bin"
    if binary_dir.is_dir():
        os.environ["PATH"] = str(binary_dir)+os.pathsep+os.environ.get("PATH","")
