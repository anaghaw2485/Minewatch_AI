from pathlib import Path

import numpy as np
import rasterio
from PIL import Image


def calculate_index(numerator, denominator):

    result = np.zeros_like(numerator, dtype=np.float32)

    valid = np.abs(denominator) > 1e-8

    result[valid] = (
        numerator[valid] / denominator[valid]
    )

    return np.clip(result, -1, 1)


def analyze_environmental_impact(tiff_path, output_dir):

    tiff_path = Path(tiff_path)
    output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    with rasterio.open(tiff_path) as src:

        blue = src.read(1)
        green = src.read(2)
        red = src.read(3)
        nir = src.read(4)
        swir = src.read(5)

        profile = src.profile.copy()

    # NDVI
    ndvi = calculate_index(
        nir - red,
        nir + red
    )

    # NDWI (McFeeters)
    ndwi = calculate_index(
        green - nir,
        green + nir
    )

    # Preliminary spectral indicators
    vegetation_mask = ndvi > 0.30
    water_mask = ndwi > 0.20

    vegetation_percentage = (
        np.mean(vegetation_mask) * 100
    )

    water_percentage = (
        np.mean(water_mask) * 100
    )

    # NIR-SWIR difference: exploratory land-surface indicator
    land_indicator = calculate_index(
        nir - swir,
        nir + swir
    )

    # Save NDVI
    ndvi_path = output_dir / "ndvi.tif"

    with rasterio.open(
        ndvi_path,
        "w",
        **{
            **profile,
            "count": 1,
            "dtype": "float32"
        }
    ) as dst:

        dst.write(ndvi.astype(np.float32), 1)

    # Save NDWI
    ndwi_path = output_dir / "ndwi.tif"

    with rasterio.open(
        ndwi_path,
        "w",
        **{
            **profile,
            "count": 1,
            "dtype": "float32"
        }
    ) as dst:

        dst.write(ndwi.astype(np.float32), 1)

    # Save visualizations
    ndvi_visual = np.uint8(
        ((ndvi + 1) / 2) * 255
    )

    ndwi_visual = np.uint8(
        ((ndwi + 1) / 2) * 255
    )

    Image.fromarray(ndvi_visual).save(
        output_dir / "ndvi_visual.png"
    )

    Image.fromarray(ndwi_visual).save(
        output_dir / "ndwi_visual.png"
    )

    return {

        "vegetation_percentage": round(
            float(vegetation_percentage), 2
        ),

        "water_percentage": round(
            float(water_percentage), 2
        ),

        "mean_ndvi": round(
            float(np.mean(ndvi)), 4
        ),

        "mean_ndwi": round(
            float(np.mean(ndwi)), 4
        ),

        "mean_land_indicator": round(
            float(np.mean(land_indicator)), 4
        ),

        "files": {
            "ndvi": str(ndvi_path),
            "ndwi": str(ndwi_path)
        }

    }