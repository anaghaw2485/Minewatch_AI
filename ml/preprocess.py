from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image


# =====================================
# CONFIGURATION
# =====================================

BASE_DIR = Path(__file__).resolve().parents[1]
SOURCE_ROOT = BASE_DIR / "data" / "MineNetCD" / "MCD"
OUTPUT_ROOT = BASE_DIR / "data" / "processed"

PATCH_SIZE = 256
LOCATIONS = ["India_03", "India_06"]

# Faster PNG compression. Files remain standard PNGs and keep the same names.
PNG_COMPRESS_LEVEL = 1

# Set True to reuse a complete existing patch set instead of regenerating it.
SKIP_COMPLETE_LOCATIONS = True


# =====================================
# PREPROCESSING
# =====================================

def _expected_patch_count(width, height):
    columns = width // PATCH_SIZE
    rows = height // PATCH_SIZE
    return rows * columns


def _patch_set_is_complete(output_dir, expected_count):
    """Check that all expected before/after/mask patches already exist."""
    if expected_count <= 0:
        return False

    for folder in ("before", "after", "masks"):
        folder_path = output_dir / folder
        if not folder_path.is_dir():
            return False

        for index in range(expected_count):
            patch_path = folder_path / f"patch_{index:04d}.png"
            if not patch_path.is_file():
                return False

    return True


def process_location(location):
    started = perf_counter()

    source_dir = SOURCE_ROOT / location
    output_dir = OUTPUT_ROOT / location

    before_path = source_dir / "im1.jpg"
    after_path = source_dir / "im2.jpg"
    mask_path = source_dir / "ref.png"

    for path in (before_path, after_path, mask_path):
        if not path.is_file():
            raise FileNotFoundError(f"Required dataset file not found: {path}")

    for folder in ("before", "after", "masks"):
        (output_dir / folder).mkdir(parents=True, exist_ok=True)

    # Load each source image once, then work with NumPy views for each patch.
    with Image.open(before_path) as image:
        before_array = np.asarray(image.convert("RGB"))

    with Image.open(after_path) as image:
        after_array = np.asarray(image.convert("RGB"))

    with Image.open(mask_path) as image:
        mask_array = np.asarray(image.convert("L"))

    if (
        before_array.shape[:2] != after_array.shape[:2]
        or before_array.shape[:2] != mask_array.shape[:2]
    ):
        raise ValueError(
            f"Dimension mismatch in {location}: "
            f"before={before_array.shape}, after={after_array.shape}, "
            f"mask={mask_array.shape}"
        )

    height, width = before_array.shape[:2]
    rows = height // PATCH_SIZE
    columns = width // PATCH_SIZE
    total_patches = rows * columns

    if SKIP_COMPLETE_LOCATIONS and _patch_set_is_complete(
        output_dir, total_patches
    ):
        print(
            f"{location}: existing {total_patches} patch sets are complete; "
            "skipping preprocessing."
        )
        return total_patches

    count = 0

    for row in range(rows):
        y = row * PATCH_SIZE
        y2 = y + PATCH_SIZE

        for column in range(columns):
            x = column * PATCH_SIZE
            x2 = x + PATCH_SIZE

            # NumPy slicing creates lightweight views; only the patch being
            # written is converted into a PIL image.
            before_patch = Image.fromarray(before_array[y:y2, x:x2])
            after_patch = Image.fromarray(after_array[y:y2, x:x2])
            mask_patch = Image.fromarray(mask_array[y:y2, x:x2])

            name = f"patch_{count:04d}.png"

            before_patch.save(
                output_dir / "before" / name,
                format="PNG",
                compress_level=PNG_COMPRESS_LEVEL,
            )
            after_patch.save(
                output_dir / "after" / name,
                format="PNG",
                compress_level=PNG_COMPRESS_LEVEL,
            )
            mask_patch.save(
                output_dir / "masks" / name,
                format="PNG",
                compress_level=PNG_COMPRESS_LEVEL,
            )

            count += 1

        if row % 10 == 0 or row == rows - 1:
            print(f"{location}: processed {count}/{total_patches} patches")

    elapsed = perf_counter() - started
    print(
        f"{location}: {count} patches generated in {elapsed:.2f}s "
        f"(PNG compression level {PNG_COMPRESS_LEVEL})."
    )

    return count


def main():
    overall_started = perf_counter()
    total = 0

    for location in LOCATIONS:
        total += process_location(location)

    elapsed = perf_counter() - overall_started
    print(
        f"\nPreprocessing finished. Total patch sets: {total}. "
        f"Time: {elapsed:.2f}s"
    )


if __name__ == "__main__":
    main()
