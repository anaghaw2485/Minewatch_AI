import sys
from pathlib import Path

import numpy as np
import torch
import onnxruntime as ort
from torch.utils.data import DataLoader

ML_DIR = Path(__file__).resolve().parent
ROOT = ML_DIR.parent

sys.path.insert(0, str(ML_DIR))

from model import SiameseUNet
from train import prepare_datasets

# Paths
CHECKPOINT = ROOT / "checkpoints" / "best_model.pth"
ONNX_MODEL = ROOT / "checkpoints" / "minewatch_siamese_batch.onnx"

DEVICE = torch.device("cpu")
THRESHOLD = 0.80

torch.set_num_threads(4)


def calculate_metrics(predictions, targets):
    tp = np.logical_and(predictions, targets).sum()
    fp = np.logical_and(predictions, ~targets).sum()
    fn = np.logical_and(~predictions, targets).sum()

    precision = tp / (tp + fp + 1e-7)
    recall = tp / (tp + fn + 1e-7)
    dice = (2 * tp) / (2 * tp + fp + fn + 1e-7)
    iou = tp / (tp + fp + fn + 1e-7)

    return precision, recall, dice, iou


def main():

    print("Loading validation dataset...")

    _, val_dataset, _ = prepare_datasets()

    loader = DataLoader(
        val_dataset,
        batch_size=1,
        shuffle=False,
        num_workers=0
    )

    print("Validation patches:", len(val_dataset))

    # Load PyTorch model
    model = SiameseUNet(widths=(16, 32, 64, 128))

    checkpoint = torch.load(
        CHECKPOINT,
        map_location=DEVICE,
        weights_only=True
    )

    state = (
        checkpoint["model_state_dict"]
        if "model_state_dict" in checkpoint
        else checkpoint
    )

    model.load_state_dict(state)
    model.eval()

    # Load ONNX model
    session = ort.InferenceSession(
        str(ONNX_MODEL),
        providers=["CPUExecutionProvider"]
    )

    torch_predictions = []
    onnx_predictions = []
    actual_masks = []

    max_difference = 0.0

    print("\nComparing predictions...")

    with torch.inference_mode():

        for i, (before, after, masks) in enumerate(loader):

            before = before.float()
            after = after.float()

            # PyTorch prediction
            torch_output = model(before, after)
            torch_prob = torch.sigmoid(torch_output).numpy()

            # ONNX prediction
            onnx_output = session.run(
                None,
                {
                    "before": before.numpy().astype(np.float32),
                    "after": after.numpy().astype(np.float32)
                }
            )[0]

            onnx_prob = 1 / (1 + np.exp(-onnx_output))

            # Compare probability difference
            difference = np.max(
                np.abs(torch_prob - onnx_prob)
            )

            max_difference = max(max_difference, float(difference))

            # Apply same threshold
            torch_mask = torch_prob >= THRESHOLD
            onnx_mask = onnx_prob >= THRESHOLD

            torch_predictions.append(torch_mask.reshape(-1))
            onnx_predictions.append(onnx_mask.reshape(-1))
            actual_masks.append(masks.numpy().reshape(-1) > 0.5)

            if (i + 1) % 25 == 0:
                print(f"Processed {i + 1}/{len(loader)} patches")

    torch_predictions = np.concatenate(torch_predictions)
    onnx_predictions = np.concatenate(onnx_predictions)
    actual_masks = np.concatenate(actual_masks)

    # Metrics
    pt_metrics = calculate_metrics(torch_predictions, actual_masks)
    onnx_metrics = calculate_metrics(onnx_predictions, actual_masks)

    agreement = np.mean(torch_predictions == onnx_predictions) * 100

    print("\n========== ACCURACY COMPARISON ==========")

    print("\nPyTorch:")
    print("Precision:", round(pt_metrics[0], 4))
    print("Recall:", round(pt_metrics[1], 4))
    print("Dice:", round(pt_metrics[2], 4))
    print("IoU:", round(pt_metrics[3], 4))

    print("\nONNX:")
    print("Precision:", round(onnx_metrics[0], 4))
    print("Recall:", round(onnx_metrics[1], 4))
    print("Dice:", round(onnx_metrics[2], 4))
    print("IoU:", round(onnx_metrics[3], 4))

    print("\nPrediction agreement:", round(agreement, 2), "%")
    print("Maximum probability difference:", max_difference)


if __name__ == "__main__":
    main()
