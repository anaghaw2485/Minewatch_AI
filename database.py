import os
import json
import sqlite3
import threading
import time
from pathlib import Path


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

from storage import DATA_DIR

# Hosted database (Turso). When TURSO_DATABASE_URL is set, the data lives in
# Turso and DB_PATH holds a local copy that is kept in step with it.
TURSO_DATABASE_URL = os.getenv("TURSO_DATABASE_URL", "")

# MINEWATCH_DB_PATH overrides the usual place, inside MINEWATCH_DATA_DIR. The
# Turso copy has its own file, so it never mixes with a local database.
DB_PATH = Path(
    os.getenv("MINEWATCH_DB_PATH")
    or DATA_DIR / ("turso-replica.db" if TURSO_DATABASE_URL else "minewatch.db")
)
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "")
# MINEWATCH_TURSO_REMOTE=1: query Turso directly, with no local copy. For hosts
# such as Vercel where each instance starts empty, so copying the whole
# database first would slow every cold start.
TURSO_REMOTE = bool(TURSO_DATABASE_URL) and os.getenv("MINEWATCH_TURSO_REMOTE") == "1"
# "libsql" uses Turso's library even without a URL: the tests use it to check
# that the app works with it.
ENGINE = "libsql" if TURSO_DATABASE_URL else os.getenv("MINEWATCH_DB_ENGINE", "sqlite")


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_connection():
    """Use as `with get_connection() as conn:`. Commits at the end of the block."""
    if ENGINE == "libsql":
        return _TursoSession()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class Row(tuple):
    """Readable by position or by column name, like sqlite3.Row."""

    def __new__(cls, values, names):
        row = super().__new__(cls, values)
        row._names = names
        return row

    def keys(self):
        return list(self._names)

    def __getitem__(self, key):
        if isinstance(key, str):
            return super().__getitem__(self._names.index(key))
        return super().__getitem__(key)


class _Cursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = cursor.lastrowid
        self.rowcount = cursor.rowcount

    def _names(self):
        return [column[0] for column in self._cursor.description or ()]

    def fetchone(self):
        values = self._cursor.fetchone()
        return None if values is None else Row(values, self._names())

    def fetchall(self):
        names = self._names()
        return [Row(values, names) for values in self._cursor.fetchall()]


_turso_lock = threading.RLock()
_turso_connection = None
_last_sync = 0.0
# Reads use the local copy as it is for this long. It bounds how late a change
# made elsewhere, for example with manage_users.py, is seen.
SYNC_SECONDS = 5


def _sync(conn):
    global _last_sync
    conn.sync()
    _last_sync = time.monotonic()


def _turso():
    global _turso_connection
    if _turso_connection is None:
        import libsql

        if TURSO_REMOTE:
            _turso_connection = libsql.connect(TURSO_DATABASE_URL, auth_token=TURSO_AUTH_TOKEN)
        elif TURSO_DATABASE_URL:
            _turso_connection = libsql.connect(
                str(DB_PATH), sync_url=TURSO_DATABASE_URL, auth_token=TURSO_AUTH_TOKEN
            )
            _sync(_turso_connection)  # bring the local copy up to date
        else:
            _turso_connection = libsql.connect(str(DB_PATH))
        _turso_connection.execute("PRAGMA foreign_keys = ON")
    return _turso_connection


def close_connections():
    """Forget the shared Turso connection, e.g. when DB_PATH changes."""
    global _turso_connection
    with _turso_lock:
        if _turso_connection is not None:
            _turso_connection.close()
            _turso_connection = None


class _TursoSession:
    """One shared connection, used by one request at a time."""

    def __enter__(self):
        _turso_lock.acquire()
        try:
            self._conn = _turso()
            self._wrote = False
            self._replica = bool(TURSO_DATABASE_URL) and not TURSO_REMOTE
            if self._replica and time.monotonic() - _last_sync > SYNC_SECONDS:
                _sync(self._conn)
        except BaseException:
            _turso_lock.release()
            raise
        return self

    def execute(self, sql, parameters=()):
        if not sql.lstrip().upper().startswith(("SELECT", "PRAGMA")):
            self._wrote = True
        try:
            return _Cursor(self._conn.execute(sql, parameters))
        except ValueError as error:
            # libsql reports constraint failures as ValueError.
            if "constraint failed" in str(error):
                raise sqlite3.IntegrityError(str(error)) from error
            raise

    def executemany(self, sql, rows):
        for row in rows:
            self.execute(sql, row)

    def __exit__(self, kind, error, trace):
        try:
            if kind is None:
                self._conn.commit()
                if self._replica and self._wrote:
                    _sync(self._conn)  # so the next read sees this write
            else:
                self._conn.rollback()
        finally:
            _turso_lock.release()
        return False


# ==========================================
# INITIALIZE DATABASE
# ==========================================

def initialize_database():

    with get_connection() as conn:

        # Starter sites go only into a new database, so deleted ones stay deleted.
        is_new_database = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'mining_sites'"
        ).fetchone() is None

        # ----------------------------------
        # MINING SITES
        # ----------------------------------

        conn.execute("""
            CREATE TABLE IF NOT EXISTS mining_sites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_code TEXT UNIQUE NOT NULL,
                site_name TEXT NOT NULL,
                location TEXT,
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Add coordinates to existing database
        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(mining_sites)"
            ).fetchall()
        }

        if "latitude" not in columns:
            conn.execute("""
                ALTER TABLE mining_sites
                ADD COLUMN latitude REAL
            """)

        if "longitude" not in columns:
            conn.execute("""
                ALTER TABLE mining_sites
                ADD COLUMN longitude REAL
            """)

        # Added later; older rows simply have them empty.
        for name in ("state", "district", "mining_type"):
            if name not in columns:
                conn.execute(f"ALTER TABLE mining_sites ADD COLUMN {name} TEXT")

        # ----------------------------------
        # ANALYSIS HISTORY
        # ----------------------------------

        conn.execute("""
            CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                result_id TEXT UNIQUE NOT NULL,
                site_id INTEGER,
                before_filename TEXT,
                after_filename TEXT,
                mask_path TEXT,
                overlay_path TEXT,
                model_name TEXT,
                threshold REAL,
                total_pixels INTEGER,
                changed_pixels INTEGER,
                changed_area_percentage REAL,
                image_width INTEGER,
                image_height INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(site_id)
                REFERENCES mining_sites(id)
                ON DELETE SET NULL
            )
        """)

        # ----------------------------------
        # ENVIRONMENTAL ALERTS
        # ----------------------------------

        conn.execute("""
            CREATE TABLE IF NOT EXISTS environmental_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id INTEGER,
                site_id INTEGER,
                severity TEXT,
                message TEXT,
                status TEXT DEFAULT 'Open',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(analysis_id)
                REFERENCES analyses(id)
                ON DELETE CASCADE,

                FOREIGN KEY(site_id)
                REFERENCES mining_sites(id)
                ON DELETE SET NULL
            )
        """)

        # ----------------------------------
        # ENVIRONMENTAL ANALYSIS HISTORY
        # ----------------------------------

        conn.execute("""
            CREATE TABLE IF NOT EXISTS environmental_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                site_id INTEGER NOT NULL,

                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,

                mean_ndvi_change REAL,
                mean_ndwi_change REAL,

                valid_start_percent REAL,
                valid_end_percent REAL,
                common_valid_coverage_percent REAL,

                ndvi_decrease_percent REAL,
                ndvi_increase_percent REAL,

                ndvi_map TEXT,
                ndwi_map TEXT,

                before_image TEXT,
                after_image TEXT,

                status TEXT DEFAULT 'Completed',
                warning TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(site_id)
                REFERENCES mining_sites(id)
                ON DELETE CASCADE
            )
        """)

        # ----------------------------------
        # STORED FILES (result images)
        # ----------------------------------
        # Kept in the database so they survive on hosts whose disk is wiped
        # at every restart.

        conn.execute("""
            CREATE TABLE IF NOT EXISTS stored_files (
                name TEXT PRIMARY KEY,
                content_type TEXT NOT NULL,
                data BLOB NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ----------------------------------
        # INITIAL MINING SITES
        # ----------------------------------

        # Who ran each analysis. Older rows have none and only admins see them.
        analysis_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(analyses)").fetchall()
        }
        if "user_id" not in analysis_columns:
            conn.execute("ALTER TABLE analyses ADD COLUMN user_id INTEGER")

        # Analyses wait here and run one at a time in the background.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS analysis_jobs (
                id TEXT PRIMARY KEY,
                user_id INTEGER,
                site_id INTEGER,
                status TEXT NOT NULL,
                stage TEXT,
                error TEXT,
                analysis_id INTEGER,
                before_filename TEXT,
                after_filename TEXT,
                result_json TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        for statement in (
            "CREATE INDEX IF NOT EXISTS analyses_site ON analyses(site_id)",
            "CREATE INDEX IF NOT EXISTS analyses_user ON analyses(user_id)",
            # Looked up each time an analyst opens a result image.
            "CREATE INDEX IF NOT EXISTS analyses_mask ON analyses(mask_path)",
            "CREATE INDEX IF NOT EXISTS analyses_overlay ON analyses(overlay_path)",
            "CREATE INDEX IF NOT EXISTS environmental_site ON environmental_analyses(site_id)",
            "CREATE INDEX IF NOT EXISTS alerts_analysis ON environmental_alerts(analysis_id)",
            "CREATE INDEX IF NOT EXISTS jobs_user ON analysis_jobs(user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS jobs_status ON analysis_jobs(status)",
        ):
            conn.execute(statement)

        # The sample mines are added once, to new and older databases alike. The
        # mark afterwards keeps sites deleted later from coming back.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                name TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        if conn.execute(
            "SELECT 1 FROM app_settings WHERE name = 'sample_sites_added'"
        ).fetchone() is None:
            from sample_sites import insert_missing, remove_old_placeholders

            if not is_new_database:
                remove_old_placeholders(conn)
            insert_missing(conn)
            conn.execute(
                "INSERT INTO app_settings (name, value) VALUES ('sample_sites_added', '1')"
            )

        from sample_sites import fill_details

        fill_details(conn)

    print("MineWatch AI database initialized!")


# ==========================================
# MINING SITE MANAGEMENT
# ==========================================

def get_sites(user_id=None):
    """Every site, with how many image analyses it has and when the last was;
    with user_id, counting only that user's analyses."""
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                s.*,
                COUNT(a.id) AS analysis_count,
                MAX(a.created_at) AS last_analysis_at
            FROM mining_sites s
            LEFT JOIN analyses a ON a.site_id = s.id AND (? IS NULL OR a.user_id = ?)
            GROUP BY s.id
            ORDER BY s.id DESC
        """, (user_id, user_id)).fetchall()
    return [dict(row) for row in rows]


def get_site_by_id(site_id):

    with get_connection() as conn:

        row = conn.execute("""
            SELECT *
            FROM mining_sites
            WHERE id = ?
        """, (site_id,)).fetchone()

    return dict(row) if row else None


def _clean(value):
    return (value or "").strip()


def add_site(
    site_code,
    site_name,
    location,
    description="",
    latitude=None,
    longitude=None,
    state="",
    district="",
    mining_type=""
):
    site_code = site_code.strip()
    site_name = site_name.strip()
    if not site_code or not site_name:
        raise ValueError("Site code and site name are required.")
    validate_coordinates(latitude, longitude)

    with get_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO mining_sites (
                site_code, site_name, location, description, latitude, longitude,
                state, district, mining_type
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            site_code, site_name, _clean(location), _clean(description), latitude, longitude,
            _clean(state), _clean(district), _clean(mining_type),
        ))
        return cursor.lastrowid


def update_site(
    site_id,
    site_name,
    location,
    description="",
    latitude=None,
    longitude=None,
    state="",
    district="",
    mining_type=""
):
    if not site_name.strip():
        raise ValueError("Site name cannot be empty.")
    validate_coordinates(latitude, longitude)

    with get_connection() as conn:
        cursor = conn.execute("""
            UPDATE mining_sites
            SET site_name = ?, location = ?, description = ?, latitude = ?, longitude = ?,
                state = ?, district = ?, mining_type = ?
            WHERE id = ?
        """, (
            site_name.strip(), _clean(location), _clean(description), latitude, longitude,
            _clean(state), _clean(district), _clean(mining_type), site_id,
        ))
        return cursor.rowcount > 0


def validate_coordinates(latitude, longitude):

    if latitude is None and longitude is None:
        return

    if latitude is None or longitude is None:
        raise ValueError(
            "Both latitude and longitude are required."
        )

    latitude = float(latitude)
    longitude = float(longitude)

    if not -90 <= latitude <= 90:
        raise ValueError("Invalid latitude.")

    if not -180 <= longitude <= 180:
        raise ValueError("Invalid longitude.")


def update_site_coordinates(site_id, latitude, longitude):

    validate_coordinates(latitude, longitude)

    with get_connection() as conn:

        cursor = conn.execute("""
            UPDATE mining_sites
            SET latitude = ?, longitude = ?
            WHERE id = ?
        """, (
            latitude,
            longitude,
            site_id
        ))

        return cursor.rowcount > 0


def _delete_files(conn, names):
    for name in names:
        conn.execute("DELETE FROM stored_files WHERE name = ?", (name,))


def delete_site(site_id):

    with get_connection() as conn:

        columns = {row["name"] for row in
                   conn.execute("PRAGMA table_info(environmental_analyses)").fetchall()}
        if "result_json" in columns:  # added by backend.py at startup
            for row in conn.execute(
                "SELECT result_json FROM environmental_analyses WHERE site_id = ?", (site_id,)
            ).fetchall():
                result = json.loads(row["result_json"] or "{}")
                maps = [result.get("ndvi_map"), result.get("ndwi_map")]
                _delete_files(conn, [url.rsplit("/", 1)[-1] for url in maps if url])

        # Done here rather than left to foreign keys, which a hosted
        # database may not enforce. Matches the ON DELETE rules above.
        conn.execute("UPDATE analyses SET site_id = NULL WHERE site_id = ?", (site_id,))
        conn.execute("UPDATE environmental_alerts SET site_id = NULL WHERE site_id = ?", (site_id,))
        conn.execute("DELETE FROM environmental_analyses WHERE site_id = ?", (site_id,))

        cursor = conn.execute("""
            DELETE FROM mining_sites
            WHERE id = ?
        """, (site_id,))

        return cursor.rowcount > 0


# ==========================================
# SAVE SATELLITE ANALYSIS
# ==========================================

def save_analysis(data):

    with get_connection() as conn:

        cursor = conn.execute("""
            INSERT INTO analyses (
                result_id,
                site_id,
                before_filename,
                after_filename,
                mask_path,
                overlay_path,
                model_name,
                threshold,
                total_pixels,
                changed_pixels,
                changed_area_percentage,
                image_width,
                image_height,
                user_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["result_id"],
            data.get("site_id"),
            data.get("before_filename"),
            data.get("after_filename"),
            data["mask_path"],
            data["overlay_path"],
            data["model_name"],
            data["threshold"],
            data["total_pixels"],
            data["changed_pixels"],
            data["changed_area_percentage"],
            data["image_width"],
            data["image_height"],
            data.get("user_id")
        ))

        analysis_id = cursor.lastrowid

        percentage = float(
            data["changed_area_percentage"]
        )

        if percentage >= 15:

            severity = (
                "High" if percentage >= 30
                else "Medium"
            )

            conn.execute("""
                INSERT INTO environmental_alerts (
                    analysis_id,
                    site_id,
                    severity,
                    message
                )
                VALUES (?, ?, ?, ?)
            """, (
                analysis_id,
                data.get("site_id"),
                severity,
                (
                    f"Detected change in {percentage:.2f}% "
                    "of image pixels. Review required."
                )
            ))

        return analysis_id


# ==========================================
# ANALYSIS HISTORY
# ==========================================

def get_analyses(user_id=None, site_id=None):
    """All analyses, or only one user's, or one site's. user_id None means all."""
    conditions, values = [], []
    if user_id is not None:
        conditions.append("a.user_id = ?")
        values.append(user_id)
    if site_id is not None:
        conditions.append("a.site_id = ?")
        values.append(site_id)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with get_connection() as conn:
        rows = conn.execute(f"""
            SELECT
                a.*,
                s.site_name,
                s.site_code,
                s.location,
                u.username
            FROM analyses a
            LEFT JOIN mining_sites s ON a.site_id = s.id
            LEFT JOIN users u ON a.user_id = u.id
            {where}
            ORDER BY a.created_at DESC, a.id DESC
        """, values).fetchall()
    return [dict(row) for row in rows]


def get_analysis_by_id(analysis_id):
    with get_connection() as conn:
        row = conn.execute("""
            SELECT
                a.*,
                s.site_name,
                s.site_code,
                s.location,
                u.username
            FROM analyses a
            LEFT JOIN mining_sites s ON a.site_id = s.id
            LEFT JOIN users u ON a.user_id = u.id
            WHERE a.id = ?
        """, (analysis_id,)).fetchone()
    return dict(row) if row else None


def get_analysis_by_file(name):
    """The analysis a stored result image belongs to."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, user_id FROM analyses WHERE mask_path = ? OR overlay_path = ?",
            (name, name),
        ).fetchone()
    return dict(row) if row else None


def delete_analysis(analysis_id):
    """Delete an analysis with its alerts, images and finished job."""

    with get_connection() as conn:

        row = conn.execute(
            "SELECT result_id FROM analyses WHERE id = ?", (analysis_id,)
        ).fetchone()
        if row:
            _delete_files(conn, [f"{row['result_id']}_{name}" for name in (
                "mask.png", "overlay.jpg", "overlay.png", "before.jpg", "after.jpg")])
        conn.execute("DELETE FROM analysis_jobs WHERE analysis_id = ?", (analysis_id,))

        conn.execute("DELETE FROM environmental_alerts WHERE analysis_id = ?", (analysis_id,))

        cursor = conn.execute("""
            DELETE FROM analyses
            WHERE id = ?
        """, (analysis_id,))

        return cursor.rowcount > 0


# ==========================================
# ENVIRONMENTAL ANALYSIS MANAGEMENT
# ==========================================

def save_environmental_analysis(data):

    with get_connection() as conn:

        cursor = conn.execute("""
            INSERT INTO environmental_analyses (
                site_id,
                start_date,
                end_date,
                mean_ndvi_change,
                mean_ndwi_change,
                valid_start_percent,
                valid_end_percent,
                common_valid_coverage_percent,
                ndvi_decrease_percent,
                ndvi_increase_percent,
                ndvi_map,
                ndwi_map,
                before_image,
                after_image,
                status,
                warning
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["site_id"],
            data["start_date"],
            data["end_date"],
            data.get("mean_ndvi_change"),
            data.get("mean_ndwi_change"),
            data.get("valid_start_percent"),
            data.get("valid_end_percent"),
            data.get("common_valid_coverage_percent"),
            data.get("ndvi_decrease_percent"),
            data.get("ndvi_increase_percent"),
            data.get("ndvi_map"),
            data.get("ndwi_map"),
            data.get("before_image"),
            data.get("after_image"),
            data.get("status", "Completed"),
            data.get("warning")
        ))

        return cursor.lastrowid


def get_environmental_analyses(site_id=None):

    with get_connection() as conn:

        if site_id is not None:

            rows = conn.execute("""
                SELECT
                    e.*,
                    s.site_name,
                    s.site_code,
                    s.location

                FROM environmental_analyses e

                JOIN mining_sites s
                ON e.site_id = s.id

                WHERE e.site_id = ?

                ORDER BY e.created_at DESC, e.id DESC
            """, (site_id,)).fetchall()

        else:

            rows = conn.execute("""
                SELECT
                    e.*,
                    s.site_name,
                    s.site_code,
                    s.location

                FROM environmental_analyses e

                JOIN mining_sites s
                ON e.site_id = s.id

                ORDER BY e.created_at DESC, e.id DESC
            """).fetchall()

    return [dict(row) for row in rows]


def get_environmental_analysis_by_id(analysis_id):

    with get_connection() as conn:

        row = conn.execute("""
            SELECT
                e.*,
                s.site_name,
                s.site_code,
                s.location

            FROM environmental_analyses e

            JOIN mining_sites s
            ON e.site_id = s.id

            WHERE e.id = ?
        """, (analysis_id,)).fetchone()

    return dict(row) if row else None


# ==========================================
# ENVIRONMENTAL ALERT MANAGEMENT
# ==========================================

def get_alerts(user_id=None):
    """All alerts, or only those from one user's analyses."""
    with get_connection() as conn:
        rows = conn.execute(f"""
            SELECT
                e.*,
                s.site_name,
                s.site_code,
                a.changed_area_percentage
            FROM environmental_alerts e
            LEFT JOIN mining_sites s ON e.site_id = s.id
            LEFT JOIN analyses a ON e.analysis_id = a.id
            {"WHERE a.user_id = ?" if user_id is not None else ""}
            ORDER BY e.created_at DESC, e.id DESC
        """, [] if user_id is None else [user_id]).fetchall()
    return [dict(row) for row in rows]


def update_alert_status(alert_id, status):

    allowed_statuses = ["Open", "Resolved"]

    if status not in allowed_statuses:
        raise ValueError(
            "Status must be Open or Resolved."
        )

    with get_connection() as conn:

        cursor = conn.execute("""
            UPDATE environmental_alerts
            SET status = ?
            WHERE id = ?
        """, (status, alert_id))

        return cursor.rowcount > 0


# ==========================================
# DASHBOARD STATISTICS
# ==========================================

def get_dashboard_stats(user_id=None):
    """Counts for the overview page; with user_id, only that user's analyses."""
    mine = "WHERE user_id = ?" if user_id is not None else ""
    values = [] if user_id is None else [user_id]
    with get_connection() as conn:
        total_sites = conn.execute("SELECT COUNT(*) FROM mining_sites").fetchone()[0]
        total_analyses, average_change = conn.execute(
            f"SELECT COUNT(*), AVG(changed_area_percentage) FROM analyses {mine}", values
        ).fetchone()
        alerts = conn.execute(f"""
            SELECT
                COALESCE(SUM(e.status = 'Open'), 0),
                COALESCE(SUM(e.status = 'Open' AND e.severity = 'High'), 0)
            FROM environmental_alerts e
            LEFT JOIN analyses a ON e.analysis_id = a.id
            {"WHERE a.user_id = ?" if user_id is not None else ""}
        """, values).fetchone()
        pending = conn.execute(
            "SELECT COUNT(*) FROM analysis_jobs WHERE status IN ('queued', 'running')"
            + (" AND user_id = ?" if user_id is not None else ""),
            values,
        ).fetchone()[0]
    return {
        "total_sites": total_sites,
        "total_analyses": total_analyses,
        "average_change_percentage": round(average_change or 0, 2),
        "open_alerts": alerts[0],
        "high_alerts": alerts[1],
        "pending_analyses": pending,
    }


# ==========================================
# STORED FILES
# ==========================================

def save_file(name, data, content_type):
    with get_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO stored_files (name, content_type, data) VALUES (?, ?, ?)",
            (name, content_type, data),
        )


def get_file(name):
    """Return (data, content_type), or None."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT data, content_type FROM stored_files WHERE name = ?", (name,)
        ).fetchone()
    return (bytes(row["data"]), row["content_type"]) if row else None
