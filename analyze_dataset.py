import numpy as np
from pathlib import Path
from PIL import Image

DATA_DIR = Path("data/processed")

LOCATIONS = ["India_03", "India_06"]

print("\nMINEWATCH AI - DATASET ANALYSIS")

for location in LOCATIONS:

    print(f"\n========== {location} ==========")

    folder = DATA_DIR / location

    mask_files = sorted(
        (folder / "masks").glob("*.png")
    )

    total_pixels = 0
    white_pixels = 0
    black_pixels = 0

    positive_patches = 0
    empty_patches = 0
    full_patches = 0

    percentages = []

    for mask_path in mask_files:

        with Image.open(mask_path) as image:
            mask = np.array(image.convert("L"))

        binary = mask > 127

        white = int(binary.sum())
        total = binary.size
        black = total - white

        percentage = white / total * 100

        total_pixels += total
        white_pixels += white
        black_pixels += black

        percentages.append(percentage)

        if white == 0:
            empty_patches += 1

        elif white == total:
            full_patches += 1

        else:
            positive_patches += 1

    print("Total patches:", len(mask_files))

    print("Mixed patches:", positive_patches)

    print("Empty patches:", empty_patches)

    print("Full patches:", full_patches)

    print(
        "Overall changed percentage:",
        round(white_pixels / total_pixels * 100, 2)
    )

    print(
        "Average patch change percentage:",
        round(np.mean(percentages), 2)
    )

    print(
        "Median patch change percentage:",
        round(np.median(percentages), 2)
    )

    print(
        "Minimum patch change percentage:",
        round(np.min(percentages), 2)
    )

    print(
        "Maximum patch change percentage:",
        round(np.max(percentages), 2)
    )

print("\nDataset analysis completed!")
