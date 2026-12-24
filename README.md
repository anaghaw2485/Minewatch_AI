# MineWatch AI

Satellite monitoring for mining sites. Register a site on a map, compare two
time periods, and review changes in land, vegetation and water.

## What it does

| Page | What you get |
| --- | --- |
| Mining Sites, Interactive Map | Register sites by clicking on a map and see their status |
| Satellite Analysis | Upload a before and an after image; a Siamese U-Net marks changed pixels |
| Environmental Monitoring | Fetches real Sentinel-2 images for a site and compares vegetation (NDVI) and water (NDWI) |
| Environmental Alerts | Opens an alert when 15% or more of an uploaded image is marked as changed |
| Analytics, Reports | Trends across analyses and downloadable PDF reports |

**Built with:** React + Vite + Tailwind, FastAPI, SQLite, ONNX Runtime,
Copernicus Sentinel-2.

## Run it on your computer

You need Python 3.12 and a current Node.js LTS version. Commands are for Windows
PowerShell, starting in the project folder.

**1. Backend**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python manage_users.py add YOUR_NAME
uvicorn backend:app --reload
```

`manage_users.py` asks for a password and creates your login (see [Accounts](#accounts)).
The API runs at http://127.0.0.1:8000, with interactive docs at `/docs`.

**2. Frontend** (in a second terminal)

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173.

**3. Satellite access.** Environmental Monitoring needs a free
[Copernicus Data Space](https://dataspace.copernicus.eu/) account. Create an OAuth
client there and put its ID and secret in `.env`. Everything else works without it.

## Accounts

Everything needs a login, and there is no public sign-up. An admin can change data. A
viewer can look and download reports, but not change anything.

```powershell
python manage_users.py add NAME            # admin
python manage_users.py add NAME --viewer   # can only look
python manage_users.py password NAME       # new password, logs the account out everywhere
python manage_users.py remove NAME
python manage_users.py list
```

A login lasts 7 days. After 10 wrong passwords in a row, that name has to wait 15 minutes.
Back up the database at any time with `python backup_db.py`, even while the app runs.

On a host where you cannot run commands, set `MINEWATCH_ADMIN_USERNAME` and
`MINEWATCH_ADMIN_PASSWORD`. They create the first admin when there are no accounts yet,
and are ignored after that. Always serve a deployed site over HTTPS.

## Tests

```powershell
pip install -r requirements-dev.txt
pytest
```

## Settings

`.env.example` lists the backend settings and `frontend/.env.example` the
frontend's. Everything the app saves (the database, result images, reports and
the satellite download cache) goes into `MINEWATCH_DATA_DIR`, which defaults to
the project folder. With Turso settings, the data lives in Turso instead.

## Deploying for free (Render and Turso)

The website and the API run on [Render](https://render.com)'s free plan, set up by
[`render.yaml`](render.yaml). Free Render services lose their disk at every
restart, so everything that must last (accounts, sites, results and result
images) is kept in a free [Turso](https://turso.tech) database instead.

What the free plans mean:

- The API sleeps after 15 minutes without visitors. The next visit waits about a
  minute while it wakes up.
- Turso's free plan allows about 5 GB and 10 million row writes a month, far more
  than this app needs. Result images are stored at most 2048 pixels wide to save
  space.
- Turso can restore the database to any moment in the last day. For longer
  safety, keep your own copies (see below).

**1. Create the database.** Sign up at Turso and create a database, in the region
closest to Render's Singapore (for example Mumbai or Singapore). On the database's
page, choose **Connect** and copy its URL (it starts with `libsql://`) and a new
auth token. Put both in your `.env`:

```
TURSO_DATABASE_URL=libsql://...
TURSO_AUTH_TOKEN=...
```

Then check that it works:

```powershell
python check_turso.py
```

**2. Deploy.** Push the branch to GitHub. In Render, choose **New > Blueprint**,
connect the repository and pick the branch. Render asks for six values: the Turso
URL and token, an admin username and a password of at least 10 characters, and
your Copernicus client ID and secret (leave those two empty if you will not use
Environmental Monitoring). Wait for both services to deploy, then open the
website and log in.

`render.yaml` assumes the addresses `https://minewatch-api.onrender.com` and
`https://minewatch-web.onrender.com`. If Render gives either service a different
address (shown at the top of its page), update `MINEWATCH_ALLOWED_ORIGINS` on the
API or `VITE_API_URL` on the website, then redeploy that service.

**Keeping your own copy.** With the Turso settings in your `.env`, run
`python backup_db.py` on your computer. It downloads the whole database into
`backups/` and keeps the newest 14. Keep `.env` private: the token gives full
access to the data.

**Accounts.** After the first start, the admin username and password settings do
nothing, because an account exists. To manage accounts, run `python
manage_users.py` on your computer with the Turso settings in `.env`.

**Running locally against Turso.** With the Turso settings in `.env`, the app on
your computer uses the hosted data too. Remove them to go back to a local
`minewatch.db`.

## The AI model and its limits

The model was trained on one location (India_03, from the MineNetCD dataset) and
tested on a different one (India_06). Results on the test location:

| Precision | Recall | Dice (F1) | IoU |
| --- | --- | --- | --- |
| 23% | 52% | 0.32 | 0.19 |

About three in four pixels it marks as changed are false alarms. Treat its output
as a prompt for human review, not as a measurement. NDVI and NDWI differences are
also indicators: seasons, clouds and farming affect them, and they do not prove
environmental damage.

## Retraining

Install `requirements-ml.txt` and put the MineNetCD images in
`data/MineNetCD/MCD/<location>/` as `im1.jpg`, `im2.jpg` and `ref.png`. Then run,
in order:

```powershell
python ml/preprocess.py
python ml/train.py
python ml/calibrate_threshold.py
python ml/evaluate.py
python ml/export_onnx.py
```

The server loads `checkpoints/minewatch_siamese.onnx`, which takes one image tile at
a time. As written, the export script saves a four-tile version under another name.
To put a new model into the app, set `BATCH_SIZE = 1` and that file name in
`ml/export_onnx.py` before running it.
