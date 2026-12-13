import rasterio
from pathlib import Path

file_path = Path("data/satellite/jharia_2020_test.tif")

if not file_path.exists():
    raise FileNotFoundError(file_path)

with rasterio.open(file_path) as src:

    print("\n===== SENTINEL-2 IMAGE DETAILS =====")

    print("Width:", src.width)
    print("Height:", src.height)
    print("Bands:", src.count)
    print("Data Type:", src.dtypes)
    print("CRS:", src.crs)
    print("Bounds:", src.bounds)
    print("Resolution:", src.res)

    for i in range(1, src.count + 1):

        band = src.read(i)

        print(f"\nBand {i}")
        print("Minimum:", band.min())
        print("Maximum:", band.max())
        print("Mean:", band.mean())
        print("Shape:", band.shape)
        