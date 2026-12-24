"""Prepare MineNetCD for training.

Expects data/MCD/<location>/im1.jpg, im2.jpg and ref.png. Splits the locations
into train, validation and test (saved in ml/split.json, so every run uses the
same split), then saves sampled 256 x 256 tiles of the training and validation
locations to data/patches. Test locations are not tiled here: evaluate.py reads
their whole images, the way the app would.

    python ml/preprocess.py
"""
import json
import random
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None  # the images are large, and from a trusted dataset

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "MCD"
OUTPUT = ROOT / "data" / "patches"
SPLIT_FILE = Path(__file__).resolve().parent / "split.json"

PATCH = 256
SEED = 7
TEST_COUNT = 16
VALIDATION_COUNT = 10
# The first model learned from India_03 and was tested on India_06. Keeping
# both where they were makes the two models' test results comparable.
ALWAYS_TEST = ["India_06"]
ALWAYS_TRAIN = ["India_03"]

TRAIN_SHARE = 0.4             # tiles sampled, as a share of the tiles that fit
TRAIN_MIN, TRAIN_MAX = 40, 600
VALIDATION_PER_LOCATION = 60  # sampled evenly, so they reflect real conditions


def locations():
    return sorted(
        p.name for p in SOURCE.iterdir()
        if (p / "im1.jpg").is_file() and (p / "im2.jpg").is_file() and (p / "ref.png").is_file()
    )


def load_split():
    if SPLIT_FILE.exists():
        return json.loads(SPLIT_FILE.read_text(encoding="utf-8"))
    names = locations()
    rest = [n for n in names if n not in ALWAYS_TEST + ALWAYS_TRAIN]
    random.Random(SEED).shuffle(rest)
    test_count = TEST_COUNT - len(ALWAYS_TEST)
    split = {
        "test": sorted(ALWAYS_TEST + rest[:test_count]),
        "validation": sorted(rest[test_count:test_count + VALIDATION_COUNT]),
        "train": sorted(ALWAYS_TRAIN + rest[test_count + VALIDATION_COUNT:]),
    }
    SPLIT_FILE.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
    return split


def load_location(name):
    folder = SOURCE / name
    with Image.open(folder / "im1.jpg") as image:
        before = np.asarray(image.convert("RGB"))
    with Image.open(folder / "im2.jpg") as image:
        after = np.asarray(image.convert("RGB"))
    with Image.open(folder / "ref.png") as image:
        mask = np.asarray(image.convert("L")) > 127
    if before.shape != after.shape or before.shape[:2] != mask.shape:
        raise ValueError(f"{name}: image sizes differ")
    return before, after, mask


def sample_corners(mask, count, rng, changed_share):
    """Random tile corners; changed_share of them centred on a changed pixel."""
    height, width = mask.shape
    changed = np.flatnonzero(mask[::8, ::8])
    corners = []
    for i in range(count):
        if changed.size and i < count * changed_share:
            y, x = np.unravel_index(rng.choice(changed), mask[::8, ::8].shape)
            y, x = y * 8 - PATCH // 2, x * 8 - PATCH // 2
        else:
            y, x = rng.integers(0, height - PATCH + 1), rng.integers(0, width - PATCH + 1)
        corners.append((int(np.clip(y, 0, height - PATCH)), int(np.clip(x, 0, width - PATCH))))
    return corners


def save_tiles(name, split_name, count, changed_share, rng):
    before, after, mask = load_location(name)
    folder = OUTPUT / split_name / name
    folder.mkdir(parents=True)
    for i, (y, x) in enumerate(sample_corners(mask, count, rng, changed_share)):
        window = np.s_[y:y + PATCH, x:x + PATCH]
        Image.fromarray(before[window]).save(folder / f"{i:04d}_before.jpg", quality=95)
        Image.fromarray(after[window]).save(folder / f"{i:04d}_after.jpg", quality=95)
        Image.fromarray(mask[window].astype(np.uint8) * 255).save(folder / f"{i:04d}_mask.png")
    return count


def main():
    split = load_split()
    print({k: len(v) for k, v in split.items()}, "locations")
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    rng = np.random.default_rng(SEED)
    for split_name in ("train", "validation"):
        total = 0
        for name in split[split_name]:
            if split_name == "train":
                with Image.open(SOURCE / name / "im1.jpg") as image:
                    fits = (image.width // PATCH) * (image.height // PATCH)
                count = int(np.clip(fits * TRAIN_SHARE, TRAIN_MIN, TRAIN_MAX))
                total += save_tiles(name, split_name, count, 0.5, rng)
            else:
                total += save_tiles(name, split_name, VALIDATION_PER_LOCATION, 0, rng)
            print(f"{split_name}: {name} done ({total} tiles so far)", flush=True)
    print("Saved to", OUTPUT)


if __name__ == "__main__":
    main()
