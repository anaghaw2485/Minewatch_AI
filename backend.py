from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from uuid import uuid4
from io import BytesIO
from datetime import date
from time import perf_counter
import sqlite3
import json
import re
import math
import os
import shutil
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from dotenv import load_dotenv
from PIL import Image

load_dotenv()  # before the modules below read their settings

from fastapi import Depends, FastAPI, UploadFile, File, HTTPException, Form, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import HTTPBearer
from pydantic import BaseModel, Field

from ml.inference import load_model_if_available, predict_change
from ml.satellite_api import fetch_satellite_image_with_scl
from ml.change_detection import analyze_satellite_pair

import auth
import jobs
from storage import OUTPUTS_DIR
from database import (
    initialize_database,
    save_analysis,
    get_analyses,
    get_analysis_by_id,
    get_analysis_by_file,
    get_dashboard_stats,
    get_sites,
    get_site_by_id,
    add_site,
    update_site,
    delete_site,
    get_alerts,
    update_alert_status,
    get_connection,
    save_file,
    get_file,
)
from reports.report_generator import generate_analysis_report


# ============================================================
# CONFIGURATION
# ============================================================
OUTPUT_DIR = OUTPUTS_DIR / "api_results"
ENVIRONMENTAL_DIR = OUTPUTS_DIR / "change_detection"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
ENVIRONMENTAL_DIR.mkdir(parents=True, exist_ok=True)
DEVICE_INFO = "CPU"

# Browser origins allowed to call this API (comma separated).
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "MINEWATCH_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
# The header in which the host puts the visitor's real address, for the login and
# sign-up limits. It must be one the host always overwrites: otherwise a visitor
# can invent an address. Empty: use the address of the connection.
# Render and Vercel are recognised by the variables they set, so that forgetting
# this setting there does not open a way round the login limit.
CLIENT_IP_HEADER = os.getenv("MINEWATCH_CLIENT_IP_HEADER") or (
    "CF-Connecting-IP" if os.getenv("RENDER")
    else "x-vercel-forwarded-for" if os.getenv("VERCEL") else ""
)
MAX_UPLOAD_MB = int(os.getenv("MINEWATCH_MAX_UPLOAD_MB", "25"))
# The host's limit on one whole request, if it has one; the page then compresses
# the two images to fit.
MAX_REQUEST_MB = float(os.getenv("MINEWATCH_MAX_REQUEST_MB", "0"))
# A small file can still unpack into a huge image, so limit pixels too. (A new
# name: an older MINEWATCH_MAX_IMAGE_MEGAPIXELS left on a host is ignored.)
MAX_IMAGE_MEGAPIXELS = float(os.getenv("MINEWATCH_MAX_DECODE_MEGAPIXELS", "50"))
# Larger images are shrunk to this size before the model runs; 0 keeps full size.
# Small servers need it: the model's time and memory grow with the pixel count.
ANALYSIS_MEGAPIXELS = float(os.getenv("MINEWATCH_ANALYSIS_MEGAPIXELS", "0"))


db_connect = get_connection


def shrunk_size(size):
    """The size an image is analysed at: its own, or smaller with the same shape."""
    width, height = size
    if ANALYSIS_MEGAPIXELS <= 0 or width * height <= ANALYSIS_MEGAPIXELS * 1_000_000:
        return size
    scale = (ANALYSIS_MEGAPIXELS * 1_000_000 / (width * height)) ** 0.5
    return max(1, int(width * scale)), max(1, int(height * scale))

# Result images are kept in the database, at most this many pixels on the long
# side, so they survive on hosts that wipe their disk at every restart.
STORED_IMAGE_SIDE = int(os.getenv("MINEWATCH_STORED_IMAGE_SIDE", "2048"))
FILE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
PUBLIC_MAP_NAME = re.compile(r"([0-9a-f]{12}_)?nd[vw]i_change\.png")


def store_image(name, image, kind):
    """Save a PIL image in the database. kind is "PNG" or "JPEG"."""
    image = image.copy()
    image.thumbnail((STORED_IMAGE_SIDE, STORED_IMAGE_SIDE))
    buffer = BytesIO()
    if kind == "JPEG":
        image.convert("RGB").save(buffer, "JPEG", quality=85)
    else:
        image.save(buffer, "PNG", optimize=True)
    save_file(name, buffer.getvalue(), f"image/{kind.lower()}")


def stored_file_response(name, folder):
    stored = get_file(name) if FILE_NAME.match(name) else None
    if stored is None:
        # Results saved before images moved into the database are on disk.
        old = folder / name
        if FILE_NAME.match(name) and old.is_file():
            return FileResponse(old)
        raise HTTPException(status_code=404, detail="File not found.")
    data, content_type = stored
    return Response(data, media_type=content_type,
                    headers={"Cache-Control": "private, max-age=86400"})


def initialize_environmental_storage():
    """Create environmental history storage and safely add site coordinates."""
    with db_connect() as conn:
        site_columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(mining_sites)").fetchall()
        }
        if "latitude" not in site_columns:
            conn.execute("ALTER TABLE mining_sites ADD COLUMN latitude REAL")
        if "longitude" not in site_columns:
            conn.execute("ALTER TABLE mining_sites ADD COLUMN longitude REAL")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS environmental_analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT UNIQUE NOT NULL,
                site_id INTEGER,
                before_start TEXT NOT NULL,
                before_end TEXT NOT NULL,
                after_start TEXT NOT NULL,
                after_end TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(site_id) REFERENCES mining_sites(id) ON DELETE SET NULL
            )
        """)

        # database.py may already have created this table with an older set of
        # columns. Add the missing ones so full results are stored and readable.
        existing = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(environmental_analyses)").fetchall()
        }
        for name in (
            "analysis_id", "before_start", "before_end",
            "after_start", "after_end", "result_json",
        ):
            if name not in existing:
                conn.execute(f"ALTER TABLE environmental_analyses ADD COLUMN {name} TEXT")


def save_environmental_record(site_id, dates, result):
    """Save an analysis while remaining compatible with older DB schemas."""
    analysis_id = result["analysis_id"]
    values = {
        "analysis_id": analysis_id,
        "site_id": site_id,
        "before_start": dates.before_start.isoformat(),
        "before_end": dates.before_end.isoformat(),
        "after_start": dates.after_start.isoformat(),
        "after_end": dates.after_end.isoformat(),
        "result_json": json.dumps(result),
        # Legacy schema compatibility: older databases may still require
        # these single-range columns to be populated (NOT NULL).
        "start_date": dates.before_start.isoformat(),
        "end_date": dates.after_end.isoformat(),
    }
    with db_connect() as conn:
        columns = conn.execute("PRAGMA table_info(environmental_analyses)").fetchall()
        column_names = {row["name"] for row in columns}
        insert_values = {key: value for key, value in values.items() if key in column_names}

        # Populate any legacy required date columns if present.
        for row in columns:
            name = row["name"]
            if row["notnull"] and row["dflt_value"] is None and name not in insert_values:
                if name in {"created_at", "timestamp"}:
                    continue
                if name in {"start_date", "before_start"}:
                    insert_values[name] = dates.before_start.isoformat()
                elif name in {"end_date", "after_end"}:
                    insert_values[name] = dates.after_end.isoformat()

        names = list(insert_values)
        placeholders = ", ".join("?" for _ in names)
        sql = (
            f"INSERT INTO environmental_analyses ({', '.join(names)}) "
            f"VALUES ({placeholders})"
        )
        cursor = conn.execute(sql, [insert_values[name] for name in names])
        return cursor.lastrowid


def environmental_item(row):
    item = dict(row)
    analysis_id = item.get("analysis_id")
    # Rows saved before result_json existed have no stored details.
    item.update(json.loads(item.pop("result_json") or "{}"))
    if analysis_id:
        # Older results carry a second id that cannot be looked up.
        item["analysis_id"] = analysis_id
    return item


def get_environmental_records(site_id=None):
    with db_connect() as conn:
        if site_id is None:
            rows = conn.execute("""
                SELECT e.*, s.site_name
                FROM environmental_analyses e
                LEFT JOIN mining_sites s ON s.id = e.site_id
                ORDER BY e.id DESC
            """).fetchall()
        else:
            rows = conn.execute("""
                SELECT e.*, s.site_name
                FROM environmental_analyses e
                LEFT JOIN mining_sites s ON s.id = e.site_id
                WHERE e.site_id = ?
                ORDER BY e.id DESC
            """, (site_id,)).fetchall()

    return [environmental_item(row) for row in rows]


def get_environmental_record(record_id):
    with db_connect() as conn:
        row = conn.execute("""
            SELECT e.*, s.site_name
            FROM environmental_analyses e
            LEFT JOIN mining_sites s ON s.id = e.site_id
            WHERE e.id = ? OR e.analysis_id = ?
        """, (record_id, str(record_id))).fetchone()
    return environmental_item(row) if row else None


# ============================================================
# REQUEST MODELS
# ============================================================
class SignupRequest(BaseModel):
    name: str = Field(max_length=100)
    email: str = Field(max_length=254)
    username: str = Field(max_length=40)
    password: str = Field(max_length=auth.MAX_PASSWORD_LENGTH)


class LoginRequest(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=auth.MAX_PASSWORD_LENGTH)


class SiteCreate(BaseModel):
    state: str = Field(default="", max_length=100)
    district: str = Field(default="", max_length=100)
    mining_type: str = Field(default="", max_length=100)
    site_code: str
    site_name: str
    location: str
    description: str = ""
    latitude: float
    longitude: float


class SiteUpdate(BaseModel):
    state: str = Field(default="", max_length=100)
    district: str = Field(default="", max_length=100)
    mining_type: str = Field(default="", max_length=100)
    site_name: str
    location: str
    description: str = ""
    latitude: float
    longitude: float


class AlertStatusUpdate(BaseModel):
    status: str


class EnvironmentalAnalysisRequest(BaseModel):
    site_id: int
    before_start: date
    before_end: date
    after_start: date
    after_end: date
    max_cloud_coverage: int = Field(default=20, ge=0, le=100)


# ============================================================
# FASTAPI APPLICATION
# ============================================================
app = FastAPI(
    title="MineWatch AI API",
    description="AI-Powered Satellite-Based Mining Monitoring System",
    version="4.0.0",
    # Adds the "Authorize" button to /docs. Access is enforced by require_login.
    dependencies=[Depends(HTTPBearer(auto_error=False))],
)

# Everything else, including the image folders, needs a login.
PUBLIC_PATHS = {"/auth/signup", "/", "/health", "/auth/login", "/docs", "/openapi.json"}


# What each role may do besides reading (GET). Admins may do everything.
ANALYST_ACTIONS = {
    ("POST", "/analyze"),
    ("POST", "/analysis-jobs"),
    ("POST", "/analysis-jobs/zip"),
}


def allowed(role, method, path):
    if role == auth.ADMIN or method in ("GET", "HEAD") or path == "/auth/logout":
        return True
    if role == auth.ANALYST:
        # Deleting is limited to the analyst's own analyses in the route itself.
        return (method, path) in ANALYST_ACTIONS or (
            method == "DELETE" and re.fullmatch(r"/analyses/\d+", path) is not None
        )
    return False


def user_scope(request):
    """None for an admin, who may see everyone's analyses, else the user's own id.
    Uploaded images, analyses, jobs, alerts and reports are private to their owner."""
    user = request.state.user
    return None if user["role"] == auth.ADMIN else user["id"]


def can_see(request, owner_id):
    scope = user_scope(request)
    return scope is None or scope == owner_id


@app.middleware("http")
async def require_login(request: Request, call_next):
    if not _started:
        await run_in_threadpool(ensure_started)
    if request.url.path in PUBLIC_PATHS:
        return await call_next(request)

    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    user = None
    if scheme.lower() == "bearer" and token:
        user = await run_in_threadpool(auth.user_for_token, token)
    if user is None:
        return JSONResponse({"detail": "Please log in."}, status_code=401)

    if not allowed(user["role"], request.method, request.url.path):
        message = ("Your account can view data but not change it." if user["role"] == auth.VIEWER
                   else "Only an administrator can do that.")
        return JSONResponse({"detail": message}, status_code=403)

    request.state.user = user
    request.state.token = token
    return await call_next(request)


# Added after require_login so that it runs first: browsers then get CORS headers
# on 401 responses, and preflight requests need no login.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


model = None
_started = False
_start_lock = threading.Lock()


def ensure_started():
    """Set up on the first request, for hosts that skip startup events (Vercel)."""
    with _start_lock:
        if not _started:
            initialize_application()


@app.on_event("startup")
def initialize_application():
    global model, _started
    print("\n================================")
    print("     MINEWATCH AI STARTING")
    print("================================")
    initialize_database()
    initialize_environmental_storage()
    auth.initialize_auth()
    auth.create_first_admin()
    print("Database initialized successfully!")
    model = load_model_if_available()
    jobs.start_worker(run_job)
    if model is None:
        print("WARNING: Siamese U-Net model could not be loaded.")
    else:
        print("Siamese U-Net loaded successfully!")
        print("Device:", DEVICE_INFO)
        print("Threshold:", model.decision_threshold)
    _started = True
    print("MineWatch AI is ready!")


@app.get("/")
def home():
    return {
        "project": "MineWatch AI",
        "message": "Backend is running successfully!",
        "status": "success",
        "version": "4.0.0",
    }


@app.get("/health")
def health():
    worker_running = jobs.worker_running()
    return {
        "status": "healthy" if worker_running or jobs.INLINE else "degraded",
        "model_loaded": model is not None,
        "worker_running": worker_running,
        "device": DEVICE_INFO,
        # What the page should offer on this server.
        "features": {
            "background_jobs": not jobs.INLINE,
            "zip_datasets": not jobs.INLINE,
            # Serverless hosts cap the size of one request (Vercel: 4.5 MB).
            "max_request_mb": MAX_REQUEST_MB or None,
        },
    }


# ============================================================
# LOGIN
# ============================================================
def client_address(request):
    if CLIENT_IP_HEADER:
        # If there is a list, its last entry is the one the nearest proxy added.
        value = request.headers.get(CLIENT_IP_HEADER, "").split(",")[-1].strip()
        if not value:
            # Never fall back to an address the visitor could have made up.
            print(f"WARNING: no {CLIENT_IP_HEADER} header; login limits treat all visitors as one.")
        return value or "unknown"
    return request.client.host if request.client else ""


@app.post("/auth/login")
def log_in(data: LoginRequest, request: Request):
    address = client_address(request)
    try:
        result = auth.login(data.username, data.password, address)
    except auth.TooManyAttempts:
        raise HTTPException(
            status_code=429, detail="Too many failed logins. Try again in 15 minutes."
        )
    if result is None:
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    token, user = result
    return {"token": token, "user": user}


@app.post("/auth/signup", status_code=201)
def sign_up(data: SignupRequest, request: Request):
    address = client_address(request)
    try:
        token, user = auth.sign_up(data.name, data.email, data.username, data.password, address)
    except auth.TooManyAttempts:
        raise HTTPException(status_code=429, detail="Too many new accounts from here. Try again later.")
    except auth.AccountExists as error:
        raise HTTPException(status_code=409, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"token": token, "user": user}


@app.get("/auth/me")
def current_user(request: Request):
    return request.state.user


@app.post("/auth/logout")
def log_out(request: Request):
    auth.logout(request.state.token)
    return {"status": "success"}


@app.get("/outputs/{name}")
def analysis_image(name: str, request: Request):
    if user_scope(request) is not None:
        # Only images from the user's own analyses.
        result_id = name.split("_")[0]
        owner = get_analysis_by_file(f"{result_id}_mask.png")
        if owner is None or not can_see(request, owner["user_id"]):
            raise HTTPException(status_code=404, detail="File not found.")
    return stored_file_response(name, OUTPUT_DIR)


@app.get("/environmental-assets/{name}")
def environmental_image(name: str):
    # Open to every account, so only maps made from public Sentinel-2 data: the
    # stored files also hold private images.
    if not PUBLIC_MAP_NAME.fullmatch(name):
        raise HTTPException(status_code=404, detail="File not found.")
    return stored_file_response(name, ENVIRONMENTAL_DIR)


@app.get("/dashboard/stats")
def dashboard_stats(request: Request):
    return get_dashboard_stats(user_scope(request))


# ============================================================
# MINING SITE MANAGEMENT (coordinates included)
# ============================================================
@app.get("/sites")
def mining_sites(request: Request):
    return get_sites(user_scope(request))


@app.get("/sites/{site_id}")
def get_single_site(site_id: int):
    site = get_site_by_id(site_id)
    if site is None:
        raise HTTPException(status_code=404, detail="Mining site not found.")
    return site


@app.post("/sites", status_code=201)
def create_mining_site(data: SiteCreate):
    if not data.site_name.strip() or not data.site_code.strip():
        raise HTTPException(status_code=400, detail="Site code and site name are required.")
    if not (-90 <= data.latitude <= 90 and -180 <= data.longitude <= 180):
        raise HTTPException(status_code=400, detail="Invalid latitude or longitude.")
    try:
        site_id = add_site(
            data.site_code, data.site_name, data.location, data.description,
            data.latitude, data.longitude, data.state, data.district, data.mining_type,
        )
        return {"status": "success", "message": "Mining site created successfully.", "site_id": site_id}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Site code already exists.")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.put("/sites/{site_id}")
def edit_mining_site(site_id: int, data: SiteUpdate):
    if not get_site_by_id(site_id):
        raise HTTPException(status_code=404, detail="Mining site not found.")
    if not data.site_name.strip():
        raise HTTPException(status_code=400, detail="Site name cannot be empty.")
    if not (-90 <= data.latitude <= 90 and -180 <= data.longitude <= 180):
        raise HTTPException(status_code=400, detail="Invalid latitude or longitude.")
    updated = update_site(
        site_id, data.site_name, data.location, data.description,
        data.latitude, data.longitude, data.state, data.district, data.mining_type,
    )
    return {"status": "success", "message": "Mining site updated successfully.", "updated": updated}


@app.delete("/sites/{site_id}")
def remove_mining_site(site_id: int):
    if not get_site_by_id(site_id):
        raise HTTPException(status_code=404, detail="Mining site not found.")
    deleted = delete_site(site_id)
    return {"status": "success", "message": "Mining site deleted successfully.", "deleted": deleted}


# ============================================================
# ENVIRONMENTAL SATELLITE ANALYSIS (Copernicus Sentinel-2)
# ============================================================
def create_aoi_bbox(latitude: float, longitude: float):
    """Create an approximately 5 km x 5 km WGS84 bbox centered on a point."""
    lat_delta = 2.5 / 111.32
    cos_lat = max(abs(math.cos(math.radians(latitude))), 0.01)
    lon_delta = 2.5 / (111.32 * cos_lat)
    return [
        longitude - lon_delta,
        latitude - lat_delta,
        longitude + lon_delta,
        latitude + lat_delta,
    ]


def map_url(value):
    if not value:
        return None
    name = Path(str(value)).name
    return f"/environmental-assets/{name}"


@app.post("/environmental/analyze")
def run_environmental_analysis(data: EnvironmentalAnalysisRequest):
    site = get_site_by_id(data.site_id)
    if not site:
        raise HTTPException(status_code=404, detail="Mining site not found.")
    if site.get("latitude") is None or site.get("longitude") is None:
        raise HTTPException(status_code=400, detail="This site has no map coordinates. Edit the site and select its location first.")
    if data.before_start > data.before_end or data.after_start > data.after_end:
        raise HTTPException(status_code=400, detail="Invalid date range.")
    if data.before_end >= data.after_start:
        raise HTTPException(status_code=400, detail="After period must be later than before period.")

    result_id = uuid4().hex[:12]
    before_path = ENVIRONMENTAL_DIR / f"{result_id}_before.tif"
    after_path = ENVIRONMENTAL_DIR / f"{result_id}_after.tif"
    bbox = create_aoi_bbox(float(site["latitude"]), float(site["longitude"]))

    try:
        print(f"Fetching Sentinel-2 data for {site['site_name']} | AOI: {bbox}")
        # Fetch both date windows concurrently. Each download uses the same
        # selected cloud limit and the satellite API's disk cache.
        with ThreadPoolExecutor(max_workers=2) as executor:
            before_future = executor.submit(
                fetch_satellite_image_with_scl,
                bbox,
                data.before_start.isoformat(),
                data.before_end.isoformat(),
                str(before_path),
                max_cloud_coverage=data.max_cloud_coverage,
            )
            after_future = executor.submit(
                fetch_satellite_image_with_scl,
                bbox,
                data.after_start.isoformat(),
                data.after_end.isoformat(),
                str(after_path),
                max_cloud_coverage=data.max_cloud_coverage,
            )
            # Calling result() propagates download errors before analysis starts.
            before_future.result()
            after_future.result()

        result = analyze_satellite_pair(
            str(before_path),
            str(after_path),
            output_dir=ENVIRONMENTAL_DIR,
            result_id=result_id,
        )

        result["analysis_id"] = result_id
        result["site_name"] = site["site_name"]
        result["site"] = site["site_name"]
        result["comparison"] = (
            f"{data.before_start.isoformat()} to {data.before_end.isoformat()} vs "
            f"{data.after_start.isoformat()} to {data.after_end.isoformat()}"
        )
        result["before_start"] = data.before_start.isoformat()
        result["before_end"] = data.before_end.isoformat()
        result["after_start"] = data.after_start.isoformat()
        result["after_end"] = data.after_end.isoformat()
        for key in ("ndvi_map", "ndwi_map"):
            path = ENVIRONMENTAL_DIR / Path(str(result.get(key) or "")).name
            if result.get(key) and path.is_file():
                with Image.open(path) as image:
                    store_image(path.name, image, "PNG")
                path.unlink()
            result[key] = map_url(result.get(key))

        if not result.get("warning"):
            result["warning"] = (
                "NDVI and NDWI are satellite-derived indicators. Review image coverage "
                "and other evidence before concluding that environmental damage occurred."
            )

        result["record_id"] = save_environmental_record(data.site_id, data, result)

        return {
            "status": "success",
            "message": "Environmental satellite analysis completed.",
            "analysis": result,
        }

    except HTTPException:
        raise
    except Exception as error:
        print("Environmental analysis error:", repr(error))
        raise HTTPException(status_code=500, detail=f"Environmental analysis failed: {str(error)}")
    finally:
        # The downloads are also kept in the satellite cache.
        before_path.unlink(missing_ok=True)
        after_path.unlink(missing_ok=True)


# Every logged-in user may read these: they come only from the public Sentinel-2
# archive (see fetch_satellite_image_with_scl) and do not say who ran them.
@app.get("/environmental/analyses")
def environmental_analysis_history(site_id: int | None = None):
    return get_environmental_records(site_id)


@app.get("/environmental/analyses/{analysis_id}")
def environmental_analysis_detail(analysis_id: str):
    record = get_environmental_record(analysis_id)
    if not record:
        raise HTTPException(status_code=404, detail="Environmental analysis not found.")
    return record


@app.get("/environmental/comparison")
def get_environmental_comparison(site_id: int | None = None):
    records = get_environmental_records(site_id)
    if records:
        latest = records[0]
        # Frontend's previous comparison view can also consume this structure.
        return latest

    summary_file = ENVIRONMENTAL_DIR / "summary.json"
    if summary_file.exists():
        try:
            with open(summary_file, "r", encoding="utf-8") as file:
                summary = json.load(file)
            summary["ndvi_map"] = "/environmental-assets/ndvi_change.png"
            summary["ndwi_map"] = "/environmental-assets/ndwi_change.png"
            return summary
        except json.JSONDecodeError:
            raise HTTPException(status_code=500, detail="Environmental summary JSON is invalid.")

    raise HTTPException(status_code=404, detail="No environmental analysis found for this site.")


# ============================================================
# EXISTING SIAMESE U-NET ANALYSIS HISTORY
# ============================================================
def visible_analysis(request, analysis_id):
    analysis = get_analysis_by_id(analysis_id)
    if analysis is None or not can_see(request, analysis.get("user_id")):
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    return analysis


@app.get("/analyses")
def analysis_history(request: Request, site_id: int | None = None):
    return get_analyses(user_scope(request), site_id)


@app.get("/analyses/{analysis_id}")
def single_analysis(analysis_id: int, request: Request):
    return visible_analysis(request, analysis_id)


@app.delete("/analyses/{analysis_id}")
def remove_analysis(analysis_id: int, request: Request):
    from database import delete_analysis
    visible_analysis(request, analysis_id)
    deleted = delete_analysis(analysis_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis record not found.")
    return {"status": "success", "message": "Analysis deleted successfully."}


# ============================================================
# ALERTS
# ============================================================
@app.get("/alerts")
def environmental_alerts(request: Request):
    return get_alerts(user_scope(request))


@app.patch("/alerts/{alert_id}/status")
def change_alert_status(alert_id: int, data: AlertStatusUpdate):
    if data.status not in ["Open", "Resolved"]:
        raise HTTPException(status_code=400, detail="Status must be Open or Resolved.")
    updated = update_alert_status(alert_id, data.status)
    if not updated:
        raise HTTPException(status_code=404, detail="Alert not found.")
    return {"status": "success", "message": f"Alert marked as {data.status}.", "alert_id": alert_id}


# ============================================================
# EXISTING SIAMESE U-NET IMAGE UPLOAD ANALYSIS (PRESERVED)
# ============================================================
# Formats the server reads, checked from the file's content, not its name.
IMAGE_FORMATS = {"JPEG", "PNG", "TIFF", "WEBP", "BMP"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
# A ZIP dataset: its own size, and how many image pairs it may hold.
MAX_ZIP_MB = int(os.getenv("MINEWATCH_MAX_ZIP_MB", "300"))
MAX_ZIP_PAIRS = int(os.getenv("MINEWATCH_MAX_ZIP_PAIRS", "20"))


def check_image_file(path):
    """Refuse anything that is not a readable image, before it is queued."""
    try:
        with Image.open(path) as image:
            if image.format not in IMAGE_FORMATS:
                raise HTTPException(
                    status_code=415,
                    detail=f"{image.format} images are not supported. Use JPG, PNG, TIFF or WebP.",
                )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="This file is not an image the server can read.")


async def save_upload(upload, path, max_bytes):
    """Stream an upload to disk in pieces, so a big file never sits in memory."""
    written = 0
    with open(path, "wb") as target:
        while chunk := await upload.read(1024 * 1024):
            written += len(chunk)
            if written > max_bytes:
                target.close()
                Path(path).unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=f"{upload.filename or 'A file'} is larger than {max_bytes // (1024 * 1024)} MB.",
                )
            target.write(chunk)
    if written == 0:
        Path(path).unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")


def decode_image(path):
    """Open an image, refusing sizes that would exhaust memory. Returns (image, size)."""
    with Image.open(path) as source:
        # The size is known before the pixels are unpacked.
        if source.width * source.height > MAX_IMAGE_MEGAPIXELS * 1_000_000:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"This image is too large ({source.width} × {source.height}); "
                    f"the limit is {MAX_IMAGE_MEGAPIXELS:g} megapixels."
                ),
            )
        uploaded_size = source.size
        # A JPEG can be unpacked at a smaller size directly, which saves memory.
        source.draft("RGB", shrunk_size(source.size))
        image = source.convert("RGB")
        image.load()
        return image, uploaded_size


def run_change_detection(before_path, after_path, site_id, user_id, names, on_stage=lambda stage: None):
    """Run the model on two image files and save the result. Returns the API response."""
    started = perf_counter()
    timings = {}
    if model is None:
        raise HTTPException(status_code=503, detail="Trained Siamese U-Net model is unavailable.")

    on_stage("preprocessing")
    stage_started = perf_counter()
    try:
        before, original_size = decode_image(before_path)
        after, _ = decode_image(after_path)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid image file: it may be damaged or incomplete.")

    if before.size != after.size:
        before_shape = before.width / before.height
        after_shape = after.width / after.height
        if abs(before_shape - after_shape) > 0.03 * before_shape:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"The images have different shapes ({before.width} × {before.height} and "
                    f"{after.width} × {after.height}). Use two images of the same area."
                ),
            )
        # Same area at a different resolution: match the after image to the before.
        after = after.resize(before.size, Image.Resampling.LANCZOS)

    analysis_size = shrunk_size(before.size)
    if analysis_size != before.size:
        before = before.resize(analysis_size, Image.Resampling.LANCZOS)
        after = after.resize(analysis_size, Image.Resampling.LANCZOS)
    timings["preprocessing_seconds"] = round(perf_counter() - stage_started, 3)

    on_stage("inference")
    stage_started = perf_counter()
    prediction_mask, model_name = predict_change(before, after, model=model)
    timings["model_inference_seconds"] = round(perf_counter() - stage_started, 3)

    on_stage("results")
    stage_started = perf_counter()
    changed_pixels = prediction_mask.astype(bool, copy=False)
    mask_image = Image.fromarray(np.where(changed_pixels, 255, 0).astype(np.uint8))

    # Red overlay, with integer arithmetic instead of float arrays.
    overlay_array = np.asarray(after, dtype=np.uint8).copy()
    changed_rgb = overlay_array[changed_pixels].astype(np.uint16)
    changed_rgb[:, 0] = (changed_rgb[:, 0] * 55 + 11475) // 100
    changed_rgb[:, 1] = (changed_rgb[:, 1] * 55) // 100
    changed_rgb[:, 2] = (changed_rgb[:, 2] * 55) // 100
    overlay_array[changed_pixels] = changed_rgb.astype(np.uint8)
    overlay_image = Image.fromarray(overlay_array)

    result_id = uuid4().hex[:12]
    mask_filename = f"{result_id}_mask.png"
    overlay_filename = f"{result_id}_overlay.jpg"
    before_filename = f"{result_id}_before.jpg"
    after_filename = f"{result_id}_after.jpg"
    store_image(mask_filename, mask_image, "PNG")
    store_image(overlay_filename, overlay_image, "JPEG")
    # Smaller copies of the inputs, so the result page and report can show them.
    store_image(before_filename, before, "JPEG")
    store_image(after_filename, after, "JPEG")

    total_pixels = int(prediction_mask.size)
    changed_count = int(np.count_nonzero(prediction_mask))
    changed_percentage = round((changed_count / total_pixels) * 100, 2) if total_pixels else 0

    analysis_id = save_analysis({
        "result_id": result_id,
        "site_id": site_id,
        "user_id": user_id,
        "before_filename": names[0],
        "after_filename": names[1],
        # Names in the stored_files table (older rows hold disk paths).
        "mask_path": mask_filename,
        "overlay_path": overlay_filename,
        "model_name": model_name,
        "threshold": model.decision_threshold,
        "total_pixels": total_pixels,
        "changed_pixels": changed_count,
        "changed_area_percentage": changed_percentage,
        "image_width": before.width,
        "image_height": before.height,
    })
    timings["results_seconds"] = round(perf_counter() - stage_started, 3)
    timings["total_seconds"] = round(perf_counter() - started, 3)
    print("Change detection timing:", timings)

    return {
        "status": "success",
        "message": "Change detection completed successfully.",
        "analysis_id": analysis_id,
        "result_id": result_id,
        "site_id": site_id,
        "model": model_name,
        "device": DEVICE_INFO,
        "threshold": model.decision_threshold,
        "image_dimensions": {"width": before.width, "height": before.height},
        "original_dimensions": {"width": original_size[0], "height": original_size[1]},
        "resized": tuple(original_size) != before.size,
        "metrics": {
            "total_pixels": total_pixels,
            "changed_pixels": changed_count,
            "changed_area_percentage": changed_percentage,
        },
        "timings": timings,
        "results": {
            "mask_url": f"/outputs/{mask_filename}",
            "overlay_url": f"/outputs/{overlay_filename}",
            "before_url": f"/outputs/{before_filename}",
            "after_url": f"/outputs/{after_filename}",
        },
    }


def check_site(site_id):
    if site_id is not None and get_site_by_id(site_id) is None:
        raise HTTPException(status_code=400, detail="Invalid mining site ID.")


@app.post("/analyze")
async def analyze_images(
    request: Request,
    before_image: UploadFile = File(...),
    after_image: UploadFile = File(...),
    site_id: int | None = Form(default=None),
):
    """Run an analysis and wait for it. The page uses /analysis-jobs instead."""
    if model is None:
        raise HTTPException(status_code=503, detail="Trained Siamese U-Net model is unavailable.")
    await run_in_threadpool(check_site, site_id)
    with TemporaryDirectory() as folder:
        before_path, after_path = Path(folder) / "before", Path(folder) / "after"
        await save_upload(before_image, before_path, MAX_UPLOAD_MB * 1024 * 1024)
        await save_upload(after_image, after_path, MAX_UPLOAD_MB * 1024 * 1024)
        check_image_file(before_path)
        check_image_file(after_path)

        def run():
            # In a thread, so the server keeps answering other requests meanwhile.
            with jobs.model_lock:
                return run_change_detection(
                    before_path, after_path, site_id, request.state.user["id"],
                    (before_image.filename, after_image.filename),
                )

        try:
            return await run_in_threadpool(run)
        except HTTPException:
            raise
        except Exception as error:
            print("Analysis error:", repr(error))
            raise HTTPException(status_code=500, detail="Change detection failed because of a server problem.")


def run_job(job, before_path, after_path, on_stage):
    return run_change_detection(
        before_path, after_path, job["site_id"], job["user_id"],
        (job["before_filename"], job["after_filename"]), on_stage,
    )


@app.post("/analysis-jobs", status_code=202)
async def queue_analysis(
    request: Request,
    before_image: UploadFile = File(...),
    after_image: UploadFile = File(...),
    site_id: int | None = Form(default=None),
):
    """Save the two images and queue the analysis; answers at once."""
    if model is None:
        raise HTTPException(status_code=503, detail="Trained Siamese U-Net model is unavailable.")
    # Database calls go to a thread: they can wait for the network.
    await run_in_threadpool(check_site, site_id)
    job_id = jobs.new_job_id()
    before_path, after_path = jobs.upload_paths(job_id)
    try:
        await save_upload(before_image, before_path, MAX_UPLOAD_MB * 1024 * 1024)
        await save_upload(after_image, after_path, MAX_UPLOAD_MB * 1024 * 1024)
        check_image_file(before_path)
        check_image_file(after_path)
    except Exception:
        before_path.unlink(missing_ok=True)
        after_path.unlink(missing_ok=True)
        raise

    def create():
        jobs.create_job(job_id, request.state.user["id"], site_id,
                        before_image.filename, after_image.filename)
        if jobs.INLINE:
            jobs.run_now(job_id)
        return jobs.get_job(job_id)

    return await run_in_threadpool(create)


BEFORE_WORDS = {"before", "im1", "t1", "old", "a"}
AFTER_WORDS = {"after", "im2", "t2", "new", "b"}


def pair_key(member_name):
    """('folder/stem', 'before'|'after') for an image in a ZIP, or None."""
    path = PurePosixPath(member_name)
    parts = re.split(r"[_\-\s.]+", path.stem.lower())
    side = ("before" if parts[-1] in BEFORE_WORDS
            else "after" if parts[-1] in AFTER_WORDS else None)
    if side is None:
        return None
    return f"{path.parent}/{'_'.join(parts[:-1])}", side


@app.post("/analysis-jobs/zip", status_code=202)
async def queue_zip_dataset(
    request: Request,
    dataset: UploadFile = File(...),
    site_id: int | None = Form(default=None),
):
    """Queue one analysis per before/after pair in a ZIP file. Files that are not
    used are listed with the reason, never dropped silently."""
    if jobs.INLINE:
        raise HTTPException(
            status_code=501,
            detail="ZIP datasets need a background worker, which this server does not run. "
                   "Upload image pairs one at a time.",
        )
    if model is None:
        raise HTTPException(status_code=503, detail="Trained Siamese U-Net model is unavailable.")
    await run_in_threadpool(check_site, site_id)
    with TemporaryDirectory() as folder:
        archive_path = Path(folder) / "dataset.zip"
        await save_upload(dataset, archive_path, MAX_ZIP_MB * 1024 * 1024)
        # Unpacking can take a while, so it runs in a thread.
        return await run_in_threadpool(queue_archive, archive_path, site_id, request.state.user["id"])


def queue_archive(archive_path, site_id, user_id):
    created, rejected = [], []
    try:
        archive = zipfile.ZipFile(archive_path)
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="This file is not a valid ZIP archive.")

    with archive:
        pairs = {}
        for member in archive.infolist():
            if member.is_dir() or "__MACOSX" in member.filename:
                continue
            name = member.filename
            if PurePosixPath(name).suffix.lower() not in IMAGE_EXTENSIONS:
                rejected.append({"file": name, "reason": "Not an image (JPG, PNG, TIFF, WebP)."})
                continue
            if member.file_size > MAX_UPLOAD_MB * 1024 * 1024:
                rejected.append({"file": name, "reason": f"Larger than {MAX_UPLOAD_MB} MB."})
                continue
            key = pair_key(name)
            if key is None:
                rejected.append({
                    "file": name,
                    "reason": "Name does not end in before/after (or im1/im2), so it has no pair.",
                })
                continue
            pairs.setdefault(key[0], {})[key[1]] = member

        for key, sides in sorted(pairs.items()):
            if len(sides) < 2:
                missing = "after" if "before" in sides else "before"
                rejected.append({"file": next(iter(sides.values())).filename,
                                 "reason": f"No matching {missing} image."})
                continue
            if len(created) >= MAX_ZIP_PAIRS:
                rejected += [{"file": m.filename, "reason": f"Over the limit of {MAX_ZIP_PAIRS} pairs per ZIP."}
                             for m in sides.values()]
                continue
            job_id = jobs.new_job_id()
            paths = dict(zip(("before", "after"), jobs.upload_paths(job_id)))
            try:
                for side, member in sides.items():
                    with archive.open(member) as source, open(paths[side], "wb") as target:
                        shutil.copyfileobj(source, target, 1024 * 1024)
                    check_image_file(paths[side])
            except Exception as error:
                for path in paths.values():
                    path.unlink(missing_ok=True)
                reason = getattr(error, "detail", None) or "Could not be read."
                rejected += [{"file": m.filename, "reason": reason} for m in sides.values()]
                continue
            jobs.create_job(job_id, user_id, site_id,
                            sides["before"].filename, sides["after"].filename)
            created.append(jobs.get_job(job_id))

    if not created and not rejected:
        raise HTTPException(status_code=400, detail="The ZIP file is empty.")
    return {"jobs": created, "rejected": rejected}


def visible_job(request, job_id):
    job = jobs.get_job(job_id)
    if job is None or not can_see(request, job.get("user_id")):
        raise HTTPException(status_code=404, detail="Analysis job not found.")
    return job


@app.get("/analysis-jobs")
def recent_jobs(request: Request):
    return jobs.list_jobs(user_scope(request))


@app.get("/analysis-jobs/{job_id}")
def job_status(job_id: str, request: Request):
    return visible_job(request, job_id)



# ============================================================
# PDF REPORT GENERATION
# ============================================================
@app.get("/reports/analysis/{analysis_id}")
def download_analysis_report(analysis_id: int, request: Request):
    analysis = visible_analysis(request, analysis_id)
    try:
        with TemporaryDirectory() as folder:
            # The report reads its images from files.
            result_id = analysis["result_id"]
            analysis["before_path"] = f"{result_id}_before.jpg"
            analysis["after_path"] = f"{result_id}_after.jpg"
            for key in ("mask_path", "overlay_path", "before_path", "after_path"):
                name = Path(str(analysis.get(key) or "")).name
                stored = get_file(name) if FILE_NAME.match(name) else None
                if stored:
                    path = Path(folder) / name
                    path.write_bytes(stored[0])
                    analysis[key] = str(path)
            report_path = generate_analysis_report(analysis)
        return FileResponse(
            path=str(report_path),
            media_type="application/pdf",
            filename=f"MineWatch_Report_{analysis['result_id']}.pdf",
        )
    except Exception as error:
        print("PDF generation error:", repr(error))
        raise HTTPException(status_code=500, detail="The PDF report could not be created because of a server problem.")
