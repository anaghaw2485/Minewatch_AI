# MineWatch AI

Satellite monitoring for mining sites. Register a site on a map, compare two
time periods, and review changes in land, vegetation and water.

![Demo page with real model results](docs/screenshots/demo.png)

| Overview | Sites on the map | On a phone |
| --- | --- | --- |
| ![Overview](docs/screenshots/overview.png) | ![Map](docs/screenshots/map.png) | ![Phone](docs/screenshots/phone.png) |

The demo shows MineNetCD test locations the model never saw in training. Red
marks the pixels the model thinks changed; the scores compare it with the
dataset's hand-drawn reference.

## What it does

| Page | What you get |
| --- | --- |
| Try Demo | Real model results on three test mines, with no account needed and no wait. A signed-in user can run one live |
| Mining Sites, Interactive Map | Register sites by clicking on a map, with mining type, state and district; search, filter and see each site's analyses |
| Satellite Analysis | Upload a before and an after image, or a ZIP of many pairs; a Siamese U-Net marks changed pixels. Analyses run in the background with live stages |
| Environmental Monitoring | Fetches real Sentinel-2 images for a site and compares vegetation (NDVI) and water (NDWI) |
| Environmental Alerts | Opens an alert when 15% or more of an uploaded image is marked as changed |
| Analytics, Reports | Trends across analyses and downloadable PDF reports |

**Built with:** PyTorch (training), ONNX Runtime (serving), FastAPI, React + Vite +
Tailwind, Leaflet maps, SQLite or Turso, Copernicus Sentinel-2.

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

A new database starts with 12 well-known open-pit mines on the map: coal, copper,
gold, iron ore, diamonds and lignite, in India, the Americas, Australia, Europe
and Asia. Their coordinates are approximate. To add them to a database made
before they existed, run `python sample_sites.py`. It adds only the missing ones.

**3. Satellite access.** Environmental Monitoring needs a free
[Copernicus Data Space](https://dataspace.copernicus.eu/) account. Create an OAuth
client there and put its ID and secret in `.env`. Everything else works without it.

## Accounts

Anyone can sign up on the login page. A sign-up always creates an **analyst**,
who can run analyses and sees only their own results. Nobody can sign up as an
admin. An **admin** sees and manages everything: sites, alerts and every
analysis. A **viewer** sees the sites and Sentinel-2 results but runs nothing.
Log in with the username or the email address.

| Data | Who can see it |
|---|---|
| Uploaded images, analyses, jobs, alerts, PDF reports | the owner, and admins |
| How many analyses a site has | admins: all; others: only their own |
| Sentinel-2 results (made from public satellite data) and the site list | every logged-in user |

Admins manage all sites; there are no administrators for a single site.

```powershell
python manage_users.py add NAME            # admin
python manage_users.py add NAME --analyst  # runs analyses, sees only its own
python manage_users.py add NAME --viewer   # sees sites and Sentinel-2 results
python manage_users.py password NAME       # new password, logs the account out everywhere
python manage_users.py remove NAME
python manage_users.py list
```

- **Passwords** are hashed with Argon2id at the OWASP-recommended settings.
  Accounts from older versions, hashed with scrypt, still work, and are
  upgraded the next time they log in.
- **Sessions** last 7 days. Only a hash of each login token is stored.
- **Rate limits:** after 10 wrong passwords, that name waits 15 minutes from
  that address. After 50 from all addresses together, the name waits too. One
  address can create at most 5 accounts an hour.
- **Login limits behind a proxy:** `MINEWATCH_CLIENT_IP_HEADER` names the header
  in which the host puts the visitor's real address. After deploying, run
  `python check_login_limit.py https://YOUR-API-ADDRESS`. It tries to get round
  the limit with made-up addresses, for a name that does not exist.
- **Unused images:** `python cleanup_images.py` lists stored images that no
  analysis uses, and changes nothing. With `--apply` it asks for confirmation,
  saves copies and a log in `backups/image-cleanup/`, then deletes them.
- **Backups:** run `python backup_db.py` at any time, even while the app runs.

On a host where you cannot run commands, set `MINEWATCH_ADMIN_USERNAME` and
`MINEWATCH_ADMIN_PASSWORD`. They create the first admin when there are no accounts yet,
and are ignored after that. Always serve a deployed site over HTTPS.

## How an analysis runs

1. The browser shrinks images above 16 megapixels, so any photo can be
   chosen. It uploads with a progress bar.
2. The server streams the upload to a temporary file and checks from the
   content, not the file name, that it is a JPG, PNG, TIFF or WebP image. It
   then answers at once with a job id. (On Vercel it runs the analysis first
   and answers with the result; see below.)
3. One background worker runs jobs in order, so the server keeps answering
   other requests during inference. The page polls the job and shows each
   stage: images received, preparing, running the model, saving results.
4. The result is saved: change mask, overlay, and smaller copies of the inputs
   for the page and the PDF report. The uploaded files are deleted.

**ZIP datasets:** put each area in its own folder as `before` and `after`
images (or `im1` and `im2`, as in MineNetCD), or name files `name_before` and
`name_after`. Each pair becomes its own job, up to 20 pairs per ZIP. Every file
that is not used is listed with the reason.

**Demo:** `python ml/make_demo.py` runs the model on three MineNetCD test
locations and writes the results to `frontend/public/demo/`. The demo page
shows those files, so it opens instantly even while the server is asleep.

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

## Deploying for free (Vercel and Turso)

Both the website and the API run on [Vercel](https://vercel.com)'s free Hobby
plan, as two projects from the same repository. The data is kept in a free
[Turso](https://turso.tech) database (create it as in step 1 of the Render
section below).

What changes on Vercel, set by its environment variables:

- Each analysis runs inside its own upload request, because Vercel stops
  background work once a response is sent. The page shows "Analysing on the
  server" until the result arrives. One request may take at most 5 minutes;
  images are analysed at up to 8 megapixels, which takes about 1 to 2 minutes.
- One request may carry at most 4.5 MB, so the browser compresses the two
  images to fit. ZIP datasets are not offered.
- The API queries Turso directly (`MINEWATCH_TURSO_REMOTE=1`). Check this on
  your computer first with `python check_turso.py --remote`.

**The API project.** In Vercel choose **Add New > Project**, import the
repository, keep the root directory as the repository root and set the
framework preset to **Other**. [`vercel.json`](vercel.json) sends every request
to [`api/index.py`](api/index.py). Add these environment variables:

| Name | Value |
|---|---|
| `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` | from Turso |
| `MINEWATCH_TURSO_REMOTE` | `1` |
| `MINEWATCH_RUN_JOBS_INLINE` | `1` |
| `MINEWATCH_MAX_REQUEST_MB` | `4.5` |
| `MINEWATCH_ANALYSIS_MEGAPIXELS` | `8` |
| `MINEWATCH_DATA_DIR` | `/tmp/minewatch` |
| `MINEWATCH_ORT_THREADS` | `1` |
| `MINEWATCH_CLIENT_IP_HEADER` | `x-vercel-forwarded-for`; then run `check_login_limit.py` |
| `MINEWATCH_ALLOWED_ORIGINS` | the website's address, for example `https://minewatch-web.vercel.app` |
| `MINEWATCH_ADMIN_USERNAME`, `MINEWATCH_ADMIN_PASSWORD` | only used if no account exists yet |
| `CDSE_CLIENT_ID`, `CDSE_CLIENT_SECRET` | Copernicus, for Environmental Monitoring |

**The website project.** Import the same repository again, set the root
directory to `frontend` (Vercel detects Vite) and add `VITE_API_URL` with the
API project's address. [`frontend/vercel.json`](frontend/vercel.json) makes
links such as `/demo` open the app.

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

The model is a Siamese U-Net trained on the MineNetCD dataset (100 mining
locations). The locations are split so the model is never tested on a place it
learned from: 74 for training, 10 for choosing the decision threshold and 16 for
the final test (the list is in `ml/split.json`). The test runs on whole images,
tile by tile, as the app does. Results on the 16 test locations, threshold 0.83:

| | Precision | Recall | Dice (F1) | IoU |
| --- | --- | --- | --- | --- |
| This model, all test pixels | 32% | 58% | 0.41 | 0.26 |
| Previous model, all test pixels | 26% | 24% | 0.25 | 0.14 |
| This model, India_06 only | 34% | 54% | 0.42 | 0.26 |
| Previous model, India_06 only | 23% | 52% | 0.32 | 0.19 |

The average Dice per location is 0.52 (the previous model: 0.21). Results vary a
lot by place: Dice is 0.7 to 0.8 at America1, Congo3 and South Africa14, but
below 0.2 at Ukraine_02 and Russia_03. Overall about two in three pixels it marks
as changed are false alarms. Treat its output as a prompt for human review, not
as a measurement. NDVI and NDWI differences are also indicators: seasons, clouds
and farming affect them, and they do not prove environmental damage.

**Image size matters.** The model learned mines at the dataset's original ground
scale, so shrinking an image costs a lot of accuracy. Measured on three test
locations (Dice score):

| Analysed at | America1 | Hungary_04 | Russia_01 |
| --- | --- | --- | --- |
| Full size | 0.82 | 0.67 | 0.59 |
| 8 megapixels | 0.69 | 0.67 | 0.07 |
| 4 megapixels | 0.62 | 0.61 | 0.11 |

So avoid shrinking where you can. The browser shrinks images above 16 megapixels
before upload. The server analyses what it receives at full size by default, but
the hosted setups (Render and Vercel) shrink it to 8 megapixels
(`MINEWATCH_ANALYSIS_MEGAPIXELS`) to fit their memory and time limits, so expect
lower accuracy there for larger images. When the server shrinks an image, the
result page says so. A 14.5-megapixel image takes about 35 seconds on
4 laptop CPU threads; Render's free plan is several times slower, so analyses
run in the background and the page shows each stage.

## Retraining

Training needs an NVIDIA GPU. Install `requirements-ml.txt`, then the CUDA build
of PyTorch:

```powershell
pip install torch==2.15.0+cu132 --index-url https://download.pytorch.org/whl/cu132
```

Put the MineNetCD images in `data/MCD/<location>/` as `im1.jpg`, `im2.jpg` and
`ref.png`. Then run, in order:

```powershell
python ml/preprocess.py           # split by location, cut tiles into data/patches
python ml/train.py                # 20 rounds; resumes if stopped, --fresh starts over
python ml/evaluate.py --calibrate # choose the threshold on the validation locations
python ml/evaluate.py             # final test, saved to checkpoints/test_results.json
python ml/export_onnx.py          # writes checkpoints/minewatch_siamese.onnx for the app
```
