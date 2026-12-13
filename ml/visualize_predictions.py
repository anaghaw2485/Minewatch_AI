from pathlib import Path
from time import perf_counter
import json

import numpy as np
import torch
import matplotlib.pyplot as plt
from PIL import Image

from .model import SiameseUNet


# =====================================
# CONFIGURATION
# =====================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEVICE = torch.device("cpu")
BASE = PROJECT_ROOT / "data" / "processed" / "India_06"
CHECKPOINT = PROJECT_ROOT / "checkpoints" / "best_model.pth"
THRESHOLD_FILE = PROJECT_ROOT / "checkpoints" / "decision_threshold.json"

OUTPUT_DIR = PROJECT_ROOT / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CPU_THREADS = 4
torch.set_num_threads(CPU_THREADS)


def load_rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB")).copy()


def load_gray(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("L")).copy()


def load_checkpoint_state(path):
    # weights_only is available in newer PyTorch releases.
    try:
        return torch.load(path, map_location=DEVICE, weights_only=True)
    except TypeError:
        return torch.load(path, map_location=DEVICE)


def select_test_patch(mask_folder):
    """
    Select the available mask whose changed-pixel percentage is closest
    to 22%, considering only masks with 10%-40% changed area.
    """
    selected_patch = None
    best_score = float("inf")
    actual_change_percentage = 0.0

    mask_paths = sorted(mask_folder.glob("*.png"))
    if not mask_paths:
        raise FileNotFoundError(f"No mask PNG files found in {mask_folder}")

    for mask_path in mask_paths:
        mask = load_gray(mask_path)
        change_percentage = float(np.count_nonzero(mask > 127) * 100 / mask.size)

        if 10 <= change_percentage <= 40:
            score = abs(change_percentage - 22)
            if score < best_score:
                best_score = score
                selected_patch = mask_path.stem
                actual_change_percentage = change_percentage

    if selected_patch is None:
        raise RuntimeError(
            "No suitable test patch found with 10%-40% changed pixels."
        )

    return selected_patch, actual_change_percentage


def main():
    total_started = perf_counter()

    # =================================
    # LOAD FROZEN THRESHOLD
    # =================================

    if not THRESHOLD_FILE.is_file():
        raise FileNotFoundError(f"Threshold file not found: {THRESHOLD_FILE}")

    with open(THRESHOLD_FILE, "r", encoding="utf-8") as file:
        threshold_data = json.load(file)

    threshold = float(threshold_data["threshold"])
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"Invalid decision threshold: {threshold}")

    print("Frozen threshold:", threshold)

    # =================================
    # LOAD MODEL
    # =================================

    if not CHECKPOINT.is_file():
        raise FileNotFoundError(f"Model checkpoint not found: {CHECKPOINT}")

    print("\nLoading trained Siamese U-Net...")
    load_started = perf_counter()

    model = SiameseUNet(widths=(16, 32, 64, 128)).to(DEVICE)
    checkpoint = load_checkpoint_state(CHECKPOINT)

    state_dict = (
        checkpoint["model_state_dict"]
        if isinstance(checkpoint, dict) and "model_state_dict" in checkpoint
        else checkpoint
    )

    model.load_state_dict(state_dict)
    model.eval()

    model_load_seconds = perf_counter() - load_started
    print(f"Model loaded in {model_load_seconds:.2f}s")

    # =================================
    # SELECT A TEST PATCH
    # =================================

    mask_folder = BASE / "masks"
    selected_patch, actual_change_percentage = select_test_patch(mask_folder)

    print("\nSelected test patch:", selected_patch)
    print("Actual changed area:", round(actual_change_percentage, 2), "%")

    # =================================
    # LOAD IMAGES
    # =================================

    image_started = perf_counter()

    before_path = BASE / "before" / f"{selected_patch}.png"
    after_path = BASE / "after" / f"{selected_patch}.png"
    ground_truth_path = BASE / "masks" / f"{selected_patch}.png"

    for path in (before_path, after_path, ground_truth_path):
        if not path.is_file():
            raise FileNotFoundError(f"Patch file not found: {path}")

    before = load_rgb(before_path)
    after = load_rgb(after_path)
    ground_truth = load_gray(ground_truth_path) > 127

    if before.shape != after.shape or before.shape[:2] != ground_truth.shape:
        raise ValueError("Selected before, after and mask patches have mismatched dimensions.")

    # =================================
    # PREPARE INPUT AND PREDICT
    # =================================

    before_tensor = (
        torch.from_numpy(before.astype(np.float32) / 255.0)
        .permute(2, 0, 1)
        .unsqueeze(0)
        .contiguous()
    )
    after_tensor = (
        torch.from_numpy(after.astype(np.float32) / 255.0)
        .permute(2, 0, 1)
        .unsqueeze(0)
        .contiguous()
    )

    image_load_seconds = perf_counter() - image_started

    print("\nGenerating prediction...")
    prediction_started = perf_counter()

    with torch.inference_mode():
        logits = model(before_tensor.to(DEVICE), after_tensor.to(DEVICE))
        probability = torch.sigmoid(logits)[0, 0].cpu().numpy()

    predicted = probability >= threshold
    prediction_seconds = perf_counter() - prediction_started

    # =================================
    # CALCULATE METRICS
    # =================================

    tp = np.count_nonzero(predicted & ground_truth)
    fp = np.count_nonzero(predicted & ~ground_truth)
    fn = np.count_nonzero(~predicted & ground_truth)

    precision = tp / (tp + fp + 1e-7)
    recall = tp / (tp + fn + 1e-7)
    dice = (2 * tp) / (2 * tp + fp + fn + 1e-7)
    iou = tp / (tp + fp + fn + 1e-7)

    print("\nPATCH-LEVEL RESULTS")
    print("-----------------------------")
    print("Threshold:", threshold)
    print("Precision:", round(float(precision), 4))
    print("Recall:", round(float(recall), 4))
    print("Dice:", round(float(dice), 4))
    print("IoU:", round(float(iou), 4))
    print("Predicted changed area:", round(float(predicted.mean() * 100), 2), "%")

    # =================================
    # CREATE OVERLAY
    # =================================

    overlay = after.copy()
    overlay[predicted] = (
        0.5 * overlay[predicted].astype(np.float32)
        + 0.5 * np.array([255, 0, 0], dtype=np.float32)
    ).astype(np.uint8)

    # =================================
    # VISUALIZE AND SAVE
    # =================================

    fig, axes = plt.subplots(2, 3, figsize=(16, 10))

    panels = [
        (before, "Before Image", None),
        (after, "After Image", None),
        (ground_truth, "Ground Truth Mask", "gray"),
        (predicted, f"Predicted Mask (Threshold {threshold:.2f})", "gray"),
        (probability, "Prediction Probability", "viridis"),
        (overlay, "Predicted Changes Overlay (Red)", None),
    ]

    for ax, (data, title, cmap) in zip(axes.flat, panels):
        if cmap:
            ax.imshow(data, cmap=cmap, vmin=0, vmax=1 if cmap == "viridis" else None)
        else:
            ax.imshow(data)
        ax.set_title(title)
        ax.axis("off")

    fig.suptitle(f"MineWatch AI - India_06 | {selected_patch}", fontsize=16)
    fig.tight_layout()

    visualization_path = OUTPUT_DIR / "prediction_visualization.png"
    mask_output_path = OUTPUT_DIR / "predicted_mask.png"

    fig.savefig(visualization_path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    Image.fromarray(predicted.astype(np.uint8) * 255).save(mask_output_path)

    total_seconds = perf_counter() - total_started

    print("\nPERFORMANCE")
    print("-----------------------------")
    print(f"Model loading:       {model_load_seconds:.2f}s")
    print(f"Image loading:       {image_load_seconds:.2f}s")
    print(f"Single-patch predict:{prediction_seconds:.2f}s")
    print(f"Total script time:   {total_seconds:.2f}s")
    print("\nVisualization completed!")
    print("Saved:", visualization_path)
    print("Saved:", mask_output_path)


if __name__ == "__main__":
    main()
