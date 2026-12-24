"""Where MineWatch keeps the files it creates.

Everything that must survive a restart lives under MINEWATCH_DATA_DIR: the
database, analysis images, PDF reports and the satellite download cache. On a
host such as Render, point it at the persistent disk. It defaults to the
project folder.
"""
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("MINEWATCH_DATA_DIR") or PROJECT_DIR)
OUTPUTS_DIR = DATA_DIR / "outputs"
CACHE_DIR = DATA_DIR / "cache"
