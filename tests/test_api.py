"""API tests. They use a temporary database and fake satellite images, so no
Copernicus account or internet connection is needed."""
import io
import os
import sqlite3
import threading
import zipfile

# Never use the real accounts in .env: no Copernicus calls, no Turso database.
for name in ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET", "TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN"):
    os.environ[name] = ""

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from PIL import Image
from rasterio.transform import from_origin

import auth
from sample_sites import OLD_PLACEHOLDERS, SAMPLE_SITES, insert_missing
import backend
import database
import jobs

PASSWORD = "correct horse battery"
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


# Every test runs twice: with Python's sqlite3, used on your own computer, and
# with Turso's libsql library, used when the data is hosted on Turso.
@pytest.fixture(params=["sqlite", "libsql"])
def db_path(request, tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    database.close_connections()
    request.addfinalizer(database.close_connections)
    monkeypatch.setattr(database, "ENGINE", request.param)
    monkeypatch.setattr(database, "DB_PATH", path)
    monkeypatch.setattr(backend, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(backend, "ENVIRONMENTAL_DIR", tmp_path)
    monkeypatch.setattr(backend, "fetch_satellite_image_with_scl", fake_satellite)
    monkeypatch.setenv("MINEWATCH_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("MINEWATCH_ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setattr(auth, "_failures", {})
    monkeypatch.setattr(auth, "_signups", {})
    monkeypatch.setattr(jobs, "UPLOAD_DIR", tmp_path / "uploads")
    return path


def log_in(client, username="admin", password=PASSWORD):
    response = client.post("/auth/login", json={"username": username, "password": password})
    if response.status_code == 200:
        client.headers["Authorization"] = f"Bearer {response.json()['token']}"
    return response


@pytest.fixture
def visitor(db_path):
    """Someone who has the link but no account."""
    with TestClient(backend.app) as test_client:
        yield test_client


@pytest.fixture
def client(visitor):
    assert log_in(visitor).status_code == 200
    return visitor


def png(width=300, height=300):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (120, 110, 90)).save(buffer, "PNG")
    return buffer.getvalue()


def upload(client, before, after):
    return client.post("/analyze", files={
        "before_image": ("before.png", before, "image/png"),
        "after_image": ("after.png", after, "image/png"),
    })


def stored_files():
    with database.get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM stored_files").fetchone()[0]


def test_model_is_loaded(client, monkeypatch):
    health = client.get("/health").json()
    assert health["model_loaded"] is True and health["status"] == "healthy"
    monkeypatch.setattr(jobs, "worker_running", lambda: False)
    assert client.get("/health").json()["status"] == "degraded"


def test_deleting_an_analysis_deletes_its_images_and_job(client):
    kept = upload(client, png(), png()).json()
    job = queue(client, png(), png()).json()
    jobs.wait_until_idle()
    analysis_id = client.get(f"/analysis-jobs/{job['id']}").json()["analysis_id"]
    assert stored_files() == 8
    assert client.delete(f"/analyses/{analysis_id}").status_code == 200
    assert stored_files() == 4
    assert client.get(kept["results"]["mask_url"]).status_code == 200
    assert client.get(f"/analysis-jobs/{job['id']}").status_code == 404


def test_replica_syncs_after_writes_not_after_every_read(monkeypatch):
    class FakeTurso:
        syncs = 0

        def sync(self):
            self.syncs += 1

        def execute(self, sql, parameters=()):
            return sqlite3.connect(":memory:").execute("SELECT 1")

        def commit(self):
            pass

    fake = FakeTurso()
    monkeypatch.setattr(database, "ENGINE", "libsql")
    monkeypatch.setattr(database, "TURSO_DATABASE_URL", "libsql://example")
    monkeypatch.setattr(database, "TURSO_REMOTE", False)
    monkeypatch.setattr(database, "_turso_connection", fake)
    monkeypatch.setattr(database, "_last_sync", database.time.monotonic())

    def run(sql):
        with database.get_connection() as conn:
            conn.execute(sql)

    run("  SELECT 1")
    assert fake.syncs == 0
    run("UPDATE x SET y = 1")
    assert fake.syncs == 1
    # An old copy is refreshed before it is read.
    monkeypatch.setattr(database, "_last_sync", database.time.monotonic() - 60)
    run("SELECT 1")
    assert fake.syncs == 2


def test_unexpected_errors_do_not_reveal_details(client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("secret internal path")

    monkeypatch.setattr(backend, "run_change_detection", broken)
    monkeypatch.setattr(backend, "generate_analysis_report", broken)
    response = upload(client, png(), png())
    assert response.status_code == 500 and "secret" not in response.text
    job = queue(client, png(), png()).json()
    jobs.wait_until_idle()
    failed = client.get(f"/analysis-jobs/{job['id']}").json()
    assert failed["status"] == "failed" and "secret" not in failed["error"]


def test_tiff_uploads_are_read(client):
    buffer = io.BytesIO()
    Image.new("RGB", (300, 300), (120, 110, 90)).save(buffer, "TIFF")
    assert upload(client, buffer.getvalue(), buffer.getvalue()).status_code == 200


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
    assert history.json()[0]["analysis_id"] == analysis["analysis_id"]
    # Deleting the site removes its analyses and their maps.
    assert client.get(analysis["ndvi_map"]).status_code == 200
    client.delete(f"/sites/{site_id}")
    assert stored_files() == 0
    assert client.get("/environmental/analyses/missing").status_code == 404


def test_existing_database_is_upgraded_without_losing_rows(db_path):
    database.initialize_database()  # the older table layout
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO environmental_analyses (site_id, start_date, end_date, mean_ndvi_change) "
            "VALUES (1, '2020-01-01', '2025-01-01', -0.2)"
        )
    with TestClient(backend.app) as client:
        log_in(client)
        rows = client.get("/environmental/analyses").json()
    assert [row["mean_ndvi_change"] for row in rows] == [-0.2]


def test_site_without_coordinates_is_rejected(client):
    site_id = database.add_site("NO_COORDS", "No coordinates", "Nowhere")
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


def test_every_route_needs_a_login(visitor):
    for path, operations in backend.app.openapi()["paths"].items():
        if path in backend.PUBLIC_PATHS:
            continue
        for method in operations:
            url = path.replace("{site_id}", "1").replace("{analysis_id}", "1").replace("{alert_id}", "1")
            assert visitor.request(method, url).status_code == 401, f"{method} {path}"
    for url in ("/outputs/x.png", "/environmental-assets/x.png"):
        assert visitor.get(url).status_code == 401
    visitor.headers["Authorization"] = "Bearer made-up"
    assert visitor.delete("/sites/1").status_code == 401
    assert len(database.get_sites()) == len(SAMPLE_SITES)


def test_browser_can_read_the_login_error(visitor):
    origin = {"Origin": backend.ALLOWED_ORIGINS[0]}
    response = visitor.get("/sites", headers=origin)
    assert response.headers["access-control-allow-origin"] == origin["Origin"]
    preflight = visitor.options("/sites/1", headers={
        **origin, "Access-Control-Request-Method": "DELETE",
        "Access-Control-Request-Headers": "authorization",
    })
    assert preflight.status_code == 200


def test_viewer_can_look_but_not_change(visitor):
    auth.add_user("guest", PASSWORD, auth.VIEWER)
    user = log_in(visitor, "guest").json()["user"]
    assert (user["username"], user["role"]) == ("guest", "viewer")
    assert visitor.get("/sites").status_code == 200
    assert visitor.delete("/sites/1").status_code == 403
    assert visitor.post("/sites", json=SITE).status_code == 403
    assert upload(visitor, png(), png()).status_code == 403
    assert visitor.post("/auth/logout").status_code == 200


def test_login_ends_on_logout_expiry_and_password_change(visitor, monkeypatch):
    log_in(visitor)
    assert visitor.get("/auth/me").json()["username"] == "admin"
    visitor.post("/auth/logout")
    assert visitor.get("/auth/me").status_code == 401

    log_in(visitor)
    auth.set_password("admin", "another long password")
    assert visitor.get("/auth/me").status_code == 401
    assert log_in(visitor).status_code == 401

    monkeypatch.setattr(auth, "SESSION_SECONDS", -1)
    assert log_in(visitor, password="another long password").status_code == 200
    assert visitor.get("/auth/me").status_code == 401


def test_password_guessing_is_stopped(visitor):
    for _ in range(auth.MAX_FAILURES):
        assert log_in(visitor, password="wrong").status_code == 401
    assert log_in(visitor).status_code == 429


def wrong_login(visitor, headers):
    return visitor.post("/auth/login", headers=headers,
                        json={"username": "admin", "password": "wrong"}).status_code


def test_limit_uses_the_hosts_address_header(visitor, monkeypatch):
    monkeypatch.setattr(backend, "CLIENT_IP_HEADER", "True-Client-IP")
    # The visitor changes X-Forwarded-For; the host's own header stays the same.
    codes = [wrong_login(visitor, {"X-Forwarded-For": f"10.0.0.{n}", "True-Client-IP": "9.9.9.9"})
             for n in range(auth.MAX_FAILURES + 1)]
    assert codes == [401] * auth.MAX_FAILURES + [429]
    # Someone at another address is not locked out.
    assert wrong_login(visitor, {"True-Client-IP": "8.8.8.8"}) == 401


def test_faked_addresses_cannot_guess_forever(visitor, monkeypatch):
    monkeypatch.setattr(backend, "CLIENT_IP_HEADER", "True-Client-IP")
    monkeypatch.setattr(auth, "MAX_ACCOUNT_FAILURES", 4)
    codes = [wrong_login(visitor, {"True-Client-IP": f"10.0.0.{n}"}) for n in range(3)]
    assert log_in(visitor).status_code == 200  # does not reset the count for the guesser
    codes += [wrong_login(visitor, {"True-Client-IP": f"10.0.1.{n}"}) for n in range(2)]
    assert codes == [401] * 4 + [429]


def test_missing_address_header_is_not_replaced_by_a_forged_one(visitor, monkeypatch):
    monkeypatch.setattr(backend, "CLIENT_IP_HEADER", "CF-Connecting-IP")
    codes = [wrong_login(visitor, {"X-Forwarded-For": f"10.0.0.{n}"}) for n in range(auth.MAX_FAILURES + 1)]
    assert codes[-1] == 429


def test_username_and_email_share_one_limit(visitor, monkeypatch):
    monkeypatch.setattr(auth, "MAX_FAILURES", 4)
    sign_up(visitor)
    codes = [visitor.post("/auth/login", json={"username": name, "password": "wrong"}).status_code
             for name in ("priya", "priya@example.com", "PRIYA", "Priya@example.com", "priya")]
    assert codes == [401] * 4 + [429]


def test_secrets_are_stored_hashed(client, db_path):
    token = client.headers["Authorization"].removeprefix("Bearer ")
    with sqlite3.connect(db_path) as conn:
        stored = str(conn.execute("SELECT * FROM users").fetchall()
                     + conn.execute("SELECT * FROM sessions").fetchall())
    assert PASSWORD not in stored and token not in stored
    with pytest.raises(ValueError):
        auth.add_user("weak", "short", auth.ADMIN)


def test_huge_images_are_refused_before_unpacking(client, monkeypatch):
    monkeypatch.setattr(backend, "MAX_IMAGE_MEGAPIXELS", 0.05)  # the test images have 0.09
    response = upload(client, png(), png())
    assert response.status_code == 413
    assert "too large" in response.json()["detail"]


def test_big_images_are_shrunk_not_refused(client, monkeypatch):
    monkeypatch.setattr(backend, "ANALYSIS_MEGAPIXELS", 0.02)  # the test images have 0.06
    response = upload(client, png(300, 200), png(300, 200))
    assert response.status_code == 200
    body = response.json()
    assert body["resized"] is True
    assert body["original_dimensions"] == {"width": 300, "height": 200}
    width, height = body["image_dimensions"]["width"], body["image_dimensions"]["height"]
    assert width * height <= 20_000 and abs(width / height - 1.5) < 0.02


def test_same_area_at_another_size_is_matched(client):
    response = upload(client, png(300, 200), png(600, 400))
    assert response.status_code == 200
    assert response.json()["image_dimensions"] == {"width": 300, "height": 200}


def test_different_shapes_are_refused_clearly(client):
    response = upload(client, png(300, 200), png(200, 300))
    assert response.status_code == 400
    assert "same area" in response.json()["detail"]


def test_backup_is_a_working_copy(client, db_path, tmp_path, monkeypatch):
    import backup_db
    monkeypatch.setattr(backup_db, "DB_PATH", db_path)
    target = tmp_path / "copy.db"
    monkeypatch.setattr("sys.argv", ["backup_db.py", str(target)])
    backup_db.main()
    with sqlite3.connect(target) as conn:
        assert conn.execute("SELECT COUNT(*) FROM mining_sites").fetchone()[0] == len(SAMPLE_SITES)
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1


def test_one_setting_moves_all_stored_files(tmp_path):
    import os
    import subprocess
    import sys
    code = (
        "import backend, database, ml.satellite_api as s, reports.report_generator as r;"
        "print(database.DB_PATH, backend.OUTPUT_DIR, s.CACHE_DIR, r.REPORT_DIR, sep='|')"
    )
    env = {**os.environ, "MINEWATCH_DATA_DIR": str(tmp_path)}
    env.pop("MINEWATCH_DB_PATH", None)
    output = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                            text=True, check=True).stdout.strip().splitlines()[-1]
    for path in output.split("|"):
        assert path.startswith(str(tmp_path)), path


def test_deleted_starter_sites_stay_deleted(client):
    first = client.get("/sites").json()[0]["id"]
    assert client.delete(f"/sites/{first}").status_code == 200
    database.initialize_database()  # what every restart does
    assert first not in [site["id"] for site in client.get("/sites").json()]


def test_sample_sites_have_map_coordinates(client):
    sites = client.get("/sites").json()
    assert len(sites) == len(SAMPLE_SITES)
    assert all(-90 <= site["latitude"] <= 90 and -180 <= site["longitude"] <= 180 for site in sites)


def test_sample_site_command_adds_only_missing_sites(client):
    first = client.get("/sites").json()[0]["id"]
    client.delete(f"/sites/{first}")
    with database.get_connection() as conn:
        assert insert_missing(conn) == 1
        assert insert_missing(conn) == 0


def test_older_database_gets_the_sample_mines_once(db_path):
    database.initialize_database()
    with database.get_connection() as conn:  # make it look like an older database
        conn.execute("DELETE FROM mining_sites")
        conn.execute("DELETE FROM app_settings")
        for code, name in OLD_PLACEHOLDERS:
            conn.execute(
                "INSERT INTO mining_sites (site_code, site_name, location) VALUES (?, ?, 'x')",
                (code, name),
            )
        used = conn.execute("SELECT id FROM mining_sites WHERE site_code = 'India_03'").fetchone()[0]
        conn.execute(
            "INSERT INTO environmental_analyses (site_id, start_date, end_date) "
            "VALUES (?, '2020-01-01', '2025-01-01')",
            (used,),
        )
    database.initialize_database()  # what the next deploy does
    codes = {site["site_code"] for site in database.get_sites()}
    # The used placeholder stays; the unused ones go; the mines arrive.
    assert codes == {"India_03"} | {site[0] for site in SAMPLE_SITES}
    deleted = database.get_sites()[0]["id"]
    database.delete_site(deleted)
    database.initialize_database()  # later restarts change nothing
    assert deleted not in [site["id"] for site in database.get_sites()]


def test_result_images_are_kept_in_the_database(client, tmp_path):
    analysis = upload(client, png(), png()).json()
    for url in analysis["results"].values():
        assert client.get(url).status_code == 200
    # Nothing left on disk that a restart on a free host would wipe.
    assert not list(tmp_path.glob("*_mask.png")) and not list(tmp_path.glob("*_overlay.*"))
    assert client.get("/outputs/missing.png").status_code == 404
    assert client.get("/outputs/..%2Ftest.db").status_code == 404


def test_deleting_a_site_keeps_its_analyses(client):
    site_id = client.post("/sites", json=SITE).json()["site_id"]
    response = client.post("/analyze", data={"site_id": site_id}, files={
        "before_image": ("b.png", png(), "image/png"), "after_image": ("a.png", png(), "image/png"),
    })
    client.delete(f"/sites/{site_id}")
    analysis = client.get(f"/analyses/{response.json()['analysis_id']}").json()
    assert analysis["site_id"] is None


# ---------------- Sign-up, roles and privacy ----------------

NEW_USER = {"name": "Priya Rao", "email": "Priya@Example.com", "username": "priya",
            "password": "a-long-enough-password"}


def sign_up(visitor, **changes):
    return visitor.post("/auth/signup", json={**NEW_USER, **changes})


def as_user(token):
    test_client = TestClient(backend.app)
    test_client.headers["Authorization"] = f"Bearer {token}"
    return test_client


def test_sign_up_makes_an_analyst_who_is_logged_in(visitor):
    response = sign_up(visitor, role="admin")  # asking to be admin does nothing
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["role"] == "analyst" and body["user"]["email"] == "priya@example.com"
    me = as_user(body["token"]).get("/auth/me").json()
    assert me["username"] == "priya" and me["name"] == "Priya Rao"


def test_sign_up_refuses_duplicates_and_bad_details(visitor):
    assert sign_up(visitor).status_code == 201
    assert sign_up(visitor, email="other@example.com").json()["detail"] == "That username is taken."
    assert sign_up(visitor, username="PRIYA", email="x@example.com").status_code == 409
    assert "email" in sign_up(visitor, username="priya2", email="priya@example.COM").json()["detail"]
    assert sign_up(visitor, username="p2", email="not-an-email").status_code == 400
    assert sign_up(visitor, username="ab", email="ab@example.com").status_code == 400
    assert sign_up(visitor, username="pq", email="pq@example.com", password="short").status_code == 400


def test_log_in_with_email_or_username(visitor):
    sign_up(visitor)
    for name in ("priya", "PRIYA@example.com", " Priya "):
        response = visitor.post("/auth/login", json={"username": name, "password": NEW_USER["password"]})
        assert response.status_code == 200, name
    assert visitor.post("/auth/login", json={"username": "priya", "password": "wrong-password"}).status_code == 401


def test_sign_up_is_rate_limited(visitor):
    for number in range(auth.MAX_SIGNUPS_PER_HOUR):
        assert sign_up(visitor, username=f"user{number}", email=f"u{number}@example.com").status_code == 201
    assert sign_up(visitor, username="onemore", email="more@example.com").status_code == 429


def test_analyst_sees_only_own_analyses_and_cannot_manage(client, visitor):
    admin_analysis = upload(client, png(), png()).json()
    analyst = as_user(sign_up(visitor).json()["token"])

    # Admin-only actions
    assert analyst.post("/sites", json={**SITE, "site_code": "X1"}).status_code == 403
    assert analyst.delete("/sites/1").status_code == 403
    assert analyst.delete(f"/analyses/{admin_analysis['analysis_id']}").status_code == 404

    # Someone else's results are invisible
    assert analyst.get("/analyses").json() == []
    for url in (f"/analyses/{admin_analysis['analysis_id']}",
                f"/reports/analysis/{admin_analysis['analysis_id']}",
                admin_analysis["results"]["mask_url"]):
        assert analyst.get(url).status_code == 404, url
    assert analyst.get("/dashboard/stats").json()["total_analyses"] == 0

    # Own analysis works end to end
    own = analyst.post("/analyze", files={
        "before_image": ("b.png", png(), "image/png"), "after_image": ("a.png", png(), "image/png"),
    }).json()
    assert [row["id"] for row in analyst.get("/analyses").json()] == [own["analysis_id"]]
    for url in own["results"].values():
        assert analyst.get(url).status_code == 200, url
    assert analyst.get(f"/reports/analysis/{own['analysis_id']}").content[:4] == b"%PDF"
    # The admin sees both
    assert len(client.get("/analyses").json()) == 2
    assert analyst.delete(f"/analyses/{own['analysis_id']}").status_code == 200


def test_private_results_stay_private_and_satellite_results_are_shared(client, visitor):
    site_id = client.get("/sites").json()[0]["id"]
    private = client.post("/analyze", data={"site_id": site_id}, files={
        "before_image": ("b.png", png(), "image/png"), "after_image": ("a.png", png(), "image/png"),
    }).json()
    job = queue(client, png(), png()).json()
    jobs.wait_until_idle()
    with database.get_connection() as conn:
        conn.execute("INSERT INTO environmental_alerts (analysis_id, site_id, severity, message) "
                     "VALUES (?, ?, 'High', 'private')", (private["analysis_id"], site_id))
    satellite = client.post("/environmental/analyze", json={"site_id": site_id, **PERIODS}).json()["analysis"]

    analyst = as_user(sign_up(visitor).json()["token"])
    auth.add_user("guest", PASSWORD, auth.VIEWER)
    viewer = as_user(auth.login("guest", PASSWORD, "test")[0])
    for user in (analyst, viewer):
        for url in private["results"].values():
            name = url.rsplit("/", 1)[-1]
            assert user.get(url).status_code == 404
            # The public map address must not serve private images.
            assert user.get(f"/environmental-assets/{name}").status_code == 404
        assert user.get(f"/analyses/{private['analysis_id']}").status_code == 404
        assert user.get(f"/reports/analysis/{private['analysis_id']}").status_code == 404
        assert user.get(f"/analysis-jobs/{job['id']}").status_code == 404
        for url in ("/analyses", "/analysis-jobs", "/alerts", f"/analyses?site_id={site_id}"):
            assert user.get(url).json() == [], url
        stats = user.get("/dashboard/stats").json()
        assert stats["total_analyses"] == stats["open_alerts"] == 0
        assert all(s["analysis_count"] == 0 and s["last_analysis_at"] is None for s in user.get("/sites").json())
        # Sentinel-2 results are public data, open to every account, without who ran them.
        shared = user.get("/environmental/analyses").json()
        assert len(shared) == 1 and not {"user_id", "username"} & set(shared[0])
        assert user.get(satellite["ndvi_map"]).status_code == 200
        assert user.post("/environmental/analyze", json={"site_id": site_id, **PERIODS}).status_code == 403
        assert user.patch("/alerts/1/status", json={"status": "Resolved"}).status_code == 403
    assert next(s for s in client.get("/sites").json() if s["id"] == site_id)["analysis_count"] == 1


# ---------------- Cleaning up unused images ----------------

def test_cleanup_deletes_only_confirmed_orphans(client, tmp_path, monkeypatch, capsys):
    import cleanup_images
    monkeypatch.setattr(cleanup_images, "DATA_DIR", tmp_path)
    upload(client, png(), png())
    site_id = client.get("/sites").json()[0]["id"]
    client.post("/environmental/analyze", json={"site_id": site_id, **PERIODS})
    orphans = {"aaaaaaaaaaaa_mask.png", "aaaaaaaaaaaa_before.jpg", "bbbbbbbbbbbb_ndvi_change.png"}
    for name in orphans | {"logo.png"}:
        database.save_file(name, b"old", "image/png")
    with database.get_connection() as conn:  # everything is old, also what is in use
        conn.execute("UPDATE stored_files SET created_at = datetime('now', '-3 days')")
    database.save_file("cccccccccccc_mask.png", b"new", "image/png")  # maybe a running analysis
    total = stored_files()

    cleanup_images.main([])
    listed = capsys.readouterr().out
    assert all(name in listed for name in orphans) and "Dry run" in listed
    assert "cccccccccccc" not in listed and "logo.png" not in listed
    for answer in ("", "y", "DELETE 2"):
        monkeypatch.setattr("builtins.input", lambda _, answer=answer: answer)
        with pytest.raises(SystemExit):
            cleanup_images.main(["--apply"])
    assert stored_files() == total and not (tmp_path / "backups").exists()

    monkeypatch.setattr("builtins.input", lambda _: "DELETE 3")
    cleanup_images.main(["--apply"])
    assert stored_files() == total - 3
    assert not any(database.get_file(name) for name in orphans)
    folder = next((tmp_path / "backups" / "image-cleanup").iterdir())
    assert {p.name for p in folder.iterdir()} == orphans | {"deletions.jsonl"}
    log = (folder / "deletions.jsonl").read_text().splitlines()
    assert len(log) == 4 and '"finished"' in log[-1]


# ---------------- Background analysis jobs ----------------

def queue(client, before, after, **form):
    return client.post("/analysis-jobs", data=form, files={
        "before_image": ("before.png", before, "image/png"),
        "after_image": ("after.png", after, "image/png"),
    })


def test_job_answers_at_once_then_finishes(client):
    response = queue(client, png(), png())
    assert response.status_code == 202
    job = response.json()
    assert job["status"] in ("queued", "running") and job["stage"] in jobs.STAGES
    jobs.wait_until_idle()
    done = client.get(f"/analysis-jobs/{job['id']}").json()
    assert done["status"] == "done" and done["stage"] == "done"
    assert done["result"]["analysis_id"] == done["analysis_id"]
    assert client.get(done["result"]["results"]["before_url"]).status_code == 200
    assert job["id"] in [row["id"] for row in client.get("/analysis-jobs").json()]
    # Upload files are deleted after the run.
    assert not any(path.exists() for path in jobs.upload_paths(job["id"]))


def test_damaged_image_fails_the_job_with_a_reason(client):
    damaged = png()[:120]  # a valid header, then the data stops
    job = queue(client, damaged, png()).json()
    jobs.wait_until_idle()
    failed = client.get(f"/analysis-jobs/{job['id']}").json()
    assert failed["status"] == "failed" and "damaged" in failed["error"]


@pytest.mark.parametrize("broken", ["get_job", "_update"])
def test_worker_survives_a_database_error(client, monkeypatch, broken):
    real = getattr(jobs, broken)
    failures = iter([True, True])  # the database is down for two calls, then back

    def flaky(*args, **kwargs):
        if threading.current_thread() is jobs._worker and next(failures, False):
            raise RuntimeError("database offline")
        return real(*args, **kwargs)

    monkeypatch.setattr(jobs, "FAILURE_RETRY_SECONDS", (0, 0, 0))
    monkeypatch.setattr(jobs, broken, flaky)
    first = queue(client, png(), png()).json()
    jobs.wait_until_idle()
    monkeypatch.setattr(jobs, broken, real)
    failed = client.get(f"/analysis-jobs/{first['id']}").json()
    assert failed["status"] == "failed" and failed["error"]
    assert not any(path.exists() for path in jobs.upload_paths(first["id"]))

    second = queue(client, png(), png()).json()
    jobs.wait_until_idle()
    assert client.get(f"/analysis-jobs/{second['id']}").json()["status"] == "done"


def test_files_that_are_not_images_are_refused_before_queueing(client):
    gif = io.BytesIO()
    Image.new("RGB", (40, 40)).save(gif, "GIF")
    assert queue(client, gif.getvalue(), png()).status_code == 415
    assert queue(client, b"just some text", png()).status_code == 400
    assert queue(client, b"", png()).status_code == 400


def test_other_users_cannot_see_a_job(client, visitor):
    job = queue(client, png(), png()).json()
    analyst = as_user(sign_up(visitor).json()["token"])
    assert analyst.get(f"/analysis-jobs/{job['id']}").status_code == 404
    assert analyst.get("/analysis-jobs").json() == []
    jobs.wait_until_idle()


def test_zip_dataset_queues_pairs_and_lists_the_rest(client):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("site1/before.png", png())
        zipped.writestr("site1/after.png", png())
        zipped.writestr("site2/im1.png", png())
        zipped.writestr("site2/im2.png", png())
        zipped.writestr("site2/ref.png", png())
        zipped.writestr("jharia_before.png", png())
        zipped.writestr("notes.txt", "hello")
    response = client.post("/analysis-jobs/zip", files={"dataset": ("d.zip", archive.getvalue(), "application/zip")})
    assert response.status_code == 202
    body = response.json()
    assert len(body["jobs"]) == 2
    reasons = {row["file"]: row["reason"] for row in body["rejected"]}
    assert set(reasons) == {"site2/ref.png", "jharia_before.png", "notes.txt"}
    assert "No matching after" in reasons["jharia_before.png"]
    jobs.wait_until_idle()
    assert all(client.get(f"/analysis-jobs/{job['id']}").json()["status"] == "done" for job in body["jobs"])
    assert client.post("/analysis-jobs/zip", files={"dataset": ("d.zip", b"not a zip", "application/zip")}).status_code == 400


# Serverless hosts (Vercel) stop background threads, so each analysis runs
# inside its own upload request instead.
def test_inline_mode_finishes_in_the_request(client, monkeypatch):
    monkeypatch.setattr(jobs, "INLINE", True)
    job = queue(client, png(), png()).json()
    assert job["status"] == "done" and job["result"]["analysis_id"] == job["analysis_id"]
    assert client.get("/health").json()["features"]["zip_datasets"] is False
    response = client.post("/analysis-jobs/zip", files={"dataset": ("d.zip", b"PK", "application/zip")})
    assert response.status_code == 501


def test_job_stopped_by_the_host_is_marked_failed(client, monkeypatch):
    jobs.create_job("stuck", 1, None, "a.png", "b.png")
    jobs.wait_until_idle()
    with database.get_connection() as conn:
        conn.execute("UPDATE analysis_jobs SET status = 'running', "
                     "updated_at = datetime('now', '-10 minutes') WHERE id = 'stuck'")
    monkeypatch.setattr(jobs, "TIMEOUT_MINUTES", 6)
    job = client.get("/analysis-jobs/stuck").json()
    assert job["status"] == "failed" and "longer than this server allows" in job["error"]


def test_dashboard_counts_pending_analyses(client):
    assert client.get("/dashboard/stats").json()["pending_analyses"] == 0


# ---------------- Mining sites ----------------

def test_site_details_and_its_analyses(client):
    site = {**SITE, "state": "Jharkhand", "district": "Dhanbad", "mining_type": "Coal"}
    site_id = client.post("/sites", json=site).json()["site_id"]
    upload(client, png(), png())  # an analysis without a site
    client.post("/analyze", data={"site_id": site_id}, files={
        "before_image": ("b.png", png(), "image/png"), "after_image": ("a.png", png(), "image/png"),
    })
    saved = next(s for s in client.get("/sites").json() if s["id"] == site_id)
    assert (saved["district"], saved["mining_type"], saved["analysis_count"]) == ("Dhanbad", "Coal", 1)
    assert len(client.get(f"/analyses?site_id={site_id}").json()) == 1
    client.put(f"/sites/{site_id}", json={**site, "mining_type": "Iron ore"})
    assert client.get(f"/sites/{site_id}").json()["mining_type"] == "Iron ore"


def test_old_scrypt_passwords_still_work_and_are_upgraded(visitor):
    salt = b"0123456789abcdef"
    old_hash = f"{salt.hex()}:{auth._scrypt(PASSWORD, salt).hex()}"
    with database.get_connection() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE username = 'admin'", (old_hash,))
    assert log_in(visitor).status_code == 200
    with database.get_connection() as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE username = 'admin'").fetchone()[0]
    assert stored.startswith("$argon2id$")
    visitor.headers.pop("Authorization", None)
    assert log_in(visitor).status_code == 200  # the new hash works too
    assert visitor.post("/auth/login", json={"username": "admin", "password": "wrong password!"}).status_code == 401
