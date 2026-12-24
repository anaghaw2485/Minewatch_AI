"""Test a trained model on locations that it never saw.

Each whole image is cut into 256 x 256 tiles, exactly as the app does, and
every pixel is scored.

    python ml/evaluate.py --calibrate   # pick the threshold on the validation images
    python ml/evaluate.py               # test; saves checkpoints/test_results.json
    python ml/evaluate.py --checkpoint old.pth --threshold 0.8 --no-save

The threshold is picked on the validation locations, never on the test ones, so
the test result stays a fair estimate for new places.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

ML_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ML_DIR))
from model import SiameseUNet  # noqa: E402
from preprocess import load_location, load_split  # noqa: E402
from train import scores  # noqa: E402

ROOT = ML_DIR.parent
THRESHOLD_FILE = ROOT / "checkpoints" / "decision_threshold.json"
PATCH = 256
BINS = 100  # thresholds 0.00, 0.01 ... 0.99
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def load_model(path):
    checkpoint = torch.load(path, map_location=DEVICE, weights_only=True)
    # The first model was saved without its widths.
    model = SiameseUNet(widths=tuple(checkpoint.get("widths", (16, 32, 64, 128))))
    model.load_state_dict(checkpoint["model_state_dict"])
    return model.to(DEVICE).eval()


@torch.inference_mode()
def probabilities(model, before, after, batch_size=32):
    """Chance of change for every pixel, computed tile by tile like the app."""
    height, width = before.shape[:2]
    pad = ((0, -height % PATCH), (0, -width % PATCH), (0, 0))
    before, after = np.pad(before, pad, mode="reflect"), np.pad(after, pad, mode="reflect")
    corners = [(y, x) for y in range(0, before.shape[0], PATCH)
               for x in range(0, before.shape[1], PATCH)]
    result = np.zeros(before.shape[:2], dtype=np.float16)
    for start in range(0, len(corners), batch_size):
        group = corners[start:start + batch_size]
        def stack(image):
            tiles = np.stack([image[y:y + PATCH, x:x + PATCH] for y, x in group])
            return torch.from_numpy(tiles).to(DEVICE).permute(0, 3, 1, 2).float() / 255.0
        chance = torch.sigmoid(model(stack(before), stack(after)).float())[:, 0].cpu().numpy()
        for (y, x), tile in zip(group, chance):
            result[y:y + PATCH, x:x + PATCH] = tile
    return result[:height, :width]


def histograms(model, locations):
    """Per location: how many changed and unchanged pixels fall in each band of chance."""
    found = {}
    for name in locations:
        before, after, truth = load_location(name)
        chance = probabilities(model, before, after)
        bands = np.minimum((chance.astype(np.float32) * BINS).astype(np.int32), BINS - 1)
        found[name] = (
            np.bincount(bands[truth], minlength=BINS),
            np.bincount(bands[~truth], minlength=BINS),
        )
        print(f"  {name} done", flush=True)
    return found


def at_threshold(changed, unchanged, threshold):
    """tp, fp, fn when pixels at or above the threshold count as changed."""
    first = int(round(threshold * BINS))
    tp = changed[first:].sum()
    return tp, unchanged[first:].sum(), changed[:first].sum()


def summary(found, threshold):
    per_location = {
        name: {k: round(v, 4) for k, v in scores(*at_threshold(c, u, threshold)).items()}
        for name, (c, u) in found.items()
    }
    pooled_changed = sum(c for c, _ in found.values())
    pooled_unchanged = sum(u for _, u in found.values())
    overall = {k: round(v, 4) for k, v in
               scores(*at_threshold(pooled_changed, pooled_unchanged, threshold)).items()}
    mean_dice = round(float(np.mean([r["dice"] for r in per_location.values()])), 4)
    return overall, mean_dice, per_location


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default=str(ROOT / "checkpoints" / "best_model.pth"))
    parser.add_argument("--threshold", type=float, help="default: checkpoints/decision_threshold.json")
    parser.add_argument("--calibrate", action="store_true",
                        help="pick the threshold on the validation images and save it")
    parser.add_argument("--no-save", action="store_true")
    args = parser.parse_args()
    model = load_model(args.checkpoint)

    if args.calibrate:
        print("Validation locations:")
        found = histograms(model, load_split()["validation"])
        options = [(t / BINS, *summary(found, t / BINS)[:2]) for t in range(5, 96)]
        # Best average over places, so one huge image cannot decide it alone.
        threshold, overall, mean_dice = max(options, key=lambda o: o[2])
        print(f"Chosen threshold {threshold:.2f}: mean dice per location {mean_dice}, "
              f"all validation pixels {overall}")
        calibration = json.loads(THRESHOLD_FILE.read_text()) if THRESHOLD_FILE.exists() else {}
        calibration.update({
            "threshold": threshold,
            "chosen_on": "whole validation images, best mean dice per location",
            "validation_mean_dice_per_location": mean_dice,
            **{f"validation_{k}": v for k, v in overall.items()},
        })
        if not args.no_save:
            THRESHOLD_FILE.write_text(json.dumps(calibration, indent=4) + "\n", encoding="utf-8")
            print("Saved", THRESHOLD_FILE)
        return

    threshold = args.threshold
    if threshold is None:
        threshold = json.loads(THRESHOLD_FILE.read_text())["threshold"]
    print("Threshold:", threshold, "\nTest locations:")
    found = histograms(model, load_split()["test"])
    overall, mean_dice, per_location = summary(found, threshold)
    for name, result in per_location.items():
        print(name, result)
    print("All test pixels:", overall)
    print("Mean dice per location:", mean_dice)
    if not args.no_save:
        path = ROOT / "checkpoints" / "test_results.json"
        path.write_text(json.dumps({
            "threshold": threshold, "test_locations": len(per_location),
            "all_test_pixels": overall, "mean_dice_per_location": mean_dice,
            "per_location": per_location,
        }, indent=4) + "\n", encoding="utf-8")
        print("Saved", path)


if __name__ == "__main__":
    main()
