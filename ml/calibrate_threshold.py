import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

# Make imports work whether this script is run from the project root
# or from inside the ml folder.
ML_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = ML_DIR.parent

if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

from model import SiameseUNet
from train import prepare_datasets


# =====================================
# CONFIGURATION
# =====================================

DEVICE = torch.device("cpu")
BATCH_SIZE = 2
THRESHOLDS = np.round(np.arange(0.10, 0.951, 0.05), 2)
torch.set_num_threads(4)

# Check both common locations because the training and inference scripts
# in this project have used different BASE_DIR conventions.
CHECKPOINT_CANDIDATES = [
    PROJECT_ROOT / "checkpoints" / "best_model.pth",
    ML_DIR / "checkpoints" / "best_model.pth",
]

OUTPUT_CANDIDATES = [
    PROJECT_ROOT / "checkpoints" / "decision_threshold.json",
    ML_DIR / "checkpoints" / "decision_threshold.json",
]


def first_existing(paths):
    for path in paths:
        if path.exists():
            return path
    return None


def main():
    print("\nLoading validation dataset...")
    train_dataset, val_dataset, test_dataset = prepare_datasets()

    print("Training patches:", len(train_dataset))
    print("Validation patches:", len(val_dataset))
    print("Testing patches:", len(test_dataset))

    if len(val_dataset) == 0:
        raise RuntimeError(
            "\nValidation dataset is empty. Check where your patches are stored.\n"
            f"Expected one of these data folders:\n"
            f"  - {ML_DIR / 'data' / 'processed'}\n"
            f"  - {PROJECT_ROOT / 'data' / 'processed'}\n"
            "Your train.py currently defines DATA_DIR relative to its own file. "
            "Make sure the processed India_03/before, after and masks folders "
            "are under the location used by train.py."
        )

    checkpoint_path = first_existing(CHECKPOINT_CANDIDATES)
    if checkpoint_path is None:
        checked = "\n".join(f"  - {p}" for p in CHECKPOINT_CANDIDATES)
        raise FileNotFoundError(
            "Could not find checkpoints/best_model.pth. Checked:\n" + checked
        )

    output_path = first_existing(OUTPUT_CANDIDATES)
    if output_path is None:
        output_path = PROJECT_ROOT / "checkpoints" / "decision_threshold.json"

    print("\nUsing checkpoint:", checkpoint_path)
    print("Saving threshold to:", output_path)

    val_loader = DataLoader(
        val_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False,
        num_workers=0,
    )

    print("\nLoading trained model...")
    model = SiameseUNet(widths=(16, 32, 64, 128)).to(DEVICE)

    try:
        checkpoint = torch.load(
            checkpoint_path,
            map_location=DEVICE,
            weights_only=True,
        )
    except TypeError:
        checkpoint = torch.load(checkpoint_path, map_location=DEVICE)

    state_dict = (
        checkpoint["model_state_dict"]
        if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint
        else checkpoint
    )
    model.load_state_dict(state_dict)
    model.eval()
    print("Model loaded successfully!")

    all_probabilities = []
    all_targets = []

    print("\nGenerating validation predictions...")
    with torch.inference_mode():
        for batch_number, (before, after, masks) in enumerate(val_loader):
            before = before.to(DEVICE)
            after = after.to(DEVICE)

            logits = model(before, after)
            probabilities = torch.sigmoid(logits)

            all_probabilities.append(
                probabilities.cpu().numpy().reshape(-1)
            )
            all_targets.append(masks.numpy().reshape(-1))

            if (batch_number + 1) % 25 == 0:
                print(
                    f"Processed {batch_number + 1}/{len(val_loader)} batches"
                )

    probabilities = np.concatenate(all_probabilities)
    targets = np.concatenate(all_targets).astype(bool)

    print("\nTotal validation pixels:", len(targets))
    print("Actual changed pixels:", int(targets.sum()))

    results = []
    print("\nTHRESHOLD COMPARISON")

    for threshold in THRESHOLDS:
        predictions = probabilities >= threshold

        tp = np.logical_and(predictions, targets).sum()
        fp = np.logical_and(predictions, ~targets).sum()
        fn = np.logical_and(~predictions, targets).sum()

        precision = tp / (tp + fp + 1e-7)
        recall = tp / (tp + fn + 1e-7)
        dice = (2 * tp) / (2 * tp + fp + fn + 1e-7)
        iou = tp / (tp + fp + fn + 1e-7)

        result = {
            "threshold": float(threshold),
            "precision": float(precision),
            "recall": float(recall),
            "dice": float(dice),
            "iou": float(iou),
        }
        results.append(result)

        print(
            f"Threshold: {threshold:.2f} | "
            f"Precision: {precision:.4f} | "
            f"Recall: {recall:.4f} | "
            f"Dice: {dice:.4f} | IoU: {iou:.4f}"
        )

    best_result = max(results, key=lambda item: item["dice"])
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            {
                "threshold": round(best_result["threshold"], 2),
                "validation_dice": best_result["dice"],
                "validation_iou": best_result["iou"],
                "validation_precision": best_result["precision"],
                "validation_recall": best_result["recall"],
            },
            file,
            indent=4,
        )

    print("\n================================")
    print("CALIBRATION COMPLETED")
    print("================================")
    print("Best threshold:", round(best_result["threshold"], 2))
    print("Validation Dice:", round(best_result["dice"], 4))
    print("Validation IoU:", round(best_result["iou"], 4))
    print("Saved:", output_path)


if __name__ == "__main__":
    main()
