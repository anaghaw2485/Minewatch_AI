import numpy as np
from pathlib import Path
from PIL import Image

import torch
import torch.nn as nn
import torch.optim as optim

from torch.utils.data import (
    Dataset,
    DataLoader,
    WeightedRandomSampler
)

from model import SiameseUNet


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "processed"
CHECKPOINT_DIR = BASE_DIR / "checkpoints"

CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

DEVICE = torch.device("cpu")

BATCH_SIZE = 2
EPOCHS = 5
LEARNING_RATE = 0.001

GRID_COLUMNS = 38

VALIDATION_ROWS = {0, 5, 10, 15, 20}

torch.set_num_threads(4)


# ==========================================
# DATASET CLASS
# ==========================================

class MineDataset(Dataset):

    def __init__(self, location, patch_indices):

        self.location = location
        self.patch_indices = patch_indices

        self.before_dir = DATA_DIR / location / "before"
        self.after_dir = DATA_DIR / location / "after"
        self.mask_dir = DATA_DIR / location / "masks"

    def __len__(self):
        return len(self.patch_indices)

    def __getitem__(self, idx):

        patch_number = self.patch_indices[idx]

        filename = f"patch_{patch_number:04d}.png"

        before_path = self.before_dir / filename
        after_path = self.after_dir / filename
        mask_path = self.mask_dir / filename

        before = np.array(
            Image.open(before_path).convert("RGB"),
            dtype=np.float32
        ) / 255.0

        after = np.array(
            Image.open(after_path).convert("RGB"),
            dtype=np.float32
        ) / 255.0

        mask = np.array(
            Image.open(mask_path).convert("L"),
            dtype=np.float32
        )

        mask = (mask > 127).astype(np.float32)

        before = torch.from_numpy(
            before.transpose(2, 0, 1).copy()
        )

        after = torch.from_numpy(
            after.transpose(2, 0, 1).copy()
        )

        mask = torch.from_numpy(mask.copy()).unsqueeze(0)

        return before, after, mask


# ==========================================
# PREPARE TRAIN, VALIDATION AND TEST DATA
# ==========================================

def prepare_datasets():

    india03_path = DATA_DIR / "India_03" / "before"

    total_patches = len(
        list(india03_path.glob("patch_*.png"))
    )

    train_indices = []
    val_indices = []

    for patch_number in range(total_patches):

        row_number = patch_number // GRID_COLUMNS

        if row_number in VALIDATION_ROWS:
            val_indices.append(patch_number)

        else:
            train_indices.append(patch_number)

    india06_path = DATA_DIR / "India_06" / "before"

    test_total = len(
        list(india06_path.glob("patch_*.png"))
    )

    test_indices = list(range(test_total))

    train_dataset = MineDataset(
        "India_03",
        train_indices
    )

    val_dataset = MineDataset(
        "India_03",
        val_indices
    )

    test_dataset = MineDataset(
        "India_06",
        test_indices
    )

    print("\nDATASET INFORMATION")
    print("-----------------------------")
    print("Training patches:", len(train_dataset))
    print("Validation patches:", len(val_dataset))
    print("Testing patches:", len(test_dataset))

    return train_dataset, val_dataset, test_dataset


# ==========================================
# DICE LOSS
# ==========================================

class DiceLoss(nn.Module):

    def __init__(self):
        super().__init__()

    def forward(self, logits, targets):

        probabilities = torch.sigmoid(logits)

        probabilities = probabilities.reshape(-1)
        targets = targets.reshape(-1)

        intersection = (probabilities * targets).sum()

        dice = (
            (2.0 * intersection + 1e-6)
            /
            (probabilities.sum() + targets.sum() + 1e-6)
        )

        return 1.0 - dice


# ==========================================
# COMBINED LOSS
# ==========================================

class CombinedLoss(nn.Module):

    def __init__(self, pos_weight=3.4):

        super().__init__()

        self.bce = nn.BCEWithLogitsLoss(
            pos_weight=torch.tensor([pos_weight])
        )

        self.dice = DiceLoss()

    def forward(self, logits, targets):

        bce_loss = self.bce(logits, targets)

        dice_loss = self.dice(logits, targets)

        return bce_loss + dice_loss


# ==========================================
# METRICS
# ==========================================

def calculate_metrics(predictions, targets):

    predictions = predictions > 0.5
    targets = targets > 0.5

    tp = (predictions & targets).sum().item()

    fp = (predictions & ~targets).sum().item()

    fn = (~predictions & targets).sum().item()

    dice = (
        (2 * tp + 1e-6)
        /
        (2 * tp + fp + fn + 1e-6)
    )

    iou = (
        (tp + 1e-6)
        /
        (tp + fp + fn + 1e-6)
    )

    return dice, iou


# ==========================================
# TRAINING FUNCTION
# ==========================================

def train_one_epoch(
    model,
    loader,
    optimizer,
    criterion
):

    model.train()

    total_loss = 0.0

    for before, after, masks in loader:

        before = before.to(DEVICE)
        after = after.to(DEVICE)
        masks = masks.to(DEVICE)

        optimizer.zero_grad()

        outputs = model(before, after)

        loss = criterion(outputs, masks)

        loss.backward()

        optimizer.step()

        total_loss += loss.item()

    return total_loss / len(loader)


# ==========================================
# VALIDATION FUNCTION
# ==========================================

def validate(model, loader, criterion):

    model.eval()

    total_loss = 0.0

    total_tp = 0
    total_fp = 0
    total_fn = 0

    with torch.no_grad():

        for before, after, masks in loader:

            before = before.to(DEVICE)
            after = after.to(DEVICE)
            masks = masks.to(DEVICE)

            outputs = model(before, after)

            loss = criterion(outputs, masks)

            total_loss += loss.item()

            predictions = torch.sigmoid(outputs) > 0.5
            targets = masks > 0.5

            total_tp += (predictions & targets).sum().item()
            total_fp += (predictions & ~targets).sum().item()
            total_fn += (~predictions & targets).sum().item()

    avg_loss = total_loss / len(loader)

    dice = (
        (2 * total_tp + 1e-6)
        /
        (2 * total_tp + total_fp + total_fn + 1e-6)
    )

    iou = (
        (total_tp + 1e-6)
        /
        (total_tp + total_fp + total_fn + 1e-6)
    )

    return avg_loss, dice, iou


# ==========================================
# MAIN FUNCTION
# ==========================================

def main():

    print("\nMINEWATCH AI - TRAINING STARTED")
    print("Device:", DEVICE)

    # Prepare datasets

    train_dataset, val_dataset, test_dataset = (
        prepare_datasets()
    )

    # ======================================
    # BALANCED TRAINING SAMPLER
    # ======================================

    print("\nCreating balanced training sampler...")

    sample_weights = []

    for patch_number in train_dataset.patch_indices:

        mask_path = (
            DATA_DIR
            / "India_03"
            / "masks"
            / f"patch_{patch_number:04d}.png"
        )

        mask = np.array(
            Image.open(mask_path).convert("L")
        )

        white_pixels = np.sum(mask > 127)

        change_ratio = white_pixels / mask.size

        if change_ratio == 0:

            weight = 0.5

        else:

            weight = 2.0

        sample_weights.append(weight)

    sampler = WeightedRandomSampler(
        weights=sample_weights,
        num_samples=len(train_dataset),
        replacement=True
    )

    print("Balanced sampler created successfully!")

    # ======================================
    # DATA LOADERS
    # ======================================

    train_loader = DataLoader(
        train_dataset,
        batch_size=BATCH_SIZE,
        sampler=sampler,
        num_workers=0
    )

    val_loader = DataLoader(
        val_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False,
        num_workers=0
    )

    test_loader = DataLoader(
        test_dataset,
        batch_size=BATCH_SIZE,
        shuffle=False,
        num_workers=0
    )

    # ======================================
    # MODEL
    # ======================================

    model = SiameseUNet(
        widths=(16, 32, 64, 128)
    ).to(DEVICE)

    print("\nModel initialized successfully!")

    # ======================================
    # LOSS AND OPTIMIZER
    # ======================================

    criterion = CombinedLoss(pos_weight=3.4)

    optimizer = optim.Adam(
        model.parameters(),
        lr=LEARNING_RATE
    )

    # ======================================
    # TRAINING LOOP
    # ======================================

    best_dice = 0.0

    for epoch in range(EPOCHS):

        print("\n================================")
        print(f"EPOCH {epoch + 1}/{EPOCHS}")
        print("================================")

        train_loss = train_one_epoch(
            model,
            train_loader,
            optimizer,
            criterion
        )

        val_loss, val_dice, val_iou = validate(
            model,
            val_loader,
            criterion
        )

        print(f"Training Loss   : {train_loss:.4f}")
        print(f"Validation Loss : {val_loss:.4f}")
        print(f"Validation Dice : {val_dice:.4f}")
        print(f"Validation IoU  : {val_iou:.4f}")

        # Save best model

        if val_dice > best_dice:

            best_dice = val_dice

            checkpoint_path = (
                CHECKPOINT_DIR / "best_model.pth"
            )

            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "epoch": epoch + 1,
                    "val_dice": val_dice,
                    "val_iou": val_iou
                },
                checkpoint_path
            )

            print("Best model checkpoint saved!")

    print("\n================================")
    print("TRAINING COMPLETED")
    print("================================")

    print("Best Validation Dice:", round(best_dice, 4))

    print(
        "Model saved at:",
        CHECKPOINT_DIR / "best_model.pth"
    )


# ==========================================
# PROGRAM ENTRY POINT
# ==========================================

if __name__ == "__main__":

    main()