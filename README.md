# MineWatch AI — 2-day MVP

A small web dashboard for before/after satellite-image change detection at mining sites.
Includes a Siamese U-Net architecture, an upload-based Streamlit dashboard, synthetic demo imagery,
and a simple image-difference baseline so the dashboard works before model training.

## 1. Run the dashboard (Windows / VS Code)

Open PowerShell in this folder:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser. Upload two RGB images of the same area, with matching dimensions.
Or use `data/demo/before.png` and `data/demo/after.png`.

## 2. What works immediately

- Upload before/after image pairs.
- Display both images and a red change overlay.
- Estimate changed-pixel percentage.
- Download the change mask.
- Includes a real shared-encoder Siamese U-Net implementation.

**Important:** without `checkpoints/siamese_unet.pth`, the dashboard uses a classical RGB-difference baseline.
It is useful for a demonstrable MVP, but it is not deep-learning inference and does not classify
deforestation, pit expansion or tailings runoff separately.

## 3. Train the Siamese U-Net

Prepare labelled, aligned image triplets:

```text
data/
  train/
    before/
      tile_001.png
    after/
      tile_001.png
    masks/
      tile_001.png
```

All three files must have the same filename and cover the same ground footprint. The mask is binary:
black (0) = unchanged, white (255) = changed. Use a consistent image size; the starter training script
resizes to 256x256.

Then run:

```powershell
python train.py
```

The trained weights are saved to `checkpoints/siamese_unet.pth`; restart Streamlit to load them.

## 4. Suggested two-day execution plan

**Day 1**
1. Set up environment and run dashboard.
2. Test with demo images and 2–3 real image pairs.
3. Choose one mine site and acquire same-season, cloud-free imagery for two dates.
4. Align/crop images to exactly the same geographic extent and resolution.

**Day 2**
1. Create a small manually labelled change-mask set (even 20–50 tiles is only a prototype).
2. Train the Siamese U-Net and validate on held-out tiles.
3. Add screenshots, limitations, and evaluation metrics to the presentation/report.

## 5. Data and scientific caveats

For a credible result, use georeferenced, comparable imagery (e.g. Sentinel-2 surface reflectance).
Match acquisition season, cloud conditions, projection, pixel size and area of interest. A 10 m Sentinel-2
pixel is not suitable for detecting every narrow runoff channel or small feature. Cloud/shadow, seasonal
vegetation, illumination and registration errors can look like change.

The included baseline only flags pixel differences. A binary change mask does not tell you whether a
change is deforestation, excavation or tailings runoff. That requires labelled examples and a separate
classifier / expert review. Do not present demo outputs as verified environmental damage.

## 6. Next improvements

- Add geospatial reprojection and co-registration (Rasterio / GDAL).
- Use Sentinel-2 bands (B2/B3/B4/B8) and cloud masks.
- Train with a public change-detection dataset plus carefully labelled mining-site samples.
- Add class labels: vegetation loss, excavation expansion, water/tailings change.
- Report precision, recall, F1 and IoU on a held-out test set.
