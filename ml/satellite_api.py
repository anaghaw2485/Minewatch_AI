import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

# Copernicus Data Space Ecosystem
TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/"
    "protocol/openid-connect/token"
)
PROCESS_API_URL = "https://sh.dataspace.copernicus.eu/process/v1"
CLIENT_ID = os.getenv("CDSE_CLIENT_ID")
CLIENT_SECRET = os.getenv("CDSE_CLIENT_SECRET")

# Reuse downloaded products across repeated analyses. Cache key includes AOI,
# date window, cloud limit and evalscript so incompatible products are not reused.
PROJECT_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = PROJECT_DIR / "cache" / "satellite"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

_token_lock = threading.Lock()
_cached_token = None
_token_expiry = 0


def get_access_token():
    """Get and briefly cache a Copernicus OAuth token (never log credentials)."""
    global _cached_token, _token_expiry
    with _token_lock:
        if _cached_token and time.time() < _token_expiry - 60:
            return _cached_token
        if not CLIENT_ID or not CLIENT_SECRET:
            raise RuntimeError(
                "Copernicus credentials are missing. Set CDSE_CLIENT_ID and "
                "CDSE_CLIENT_SECRET in the project's .env file."
            )
        response = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=60,
        )
        if not response.ok:
            raise RuntimeError(
                f"Copernicus authentication failed ({response.status_code}): "
                f"{response.text[:500]}"
            )
        token_data = response.json()
        token = token_data.get("access_token")
        if not token:
            raise RuntimeError("Copernicus authentication response had no access token.")
        _cached_token = token
        _token_expiry = time.time() + int(token_data.get("expires_in", 300))
        return token


def _validate_bbox(bbox):
    """Validate bbox in [min_lon, min_lat, max_lon, max_lat] order."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        raise ValueError("bbox must contain [min_longitude, min_latitude, max_longitude, max_latitude].")
    try:
        values = [float(value) for value in bbox]
    except (TypeError, ValueError) as exc:
        raise ValueError("All bbox coordinates must be numeric.") from exc
    min_lon, min_lat, max_lon, max_lat = values
    if not (-180 <= min_lon < max_lon <= 180):
        raise ValueError("Invalid longitude range in bbox.")
    if not (-90 <= min_lat < max_lat <= 90):
        raise ValueError("Invalid latitude range in bbox.")
    return values


def _validate_dates(start_date, end_date):
    if not start_date or not end_date:
        raise ValueError("Both start_date and end_date are required.")
    if str(start_date) > str(end_date):
        raise ValueError("start_date must be earlier than or equal to end_date.")


def _cache_path(evalscript, bbox, start_date, end_date, max_cloud_coverage, width, height):
    identity = "|".join([
        ",".join(f"{value:.7f}" for value in bbox), str(start_date), str(end_date),
        str(max_cloud_coverage), str(width), str(height), evalscript.strip(),
    ])
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.tif"


def _download_process_result(
    evalscript, bands, bbox, start_date, end_date, output_file,
    max_cloud_coverage=20, width=512, height=512, use_cache=True,
):
    """Download a GeoTIFF, reusing a valid cached file when possible."""
    bbox = _validate_bbox(bbox)
    _validate_dates(start_date, end_date)
    try:
        max_cloud_coverage = int(max_cloud_coverage)
        width, height = int(width), int(height)
    except (TypeError, ValueError) as exc:
        raise ValueError("Cloud coverage and image dimensions must be integers.") from exc
    if not 0 <= max_cloud_coverage <= 100:
        raise ValueError("max_cloud_coverage must be between 0 and 100.")
    if not (64 <= width <= 2500 and 64 <= height <= 2500):
        raise ValueError("Image width and height must be between 64 and 2500 pixels.")

    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cached_path = _cache_path(
        evalscript, bbox, start_date, end_date, max_cloud_coverage, width, height
    )

    if use_cache and cached_path.is_file() and cached_path.stat().st_size > 0:
        output_path.write_bytes(cached_path.read_bytes())
        print(f"Satellite cache hit: {cached_path.name}")
        return str(output_path)

    token = get_access_token()
    payload = {
        "input": {
            "bounds": {
                "bbox": bbox,
                "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"},
            },
            "data": [{
                "type": "sentinel-2-l2a",
                "dataFilter": {
                    "timeRange": {
                        "from": f"{start_date}T00:00:00Z",
                        "to": f"{end_date}T23:59:59Z",
                    },
                    "maxCloudCoverage": max_cloud_coverage,
                    "mosaickingOrder": "leastCC",
                },
                "processing": {"harmonizeValues": True},
            }],
        },
        "output": {
            "width": width,
            "height": height,
            "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}],
        },
        "evalscript": evalscript,
    }

    response = requests.post(
        PROCESS_API_URL,
        json=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "image/tiff",
        },
        timeout=(20, 180),
    )
    if not response.ok:
        raise RuntimeError(
            f"Copernicus satellite download failed ({response.status_code}): "
            f"{response.text[:1000]}"
        )
    if not response.content:
        raise RuntimeError("Copernicus returned an empty satellite image.")
    content_type = response.headers.get("Content-Type", "").lower()
    if "json" in content_type or "html" in content_type:
        raise RuntimeError(
            "Copernicus returned a response instead of a GeoTIFF: "
            f"{response.text[:1000]}"
        )

    # Write atomically so an interrupted download never becomes a cache entry.
    temp_output = output_path.with_suffix(output_path.suffix + ".part")
    temp_output.write_bytes(response.content)
    temp_output.replace(output_path)
    if use_cache:
        temp_cache = cached_path.with_suffix(".tif.part")
        temp_cache.write_bytes(response.content)
        temp_cache.replace(cached_path)
    return str(output_path)


FIVE_BAND_EVALSCRIPT = """
//VERSION=3
function setup() {
    return {
        input: [{
            bands: ["B02", "B03", "B04", "B08", "B11"],
            units: ["REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "REFLECTANCE"]
        }],
        output: { bands: 5, sampleType: "FLOAT32" }
    };
}
function evaluatePixel(sample) {
    return [sample.B02, sample.B03, sample.B04, sample.B08, sample.B11];
}
"""

SIX_BAND_SCL_EVALSCRIPT = """
//VERSION=3
function setup() {
    return {
        input: [{
            bands: ["B02", "B03", "B04", "B08", "B11", "SCL"],
            units: ["REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "DN"]
        }],
        output: { bands: 6, sampleType: "FLOAT32" }
    };
}
function evaluatePixel(sample) {
    return [sample.B02, sample.B03, sample.B04, sample.B08, sample.B11, sample.SCL];
}
"""


def fetch_satellite_image(bbox, start_date, end_date, output_file):
    """Download five-band Sentinel-2 L2A GeoTIFF (Blue, Green, Red, NIR, SWIR)."""
    return _download_process_result(
        FIVE_BAND_EVALSCRIPT, 5, bbox, start_date, end_date, output_file,
        max_cloud_coverage=20,
    )


def fetch_satellite_image_with_scl(
    bbox, start_date, end_date, output_file, max_cloud_coverage=20,
    width=512, height=512, use_cache=True,
):
    """Download six-band Sentinel-2 GeoTIFF including SCL cloud classification.

    Set use_cache=False to force a fresh Copernicus request.
    """
    return _download_process_result(
        SIX_BAND_SCL_EVALSCRIPT, 6, bbox, start_date, end_date, output_file,
        max_cloud_coverage=max_cloud_coverage,
        width=width,
        height=height,
        use_cache=use_cache,
    )
