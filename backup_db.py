"""Save a consistent copy of the database, safe to run while the app is running.

    python backup_db.py                 # into <data folder>/backups, keeps the newest 14
    python backup_db.py copy.db         # to a file of your choice
"""
import sqlite3
import sys
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()  # before database.py reads MINEWATCH_DB_PATH

from database import DB_PATH  # noqa: E402
from storage import DATA_DIR  # noqa: E402

KEEP = 14


def main():
    if not DB_PATH.exists():
        sys.exit(f"There is no database at {DB_PATH}.")
    if len(sys.argv) > 1:
        target = sys.argv[1]
    else:
        folder = DATA_DIR / "backups"
        folder.mkdir(exist_ok=True)
        target = folder / f"minewatch-{datetime.now():%Y%m%d-%H%M%S}.db"
    with sqlite3.connect(DB_PATH) as source, sqlite3.connect(target) as copy:
        source.backup(copy)  # SQLite's own online backup: never a half-written copy
    print("Saved", target)
    if len(sys.argv) == 1:
        for old in sorted(folder.glob("minewatch-*.db"))[:-KEEP]:
            old.unlink()


if __name__ == "__main__":
    main()
