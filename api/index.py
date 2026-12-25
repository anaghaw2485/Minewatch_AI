"""Vercel entry point: Vercel runs this file as one Python function and every
request is rewritten to it (see vercel.json)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import app  # noqa: E402,F401
