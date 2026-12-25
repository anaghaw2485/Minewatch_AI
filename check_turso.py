"""Check that MineWatch can use your Turso database. Run it once before deploying.

Put TURSO_DATABASE_URL and TURSO_AUTH_TOKEN in .env (or set them), then run:

    python check_turso.py            the way Render uses it (a local copy)
    python check_turso.py --remote   the way Vercel uses it (directly, no copy)

It works in a scratch table that it removes afterwards, and does not touch the
app's data.
"""
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
if not os.getenv("TURSO_DATABASE_URL"):
    sys.exit("Set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN first (see .env.example).")

if "--remote" in sys.argv:
    os.environ["MINEWATCH_TURSO_REMOTE"] = "1"
    print("Checking direct (remote) mode, as on Vercel.")
# A throwaway local copy, so this check never mixes with the app's own copy.
os.environ["MINEWATCH_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "check.db")
import database  # noqa: E402

TABLE = "minewatch_connection_check"


def step(name, check):
    started = time.perf_counter()
    try:
        check()
    except Exception as error:
        print(f"FAILED  {name}: {error}")
        sys.exit(1)
    print(f"ok      {name} ({(time.perf_counter() - started) * 1000:.0f} ms)")


def connect():
    with database.get_connection() as conn:
        conn.execute("SELECT 1").fetchone()


def write_and_read():
    with database.get_connection() as conn:
        conn.execute(f"DROP TABLE IF EXISTS {TABLE}")
        conn.execute(f"CREATE TABLE {TABLE} (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                     "name TEXT UNIQUE, data BLOB)")
        new_id = conn.execute(f"INSERT INTO {TABLE} (name, data) VALUES (?, ?)",
                              ("first", b"\x00\xff" * 1000)).lastrowid
        assert new_id == 1, f"new row number was {new_id}"
    with database.get_connection() as conn:
        row = conn.execute(f"SELECT * FROM {TABLE} WHERE id = ?", (new_id,)).fetchone()
        assert row is not None, "a row just written could not be read back"
        assert row["name"] == "first" and bytes(row["data"]) == b"\x00\xff" * 1000


def duplicates_are_refused():
    try:
        with database.get_connection() as conn:
            conn.execute(f"INSERT INTO {TABLE} (name) VALUES ('first')")
    except sqlite3.IntegrityError:
        return
    raise AssertionError("a duplicate was accepted")


def update_and_delete():
    with database.get_connection() as conn:
        assert conn.execute(f"UPDATE {TABLE} SET name = 'second'").rowcount == 1
    with database.get_connection() as conn:
        assert conn.execute(f"SELECT name FROM {TABLE}").fetchone()["name"] == "second"
        conn.execute(f"DROP TABLE {TABLE}")


step("connect to Turso", connect)
step("write, then read straight back", write_and_read)
step("refuse duplicates", duplicates_are_refused)
step("update and delete", update_and_delete)
print("\nTurso works with MineWatch. You can deploy.")
