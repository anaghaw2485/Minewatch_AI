import numpy as np
from pathlib import Path
from PIL import Image

DATA_DIR = Path("data/processed/India_03")

GRID_COLUMNS = 38

VALIDATION_ROWS = {0, 5, 10, 15, 20}


def analyze_split(name, indices):

    empty = 0
    mixed = 0
    full = 0

    total_pixels = 0
    changed_pixels = 0

    for index in indices:

        filename = f"patch_{index:04d}.png"

        mask_path = DATA_DIR / "masks" / filename

        with Image.open(mask_path) as image:
            mask = np.array(image.convert("L"))

        binary = mask > 127

        white = int(binary.sum())
        total = binary.size

        total_pixels += total
        changed_pixels += white

        if white == 0:
            empty += 1

        elif white == total:
            full += 1

        else:
            mixed += 1

    percentage = changed_pixels / total_pixels * 100

    print(f"\n========== {name} ==========")

    print("Total patches:", len(indices))
    print("Empty patches:", empty)
    print("Mixed patches:", mixed)
    print("Fully changed patches:", full)

    print(
        "Changed pixel percentage:",
        round(percentage, 2),
        "%"
    )


def main():

    files = sorted(
        (DATA_DIR / "before").glob("patch_*.png")
    )

    train_indices = []
    validation_indices = []

    for path in files:

        index = int(
            path.stem.replace("patch_", "")
        )

        row = index // GRID_COLUMNS

        if row in VALIDATION_ROWS:
            validation_indices.append(index)

        else:
            train_indices.append(index)

    print("MINEWATCH AI - SPLIT ANALYSIS")

    analyze_split(
        "TRAINING DATA",
        train_indices
    )

    analyze_split(
        "VALIDATION DATA",
        validation_indices
    )


if __name__ == "__main__":
    main()
