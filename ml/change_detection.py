from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import numpy as np
import rasterio
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "outputs" / "change_detection"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

VALID_SCL_CLASSES = (2, 4, 5, 6)

# Lower DPI reduces map-rendering time and file size.
# Increase to 150 if you need higher-resolution report images.
MAP_DPI = 120


# ==========================================
# LOAD SATELLITE IMAGE
# ==========================================

def load_satellite(image_path):
    """Load a six-band Sentinel-2 TIFF and calculate NDVI/NDWI."""
    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(f"Satellite image not found: {image_path}")

    with rasterio.open(image_path) as src:
        if src.count < 6:
            raise ValueError(
                "Satellite image must contain 6 bands including SCL."
            )

        # One multi-band read is more efficient than six separate read calls.
        bands = src.read(
            indexes=(1, 2, 3, 4, 5, 6),
            out_dtype="float32",
        )

    blue, green, red, nir, swir, scl = bands

    valid_mask = np.isin(scl, VALID_SCL_CLASSES)

    # Exclude non-finite or out-of-range reflectance values.
    for band in (blue, green, red, nir, swir):
        valid_mask &= np.isfinite(band)
        valid_mask &= (band >= 0.0) & (band <= 1.0)

    # Calculate indices with np.divide to avoid allocating temporary
    # arrays through boolean-indexed numerator/denominator expressions.
    ndvi = np.full(red.shape, np.nan, dtype=np.float32)
    ndvi_denominator = nir + red
    ndvi_valid = valid_mask & (np.abs(ndvi_denominator) > 1e-6)

    np.divide(
        nir - red,
        ndvi_denominator,
        out=ndvi,
        where=ndvi_valid,
    )

    ndwi = np.full(green.shape, np.nan, dtype=np.float32)
    ndwi_denominator = green + nir
    ndwi_valid = valid_mask & (np.abs(ndwi_denominator) > 1e-6)

    np.divide(
        green - nir,
        ndwi_denominator,
        out=ndwi,
        where=ndwi_valid,
    )

    valid_mask &= np.isfinite(ndvi) & np.isfinite(ndwi)

    return {
        "ndvi": ndvi,
        "ndwi": ndwi,
        "valid_mask": valid_mask,
        "height": red.shape[0],
        "width": red.shape[1],
    }


# ==========================================
# SAVE CHANGE MAP
# ==========================================

def save_map(
    data,
    title,
    filename,
    cmap="RdYlGn",
    vmin=-1,
    vmax=1,
):
    output_path = Path(filename)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Use a local figure and close it explicitly to release memory.
    fig, ax = plt.subplots(figsize=(8, 6))

    masked_data = np.ma.masked_invalid(data)
    image = ax.imshow(
        masked_data,
        cmap=cmap,
        vmin=vmin,
        vmax=vmax,
        interpolation="nearest",
    )

    ax.set_title(title, fontsize=13, fontweight="bold")
    fig.colorbar(image, ax=ax, label="Index Change", fraction=0.046, pad=0.04)
    ax.axis("off")
    fig.tight_layout()

    fig.savefig(
        output_path,
        dpi=MAP_DPI,
        bbox_inches="tight",
        pil_kwargs={"compress_level": 1},
    )
    plt.close(fig)

    return output_path


# ==========================================
# ANALYZE SATELLITE IMAGE PAIR
# ==========================================

def analyze_satellite_pair(
    before_path,
    after_path,
    output_dir=None,
    result_id="environmental",
):
    started = perf_counter()

    if output_dir is None:
        output_dir = OUTPUT_DIR

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("\nLoading BEFORE and AFTER satellite images...")

    # Read the two independent GeoTIFFs concurrently.
    with ThreadPoolExecutor(max_workers=2) as executor:
        before_future = executor.submit(load_satellite, before_path)
        after_future = executor.submit(load_satellite, after_path)
        before = before_future.result()
        after = after_future.result()

    load_seconds = perf_counter() - started

    if before["ndvi"].shape != after["ndvi"].shape:
        raise ValueError(
            "Before and after satellite images must have identical dimensions."
        )

    # ======================================
    # VALID PIXEL COVERAGE
    # ======================================

    before_valid = before["valid_mask"]
    after_valid = after["valid_mask"]
    common_valid = before_valid & after_valid

    total_pixels = int(common_valid.size)
    common_pixels = int(np.count_nonzero(common_valid))

    if total_pixels == 0:
        raise ValueError("Satellite image contains no pixels.")

    if common_pixels < 100:
        raise ValueError(
            "Insufficient common valid pixels. "
            "Try another date range or cloud coverage."
        )

    valid_before_percent = round(
        np.count_nonzero(before_valid) / total_pixels * 100, 2
    )
    valid_after_percent = round(
        np.count_nonzero(after_valid) / total_pixels * 100, 2
    )
    common_valid_percent = round(
        common_pixels / total_pixels * 100, 2
    )

    print("\nSatellite data quality:")
    print("Before valid coverage:", valid_before_percent, "%")
    print("After valid coverage:", valid_after_percent, "%")
    print("Common valid coverage:", common_valid_percent, "%")

    # ======================================
    # CALCULATE INDEX DIFFERENCES
    # ======================================

    ndvi_change = np.full(
        before["ndvi"].shape, np.nan, dtype=np.float32
    )
    ndwi_change = np.full(
        before["ndwi"].shape, np.nan, dtype=np.float32
    )

    np.subtract(
        after["ndvi"],
        before["ndvi"],
        out=ndvi_change,
        where=common_valid,
    )
    np.subtract(
        after["ndwi"],
        before["ndwi"],
        out=ndwi_change,
        where=common_valid,
    )

    # Compute statistics without creating large boolean-indexed copies
    # for each intermediate expression.
    mean_ndvi_before = float(np.mean(before["ndvi"], where=common_valid))
    mean_ndvi_after = float(np.mean(after["ndvi"], where=common_valid))
    mean_ndwi_before = float(np.mean(before["ndwi"], where=common_valid))
    mean_ndwi_after = float(np.mean(after["ndwi"], where=common_valid))
    mean_ndvi_change = float(np.mean(ndvi_change, where=common_valid))
    mean_ndwi_change = float(np.mean(ndwi_change, where=common_valid))

    ndvi_decrease_count = int(
        np.count_nonzero(common_valid & (ndvi_change < -0.10))
    )
    ndvi_decrease_percent = round(
        ndvi_decrease_count / common_pixels * 100, 2
    )

    calculation_seconds = perf_counter() - started - load_seconds

    # ======================================
    # GENERATE MAPS
    # ======================================

    ndvi_filename = f"{result_id}_ndvi_change.png"
    ndwi_filename = f"{result_id}_ndwi_change.png"

    ndvi_path = output_dir / ndvi_filename
    ndwi_path = output_dir / ndwi_filename

    save_map(
        ndvi_change,
        "NDVI Change - Before vs After",
        ndvi_path,
        cmap="RdYlGn",
        vmin=-1,
        vmax=1,
    )
    save_map(
        ndwi_change,
        "NDWI Change - Before vs After",
        ndwi_path,
        cmap="BrBG",
        vmin=-1,
        vmax=1,
    )

    map_seconds = perf_counter() - started - load_seconds - calculation_seconds

    # ======================================
    # DATA QUALITY WARNING
    # ======================================

    if common_valid_percent < 60:
        warning = (
            "Low common valid pixel coverage. Clouds, shadows or invalid "
            "satellite pixels may affect the comparison. Results are preliminary "
            "and should not be treated as confirmed environmental damage."
        )
    elif common_valid_percent < 80:
        warning = (
            "Moderate satellite data coverage. Some cloud or shadow contamination "
            "may remain. Review satellite maps before drawing conclusions."
        )
    else:
        warning = (
            "Good common valid pixel coverage. NDVI and NDWI changes are "
            "remote-sensing indicators and should be independently reviewed."
        )

    # ======================================
    # FINAL RESULT
    # ======================================

    result = {
        "mean_ndvi_before": round(mean_ndvi_before, 4),
        "mean_ndvi_after": round(mean_ndvi_after, 4),
        "mean_ndwi_before": round(mean_ndwi_before, 4),
        "mean_ndwi_after": round(mean_ndwi_after, 4),
        "mean_ndvi_change": round(mean_ndvi_change, 4),
        "mean_ndwi_change": round(mean_ndwi_change, 4),
        "ndvi_decrease_over_0_10_percent": ndvi_decrease_percent,
        "valid_before_percent": valid_before_percent,
        "valid_after_percent": valid_after_percent,
        "valid_2020_percent": valid_before_percent,
        "valid_2025_percent": valid_after_percent,
        "common_valid_coverage_percent": common_valid_percent,
        "total_pixels": total_pixels,
        "common_valid_pixels": common_pixels,
        "ndvi_map": f"/environmental-assets/{ndvi_filename}",
        "ndwi_map": f"/environmental-assets/{ndwi_filename}",
        "warning": warning,
    }

    total_seconds = perf_counter() - started

    print("\n================================")
    print("ENVIRONMENTAL ANALYSIS COMPLETE")
    print("================================")
    print("Mean NDVI Change:", result["mean_ndvi_change"])
    print("Mean NDWI Change:", result["mean_ndwi_change"])
    print("NDVI Decrease:", ndvi_decrease_percent, "%")
    print("Warning:", warning)

    print("\nPROCESSING TIME")
    print("------------------------------")
    print(f"Image loading:       {load_seconds:.2f}s")
    print(f"Index calculations:  {calculation_seconds:.2f}s")
    print(f"Map generation:      {map_seconds:.2f}s")
    print(f"Total processing:    {total_seconds:.2f}s")

    return result
