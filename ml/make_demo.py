"""Build the public demo: real model results on a few MineNetCD test locations.

The model never saw these locations in training (see ml/split.json). Each pair is
analysed with the app's own model and threshold, shrunk only above 16 megapixels
as the browser does. (The hosted servers shrink to 8, which costs accuracy.) It is then compared with the dataset's hand-made reference
mask. Nothing is made up: rerun this script and you get the same files.

    python ml/make_demo.py

Writes frontend/public/demo/: web-sized images and demo.json.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ml"))

from inference import load_model_if_available, predict_change  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
DATA = ROOT / "data" / "MCD"
OUT = ROOT / "frontend" / "public" / "demo"
ANALYSIS_MEGAPIXELS = 16  # as the browser, see shrinkImage.js
WEB_SIDE = 1400          # longest side of the images the page shows
# Small enough to ship at full size, so a visitor can run it live on the server.
LIVE_SAMPLE = "Hungary_04"

SAMPLES = [
    ("america1", "America1", "Open-pit mine in forested hills",
     "Mine pits and spoil areas grew between the two dates."),
    ("hungary04", "Hungary_04", "Surface mine next to farmland",
     "Excavation spread into the fields around the pit."),
    ("russia01", "Russia_01", "Large open-pit mine",
     "Several areas changed at once, some of them small."),
]


def shrunk_size(size):
    width, height = size
    if width * height <= ANALYSIS_MEGAPIXELS * 1_000_000:
        return size
    scale = (ANALYSIS_MEGAPIXELS * 1_000_000 / (width * height)) ** 0.5
    return max(1, int(width * scale)), max(1, int(height * scale))


def web(image):
    image = image.copy()
    image.thumbnail((WEB_SIDE, WEB_SIDE))
    return image


def scores(predicted, truth):
    true_positive = int(np.count_nonzero(predicted & truth))
    predicted_count = int(np.count_nonzero(predicted))
    truth_count = int(np.count_nonzero(truth))
    precision = true_positive / predicted_count if predicted_count else 0.0
    recall = true_positive / truth_count if truth_count else 0.0
    dice = 2 * true_positive / (predicted_count + truth_count) if predicted_count + truth_count else 1.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "dice": round(dice, 4)}


def main():
    model = load_model_if_available()
    if model is None:
        sys.exit("The model could not be loaded.")
    test_locations = set(json.loads((ROOT / "ml" / "split.json").read_text())["test"])
    OUT.mkdir(parents=True, exist_ok=True)

    samples = []
    for sample_id, location, title, summary in SAMPLES:
        if location not in test_locations:
            sys.exit(f"{location} is not a test location, so it would not be a fair demo.")
        folder = DATA / location
        before = Image.open(folder / "im1.jpg").convert("RGB")
        after = Image.open(folder / "im2.jpg").convert("RGB")
        truth = Image.open(folder / "ref.png").convert("L")
        original = before.size

        size = shrunk_size(before.size)
        before, after = (image.resize(size, Image.Resampling.LANCZOS) for image in (before, after))
        truth = np.asarray(truth.resize(size, Image.Resampling.NEAREST)) > 127

        predicted, model_name = predict_change(before, after, model=model)
        predicted = predicted.astype(bool)

        overlay = np.asarray(after).copy()
        overlay[predicted] = (overlay[predicted] * 0.45 + np.array([230, 0, 0]) * 0.55).astype(np.uint8)
        # Reference outline in the comparison: green = truth, red = model, yellow = both.
        comparison = np.zeros((*truth.shape, 3), dtype=np.uint8)
        comparison[truth & ~predicted] = (34, 197, 94)
        comparison[predicted & ~truth] = (239, 68, 68)
        comparison[predicted & truth] = (250, 204, 21)

        target = OUT / sample_id
        target.mkdir(exist_ok=True)
        web(before).save(target / "before.jpg", quality=85, optimize=True)
        web(after).save(target / "after.jpg", quality=85, optimize=True)
        web(Image.fromarray(overlay)).save(target / "overlay.jpg", quality=85, optimize=True)
        web(Image.fromarray(comparison)).save(target / "comparison.png", optimize=True)

        live = None
        if location == LIVE_SAMPLE:
            shutil.copyfile(folder / "im1.jpg", target / "original_before.jpg")
            shutil.copyfile(folder / "im2.jpg", target / "original_after.jpg")
            live = {"before": f"/demo/{sample_id}/original_before.jpg",
                    "after": f"/demo/{sample_id}/original_after.jpg"}

        result = {
            "live_images": live,
            "id": sample_id,
            "location": location,
            "title": title,
            "summary": summary,
            "original_size": list(original),
            "analysed_size": list(size),
            "changed_percent": round(100 * float(predicted.mean()), 2),
            "true_changed_percent": round(100 * float(truth.mean()), 2),
            "scores": scores(predicted, truth),
            "images": {name: f"/demo/{sample_id}/{file}" for name, file in (
                ("before", "before.jpg"), ("after", "after.jpg"),
                ("overlay", "overlay.jpg"), ("comparison", "comparison.png"))},
        }
        samples.append(result)
        print(location, result["scores"], f"{result['changed_percent']}% changed")

    tested = json.loads((ROOT / "checkpoints" / "test_results.json").read_text())
    (OUT / "demo.json").write_text(json.dumps({
        "model": model_name,
        "threshold": model.decision_threshold,
        "test_results": {
            "locations": tested["test_locations"],
            **tested["all_test_pixels"],
            "mean_dice_per_location": tested["mean_dice_per_location"],
        },
        "samples": samples,
    }, indent=2))
    print("Wrote", OUT / "demo.json")


if __name__ == "__main__":
    main()
