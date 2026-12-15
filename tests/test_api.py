"""API tests. They use a temporary database and fake satellite images, so no
Copernicus account or internet connection is needed."""
import io
import sqlite3

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from PIL import Image
from rasterio.transform import from_origin

import backend
import database

SITE = {
    "site_code": "JHARIA_01", "site_name": "Jharia", "location": "Jharkhand",
    "latitude": 23.75, "longitude": 86.42,
}
PERIODS = {
    "before_start": "2020-01-01", "before_end": "2020-12-31",
    "after_start": "2025-01-01", "after_end": "2025-12-31",
}


def fake_satellite(bbox, start_date, end_date, output_file, **_):
    """Six-band GeoTIFF: healthy vegetation in 2020, bare ground later."""
    nir = 0.45 if start_date.startswith("2020") else 0.20
    values = (0.05, 0.08, 0.10, nir, 0.20, 4)
    bands = np.stack([np.full((64, 64), v, dtype="float32") for v in values])
    with rasterio.open(
        output_file, "w", driver="GTiff", height=64, width=64, count=6,
        dtype="float32", crs="EPSG:4326", transform=from_origin(86, 24, 0.001, 0.001),
    ) as dst:
        dst.write(bands)
    return output_file


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    monkeypatch.setattr(backend, "DB_PATH", path)
    monkeypatch.setattr(backend, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(backend, "ENVIRONMENTAL_DIR", tmp_path)
    monkeypatch.setattr(backend, "fetch_satellite_image_with_scl", fake_satellite)
    return path


@pytest.fixture
def client(db_path):
    with TestClient(backend.app) as test_client:
        yield test_client


def png(width=300, height=300):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (120, 110, 90)).save(buffer, "PNG")
    return buffer.getvalue()


def upload(client, before, after):
    return client.post("/analyze", files={
        "before_image": ("before.png", before, "image/png"),
        "after_image": ("after.png", after, "image/png"),
    })


def test_model_is_loaded(client):
    assert client.get("/health").json()["model_loaded"] is True


def test_site_create_edit_delete(client):
    site_id = client.post("/sites", json=SITE).json()["site_id"]
    assert client.get(f"/sites/{site_id}").json()["latitude"] == 23.75
    assert client.post("/sites", json=SITE).status_code == 409

    edited = {**SITE, "site_name": "Jharia East", "longitude": 86.5}
    assert client.put(f"/sites/{site_id}", json=edited).status_code == 200
    site = client.get(f"/sites/{site_id}").json()
    assert (site["site_name"], site["longitude"]) == ("Jharia East", 86.5)

    client.delete(f"/sites/{site_id}")
    assert client.get(f"/sites/{site_id}").status_code == 404


def test_environmental_result_is_saved_and_readable(client):
    site_id = client.post("/sites", json=SITE).json()["site_id"]
    response = client.post("/environmental/analyze", json={"site_id": site_id, **PERIODS})
    assert response.status_code == 200
    analysis = response.json()["analysis"]
    # NDVI falls from 0.6364 to 0.3333
    assert analysis["mean_ndvi_change"] == pytest.approx(-0.303, abs=0.001)

    history = client.get(f"/environmental/analyses?site_id={site_id}")
    assert history.status_code == 200
    assert history.json()[0]["mean_ndvi_change"] == analysis["mean_ndvi_change"]
    detail = client.get(f"/environmental/analyses/{analysis['analysis_id']}")
    assert detail.json()["before_start"] == "2020-01-01"
    assert client.get("/environmental/analyses/missing").status_code == 404


def test_existing_database_is_upgraded_without_losing_rows(db_path):
    database.initialize_database()  # the older table layout
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO environmental_analyses (site_id, start_date, end_date, mean_ndvi_change) "
            "VALUES (1, '2020-01-01', '2025-01-01', -0.2)"
        )
    with TestClient(backend.app) as client:
        rows = client.get("/environmental/analyses").json()
    assert [row["mean_ndvi_change"] for row in rows] == [-0.2]


def test_site_without_coordinates_is_rejected(client):
    site_id = client.get("/sites").json()[0]["id"]
    response = client.post("/environmental/analyze", json={"site_id": site_id, **PERIODS})
    assert response.status_code == 400


def test_change_detection_and_pdf_report(client):
    response = upload(client, png(), png())
    assert response.status_code == 200
    # Two identical plain images contain no change.
    assert response.json()["metrics"]["changed_area_percentage"] == 0
    report = client.get(f"/reports/analysis/{response.json()['analysis_id']}")
    assert report.content.startswith(b"%PDF")


def test_bad_uploads_are_rejected(client, monkeypatch):
    assert upload(client, png(), png(200, 300)).status_code == 400
    assert upload(client, b"not an image", png()).status_code == 400
    monkeypatch.setattr(backend, "MAX_UPLOAD_MB", 0)
    assert upload(client, png(), png()).status_code == 413
