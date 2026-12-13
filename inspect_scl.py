import rasterio
import numpy as np

files = [
    "data/satellite/jharia_2020_scl.tif",
    "data/satellite/jharia_2025_scl.tif"
]

for file_path in files:

    print("\n============================")
    print("FILE:", file_path)
    print("============================")

    with rasterio.open(file_path) as src:

        print("Dimensions:", src.width, "x", src.height)
        print("Total bands:", src.count)

        if src.count != 6:
            print("ERROR: Expected 6 bands!")
            continue

        scl = src.read(6)

        classes, counts = np.unique(
            np.rint(scl).astype(np.int16),
            return_counts=True
        )

        total = counts.sum()

        print("\nSCL CLASS DISTRIBUTION:")

        class_names = {
            0: "No data",
            1: "Saturated or defective",
            2: "Dark area pixels",
            3: "Cloud shadows",
            4: "Vegetation",
            5: "Bare soil",
            6: "Water",
            7: "Unclassified",
            8: "Medium probability clouds",
            9: "High probability clouds",
            10: "Thin cirrus",
            11: "Snow or ice"
        }

        for cls, count in zip(classes, counts):

            percentage = (count / total) * 100

            print(
                f"Class {cls} - "
                f"{class_names.get(cls, 'Unknown')}: "
                f"{count} pixels ({percentage:.2f}%)"
            )
