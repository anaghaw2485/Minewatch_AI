import json
import torch
import numpy as np

from pathlib import Path
from torch.utils.data import DataLoader

from model import SiameseUNet
from train import prepare_datasets


# =====================================
# 1. CONFIGURATION
# =====================================

DEVICE = torch.device("cpu")

CHECKPOINT = Path("checkpoints/best_model.pth")

THRESHOLD_FILE = Path("checkpoints/decision_threshold.json")

OUTPUT_FILE = Path("checkpoints/test_results.json")

BATCH_SIZE = 2

torch.set_num_threads(4)


# =====================================
# 2. LOAD CALIBRATED THRESHOLD
# =====================================

with open(THRESHOLD_FILE, "r") as file:
    calibration = json.load(file)

THRESHOLD = calibration["threshold"]

print("\nMINEWATCH AI - FINAL TESTING")

print("Frozen threshold:", THRESHOLD)


# =====================================
# 3. LOAD TEST DATASET
# =====================================

train_dataset, val_dataset, test_dataset = prepare_datasets()

print("\nDataset Information")

print("Training patches:", len(train_dataset))
print("Validation patches:", len(val_dataset))
print("Testing patches:", len(test_dataset))


test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)


# =====================================
# 4. LOAD TRAINED MODEL
# =====================================

print("\nLoading trained model...")

model = SiameseUNet(
    widths=(16, 32, 64, 128)
).to(DEVICE)

checkpoint = torch.load(
    CHECKPOINT,
    map_location=DEVICE
)

model.load_state_dict(
    checkpoint["model_state_dict"]
)

model.eval()

print("Model loaded successfully!")


# =====================================
# 5. GLOBAL CONFUSION MATRIX
# =====================================

tp = 0
fp = 0
fn = 0
tn = 0

total_loss = 0

import torch.nn as nn

criterion = nn.BCEWithLogitsLoss(
    pos_weight=torch.tensor([3.4])
)


# =====================================
# 6. TESTING
# =====================================

print("\nTesting started...")

with torch.no_grad():

    for batch_number, (before, after, masks) in enumerate(test_loader):

        before = before.to(DEVICE)
        after = after.to(DEVICE)
        masks = masks.to(DEVICE)

        logits = model(before, after)

        loss = criterion(logits, masks)

        probabilities = torch.sigmoid(logits)

        predictions = probabilities >= THRESHOLD

        targets = masks >= 0.5

        tp += torch.logical_and(
            predictions, targets
        ).sum().item()

        fp += torch.logical_and(
            predictions, ~targets
        ).sum().item()

        fn += torch.logical_and(
            ~predictions, targets
        ).sum().item()

        tn += torch.logical_and(
            ~predictions, ~targets
        ).sum().item()

        total_loss += loss.item()

        if (batch_number + 1) % 50 == 0:

            print(
                f"Processed {batch_number + 1}/"
                f"{len(test_loader)} batches"
            )


# =====================================
# 7. GLOBAL METRICS
# =====================================

epsilon = 1e-7

precision = tp / (tp + fp + epsilon)

recall = tp / (tp + fn + epsilon)

dice = (2 * tp) / (
    2 * tp + fp + fn + epsilon
)

iou = tp / (
    tp + fp + fn + epsilon
)

accuracy = (tp + tn) / (
    tp + tn + fp + fn + epsilon
)

average_loss = total_loss / len(test_loader)

changed_percentage = (
    tp + fp
) / (
    tp + fp + fn + tn
) * 100


# =====================================
# 8. DISPLAY RESULTS
# =====================================

print("\n================================")
print("FINAL TEST RESULTS - INDIA_06")
print("================================")

print("Threshold:", THRESHOLD)

print("Test Loss:", round(average_loss, 4))

print("Precision:", round(precision, 4))

print("Recall:", round(recall, 4))

print("Dice Score:", round(dice, 4))

print("IoU:", round(iou, 4))

print("Pixel Accuracy:", round(accuracy, 4))

print(
    "Predicted Changed Area:",
    round(changed_percentage, 2),
    "%"
)


# =====================================
# 9. CONFUSION MATRIX
# =====================================

print("\nConfusion Matrix")

print("True Positive:", int(tp))
print("False Positive:", int(fp))
print("False Negative:", int(fn))
print("True Negative:", int(tn))


# =====================================
# 10. SAVE RESULTS
# =====================================

results = {
    "test_location": "India_06",
    "threshold": THRESHOLD,
    "test_loss": average_loss,
    "precision": precision,
    "recall": recall,
    "dice": dice,
    "iou": iou,
    "accuracy": accuracy,
    "predicted_changed_percentage": changed_percentage,
    "true_positive": int(tp),
    "false_positive": int(fp),
    "false_negative": int(fn),
    "true_negative": int(tn)
}

with open(OUTPUT_FILE, "w") as file:

    json.dump(
        results,
        file,
        indent=4
    )


print("\nResults saved:", OUTPUT_FILE)

print("\nFINAL TESTING COMPLETED!")