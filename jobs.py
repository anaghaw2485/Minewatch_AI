"""Image analyses that run in the background, one at a time.

An upload is saved to a temporary file and a job row is stored at once, so the
browser gets an answer in a second and can show each stage while the model
runs. One worker thread runs the jobs in order: the model needs most of a small
server's CPU and memory, so running two at once would only make both slower.
"""
import json
import os
import queue
import threading
import time
from uuid import uuid4

from database import get_connection
from storage import DATA_DIR

UPLOAD_DIR = DATA_DIR / "uploads"

# MINEWATCH_RUN_JOBS_INLINE=1: run each analysis inside its upload request. For
# serverless hosts such as Vercel, which stop a background thread as soon as the
# response is sent. Jobs that outlive the host's time limit are marked failed.
INLINE = os.getenv("MINEWATCH_RUN_JOBS_INLINE") == "1"
TIMEOUT_MINUTES = float(os.getenv("MINEWATCH_JOB_TIMEOUT_MINUTES", "6" if INLINE else "0"))

# The stages a job reports, in order. The page shows them as steps.
STAGES = ("received", "preprocessing", "inference", "results", "done")

# Waits between attempts to record a failure when the database does not answer.
FAILURE_RETRY_SECONDS = (1, 5, 15)

# Held while the model runs, also by the older /analyze route.
model_lock = threading.Lock()

_queue = queue.Queue()
_worker = None
_worker_lock = threading.Lock()
_run_job = None  # set by start_worker: run(job, before_path, after_path, on_stage) -> result


def worker_running():
    return _worker is not None and _worker.is_alive()


def upload_paths(job_id):
    return UPLOAD_DIR / f"{job_id}_before", UPLOAD_DIR / f"{job_id}_after"


def new_job_id():
    return uuid4().hex[:16]


def create_job(job_id, user_id, site_id, before_filename, after_filename):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO analysis_jobs
                (id, user_id, site_id, status, stage, before_filename, after_filename)
            VALUES (?, ?, ?, 'queued', 'received', ?, ?)
            """,
            (job_id, user_id, site_id, before_filename, after_filename),
        )
    if not INLINE:
        _queue.put(job_id)


def run_now(job_id):
    """Inline mode: run the job here and now, in the caller's thread."""
    _process(job_id)


def _update(job_id, **fields):
    fields["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    names = ", ".join(f"{name} = ?" for name in fields)
    with get_connection() as conn:
        conn.execute(f"UPDATE analysis_jobs SET {names} WHERE id = ?", [*fields.values(), job_id])


def _public(row, position=None):
    job = dict(row)
    result = job.pop("result_json", None)
    job["result"] = json.loads(result) if result else None
    if position is not None:
        job["queue_position"] = position
    return job


def _expire_stale(conn):
    """A job the host stopped (for example at its time limit) never reports back."""
    if TIMEOUT_MINUTES <= 0:
        return
    conn.execute(
        "UPDATE analysis_jobs SET status = 'failed', error = ? "
        "WHERE status IN ('queued', 'running') AND updated_at < datetime('now', ?)",
        ("The analysis took longer than this server allows. Try a smaller image.",
         f"-{TIMEOUT_MINUTES} minutes"),
    )


def _positions(conn):
    """How many jobs are ahead of each waiting job."""
    rows = conn.execute(
        "SELECT id FROM analysis_jobs WHERE status IN ('queued', 'running') "
        "ORDER BY status = 'running' DESC, created_at, rowid"
    ).fetchall()
    return {row[0]: index for index, row in enumerate(rows)}


def get_job(job_id):
    with get_connection() as conn:
        _expire_stale(conn)
        row = conn.execute("SELECT * FROM analysis_jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return _public(row, _positions(conn).get(job_id))


def list_jobs(user_id=None, limit=20):
    """The newest jobs, or one user's newest jobs."""
    with get_connection() as conn:
        _expire_stale(conn)
        if user_id is None:
            rows = conn.execute(
                "SELECT * FROM analysis_jobs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM analysis_jobs WHERE user_id = ? "
                "ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        positions = _positions(conn)
    return [_public(row, positions.get(row["id"])) for row in rows]


def _remove_uploads(job_id):
    for path in upload_paths(job_id):
        path.unlink(missing_ok=True)


def _process(job_id):
    job = get_job(job_id)
    if job is None or job["status"] != "queued":
        return
    before_path, after_path = upload_paths(job_id)
    try:
        _update(job_id, status="running", stage="preprocessing")

        def on_stage(stage):
            _update(job_id, stage=stage)

        with model_lock:
            result = _run_job(job, before_path, after_path, on_stage)
        _update(
            job_id, status="done", stage="done",
            analysis_id=result["analysis_id"], result_json=json.dumps(result),
        )
    except Exception as error:  # the job fails; the worker carries on
        # Only messages written for users are shown; others may reveal internals.
        message = getattr(error, "detail", None) or "The analysis failed because of a server problem."
        print(f"Analysis job {job_id} failed:", repr(error))
        _update(job_id, status="failed", error=str(message))
    finally:
        _remove_uploads(job_id)


def _mark_failed(job_id):
    """Record a job the worker could not finish, retrying in case the database is
    only briefly unreachable. If it never answers, the next restart sorts the job out."""
    for delay in (*FAILURE_RETRY_SECONDS, None):
        try:
            _update(job_id, status="failed",
                    error="The server had a problem while running this analysis. Please run it again.")
            _remove_uploads(job_id)
            return
        except Exception as error:
            print(f"Could not mark job {job_id} as failed:", repr(error))
            if delay is not None:
                time.sleep(delay)


def _work():
    while True:
        job_id = _queue.get()
        try:
            _process(job_id)
        except Exception as error:
            # _process handles a failed analysis itself; this is the database
            # failing around it. The worker must survive, or every later job waits.
            print(f"Analysis worker error on job {job_id}:", repr(error))
            _mark_failed(job_id)
        finally:
            _queue.task_done()


def start_worker(run_job):
    """Start the worker once. Jobs left from before a restart run again if their
    files survived; otherwise they are marked failed with a clear reason."""
    global _worker, _run_job
    _run_job = run_job
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if INLINE:
        return  # no worker: each request runs its own job
    with _worker_lock:
        if _worker is not None and _worker.is_alive():
            return
        with get_connection() as conn:
            leftover = conn.execute(
                "SELECT id, status FROM analysis_jobs WHERE status IN ('queued', 'running') "
                "ORDER BY created_at, rowid"
            ).fetchall()
        for row in leftover:
            job_id, status = row[0], row[1]
            if status == "running":
                # It was running when the server stopped, perhaps because it ran
                # out of memory. Running it again could crash the server again.
                _remove_uploads(job_id)
                _update(job_id, status="failed", error=(
                    "The server stopped while running this analysis, possibly because the "
                    "image needed more memory than the server has. Try a smaller image."))
            elif all(path.exists() for path in upload_paths(job_id)):
                _queue.put(job_id)
            else:
                _update(job_id, status="failed",
                        error="The server restarted before this analysis started. Please run it again.")
        _worker = threading.Thread(target=_work, name="analysis-worker", daemon=True)
        _worker.start()


def wait_until_idle(timeout=120):
    """For tests: wait until every queued job has finished."""
    deadline = time.time() + timeout
    while _queue.unfinished_tasks and time.time() < deadline:
        time.sleep(0.05)

