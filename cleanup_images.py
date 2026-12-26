"""Find, and only if you ask for it delete, stored images that no longer belong to
any analysis. (Older versions left them behind when an analysis was deleted.)

    python cleanup_images.py            # only lists them; changes nothing
    python cleanup_images.py --apply    # lists them, asks, then deletes

An image is an orphan only if its name has the app's own pattern, no image or
Sentinel-2 analysis refers to it, and it is over 24 hours old (a running analysis
saves its images before its record). Anything else is kept.

--apply first saves a copy of every image and a log in
<data folder>/backups/image-cleanup/<time>/, so a mistake can be undone. With
Turso settings in .env it works on the hosted database.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()  # before database.py reads its settings

import database  # noqa: E402
from storage import DATA_DIR  # noqa: E402

KNOWN_NAME = re.compile(
    r"([0-9a-f]{12})_(mask\.png|overlay\.(png|jpg)|before\.jpg|after\.jpg|nd[vw]i_change\.png)"
)
MIN_AGE_HOURS = 24


def base_name(value):
    return re.split(r"[/\\]", str(value or ""))[-1]


def find_orphans(conn):
    """Return (orphans, kept): kept maps a reason to a number of files."""
    tables = {row["name"] for row in
              conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    if not {"stored_files", "analyses", "environmental_analyses"} <= tables:
        sys.exit("This database holds no stored images (it is new, or older than that feature).")
    result_ids, names = set(), set()
    for row in conn.execute("SELECT result_id, mask_path, overlay_path FROM analyses").fetchall():
        result_ids.add(row["result_id"])
        names.update((base_name(row["mask_path"]), base_name(row["overlay_path"])))
    for row in conn.execute("SELECT * FROM environmental_analyses").fetchall():
        record = dict(zip(row.keys(), row))
        result = json.loads(record.get("result_json") or "{}")
        for source in (record, result):
            names.update((base_name(source.get("ndvi_map")), base_name(source.get("ndwi_map"))))

    orphans, kept = [], {"in use": 0, "newer than 24 hours": 0, "name not recognised": 0}
    rows = conn.execute(
        "SELECT name, LENGTH(data) AS size, created_at, "
        "COALESCE(created_at < datetime('now', ?), 0) AS is_old FROM stored_files ORDER BY created_at, name",
        (f"-{MIN_AGE_HOURS} hours",),
    ).fetchall()
    for row in rows:
        match = KNOWN_NAME.fullmatch(row["name"])
        if row["name"] in names or (match and match[1] in result_ids):
            kept["in use"] += 1
        elif not match:
            kept["name not recognised"] += 1
        elif not row["is_old"]:
            kept["newer than 24 hours"] += 1
        else:
            orphans.append({"name": row["name"], "bytes": row["size"], "created_at": row["created_at"]})
    return orphans, kept


def delete(orphans):
    """Copy, log and delete. Returns (folder, number deleted)."""
    folder = DATA_DIR / "backups" / "image-cleanup" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)

    with open(folder / "deletions.jsonl", "a", encoding="utf-8") as log:
        def write(event, **fields):
            log.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(), "event": event, **fields}) + "\n")
            log.flush()

        copied = {}
        for item in orphans:
            stored = database.get_file(item["name"])
            if stored:
                (folder / item["name"]).write_bytes(stored[0])
                copied[item["name"]] = hashlib.sha256(stored[0]).hexdigest()
        with database.get_connection() as conn:
            # Checked again: something may have changed while you were reading.
            still = [item for item in find_orphans(conn)[0] if item["name"] in copied]
            for item in still:
                write("deleting", **item, sha256=copied[item["name"]])
                conn.execute("DELETE FROM stored_files WHERE name = ?", (item["name"],))
        # Only now is it saved. Without this line, nothing was deleted.
        write("finished", deleted=len(still), database="Turso" if database.TURSO_DATABASE_URL else "local file")
    return folder, len(still)


def main(arguments=None):
    parser = argparse.ArgumentParser(description="List or delete stored images no analysis uses.")
    parser.add_argument("--apply", action="store_true", help="delete them, after you confirm")
    apply = parser.parse_args(arguments).apply

    print("Database:", "Turso (hosted)" if database.TURSO_DATABASE_URL else database.DB_PATH)
    with database.get_connection() as conn:
        orphans, kept = find_orphans(conn)
    for item in orphans:
        print(f"  orphan  {item['name']}  {item['bytes'] / 1024:.0f} KB  {item['created_at']}")
    print(f"{len(orphans)} orphaned images, {sum(i['bytes'] for i in orphans) / 1048576:.1f} MB. "
          "Kept: " + ", ".join(f"{count} {reason}" for reason, count in kept.items()) + ".")

    if not apply:
        print("Dry run: nothing was changed. To delete them, add --apply.")
        return
    if not orphans:
        return
    phrase = f"DELETE {len(orphans)}"
    try:
        answer = input(f"Type {phrase} to delete these images: ")
    except EOFError:
        answer = ""
    if answer.strip() != phrase:
        sys.exit("Not confirmed. Nothing was changed.")
    folder, count = delete(orphans)
    print(f"Deleted {count} images. Copies and log: {folder}")


if __name__ == "__main__":
    main()
