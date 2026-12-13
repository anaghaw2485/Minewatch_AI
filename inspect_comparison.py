import rasterio
import numpy as np

files = [
    "data/satellite/jharia_2020_test.tif",
    "data/satellite/jharia_2025_test.tif"
]

for file_path in files:

    print("\n==============================")
    print("FILE:", file_path)
    print("==============================")

    with rasterio.open(file_path) as src:

        print("Dimensions:", src.width, "x", src.height)
        print("CRS:", src.crs)
        print("NoData:", src.nodata)

        for i in range(1, 6):

            band = src.read(i).astype(np.float32)

            valid = np.isfinite(band)

            values = band[valid]

            print(f"\nBand {i}")

            print("Minimum:", np.min(values))
            print("Maximum:", np.max(values))
            print("Mean:", np.mean(values))

            print(
                "Percentiles:",
                np.percentile(values, [1, 25, 50, 75, 99])
            )

            print(
                "Pixels above 1:",
                np.sum(values > 1)
            )

            print(
                "Pixels below 0:",
                np.sum(values < 0)
            )
