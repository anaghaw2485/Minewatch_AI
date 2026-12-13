import json
from pathlib import Path

import numpy as np
import rasterio

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "satellite"
OUTPUT_DIR = BASE_DIR / "outputs" / "change_detection"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def load_data(filename):
    path = DATA_DIR / filename
    with rasterio.open(path) as src:
        return src.read().astype(np.float32)

img2020 = load_data("jharia_2020_scl.tif")
img2025 = load_data("jharia_2025_scl.tif")

# Bands: B02, B03, B04, B08, B11, SCL
def calculate_indices(img):
    blue, green, red, nir, swir, scl = img

    valid = (
        np.isin(scl, [2, 4, 5, 6])
        & np.isfinite(red)
        & np.isfinite(green)
        & np.isfinite(nir)
        & (red >= 0) & (red <= 1)
        & (green >= 0) & (green <= 1)
        & (nir >= 0) & (nir <= 1)
    )

    ndvi = np.divide(
        nir - red, nir + red,
        out=np.zeros_like(nir),
        where=(nir + red) != 0
    )

    ndwi = np.divide(
        green - nir, green + nir,
        out=np.zeros_like(nir),
        where=(green + nir) != 0
    )

    return ndvi, ndwi, valid

ndvi20, ndwi20, valid20 = calculate_indices(img2020)
ndvi25, ndwi25, valid25 = calculate_indices(img2025)

common = valid20 & valid25
ndvi_change = ndvi25 - ndvi20
ndwi_change = ndwi25 - ndwi20

if not np.any(common):
    raise ValueError("No common valid pixels found.")

summary = {
    "site": "Jharia Coal Mining Region",
    "comparison": "2020 vs 2025",
    "valid_2020_percent": round(float(valid20.mean() * 100), 2),
    "valid_2025_percent": round(float(valid25.mean() * 100), 2),
    "common_valid_coverage_percent": round(float(common.mean() * 100), 2),
    "mean_ndvi_change": round(float(ndvi_change[common].mean()), 4),
    "mean_ndwi_change": round(float(ndwi_change[common].mean()), 4),
    "ndvi_decrease_over_0_10_percent": round(
        float((ndvi_change[common] < -0.10).mean() * 100), 2
    ),
    "ndvi_increase_over_0_10_percent": round(
        float((ndvi_change[common] > 0.10).mean() * 100), 2
    ),
    "warning": (
        "Preliminary satellite comparison only. Cloud contamination and "
        "limited common valid coverage mean these results are not confirmed "
        "evidence of vegetation loss or environmental damage."
    )
}

output_file = OUTPUT_DIR / "summary.json"

with open(output_file, "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=4)

print("Environmental summary saved:", output_file)
print(json.dumps(summary, indent=4))