import os
from pathlib import Path
import subprocess

from oninix_files import read_json as read_json
from oninix_files import write_json

def save(path, value):
    write_json(path, value)

SHARE = Path(__file__).resolve().parents[2]
ENV = {**os.environ, 'LC_ALL': 'C'}

def run(args, data=None, timeout=6):
    return subprocess.run([str(a) for a in args], input=data, capture_output=True,
                          timeout=timeout, check=True, env=ENV).stdout

def runtime():
    base = os.environ.get('XDG_RUNTIME_DIR')
    if not base:
        raise RuntimeError('The graphical session runtime directory is unavailable')
    path = Path(base) / 'oninix-desktop'
    path.mkdir(mode=0o700, exist_ok=True)
    return path
