"""Train the Siamese U-Net on the tiles made by preprocess.py.

    python ml/train.py            # continues an interrupted run, if there is one
    python ml/train.py --fresh    # starts again from the beginning

Saves the best version, judged on the validation locations, to
checkpoints/best_model.pth, and its decision threshold to
checkpoints/decision_threshold.json. Uses an NVIDIA GPU when PyTorch can see one.
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset

sys.path.insert(0, str(Path(__file__).resolve().parent))
from model import SiameseUNet  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "data" / "patches"
# Progress after each round, so a crash costs at most one round.
STATE = ROOT / "data" / "training_state.pth"
CHECKPOINTS = ROOT / "checkpoints"

WIDTHS = (32, 64, 128, 256)
EPOCHS = 20
BATCH_SIZE = 16
LEARNING_RATE = 2e-3
SEED = 7
THRESHOLDS = np.round(np.arange(0.05, 0.96, 0.05), 2)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def read_rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0


class TileDataset(Dataset):
    def __init__(self, split, augment):
        self.items = sorted(PATCHES.glob(f"{split}/*/*_mask.png"))
        if not self.items:
            raise FileNotFoundError(f"No {split} tiles in {PATCHES}. Run ml/preprocess.py first.")
        self.augment = augment

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        mask_path = self.items[index]
        stem = str(mask_path)[: -len("_mask.png")]
        before = read_rgb(stem + "_before.jpg")
        after = read_rgb(stem + "_after.jpg")
        with Image.open(mask_path) as image:
            mask = (np.asarray(image.convert("L")) > 127).astype(np.float32)[..., None]

        if self.augment:
            # The same turn and flip for all three, so they stay aligned.
            turns = random.randrange(4)
            flip = random.random() < 0.5
            def move(a):
                a = np.rot90(a, turns)
                return a[:, ::-1] if flip else a
            before, after, mask = move(before), move(after), move(mask)
            # Changes are marked the same way whichever image came first.
            if random.random() < 0.5:
                before, after = after, before
            # The two images were taken in different light and seasons.
            before = jitter(before)
            after = jitter(after)

        def tensor(a):
            return torch.from_numpy(np.ascontiguousarray(a.transpose(2, 0, 1)))
        return tensor(before), tensor(after), tensor(mask)


def jitter(image):
    brightness = random.uniform(-0.1, 0.1)
    contrast = random.uniform(0.85, 1.15)
    mean = image.mean()
    return np.clip((image - mean) * contrast + mean + brightness, 0.0, 1.0)


class DiceBCELoss(nn.Module):
    def __init__(self):
        super().__init__()
        self.bce = nn.BCEWithLogitsLoss()

    def forward(self, logits, targets):
        probabilities = torch.sigmoid(logits.float())
        intersection = (probabilities * targets).sum()
        dice = (2 * intersection + 1) / (probabilities.sum() + targets.sum() + 1)
        return self.bce(logits.float(), targets) + (1 - dice)


def scores(tp, fp, fn):
    # Plain floats: NumPy numbers would stop the checkpoint loading safely.
    return {
        "precision": float(tp / max(tp + fp, 1)),
        "recall": float(tp / max(tp + fn, 1)),
        "dice": float(2 * tp / max(2 * tp + fp + fn, 1)),
        "iou": float(tp / max(tp + fp + fn, 1)),
    }


@torch.inference_mode()
def validate(model, loader):
    """Score each threshold on the validation tiles; return the best one."""
    model.eval()
    counts = np.zeros((len(THRESHOLDS), 3))  # tp, fp, fn
    thresholds = torch.tensor(THRESHOLDS, device=DEVICE).view(-1, 1)
    for before, after, mask in loader:
        with torch.autocast(DEVICE.type, enabled=DEVICE.type == "cuda"):
            logits = model(before.to(DEVICE), after.to(DEVICE))
        probabilities = torch.sigmoid(logits.float()).flatten()
        target = mask.to(DEVICE).flatten() > 0.5
        predicted = probabilities.unsqueeze(0) >= thresholds
        counts[:, 0] += (predicted & target).sum(1).cpu().numpy()
        counts[:, 1] += (predicted & ~target).sum(1).cpu().numpy()
        counts[:, 2] += (~predicted & target).sum(1).cpu().numpy()
    results = [{"threshold": float(t), **scores(*c)} for t, c in zip(THRESHOLDS, counts)]
    return max(results, key=lambda r: r["dice"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="ignore an interrupted run")
    fresh = parser.parse_args().fresh
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    print("Device:", torch.cuda.get_device_name(0) if DEVICE.type == "cuda" else "CPU")

    train_data = TileDataset("train", augment=True)
    validation_data = TileDataset("validation", augment=False)
    print(f"Training tiles: {len(train_data)}, validation tiles: {len(validation_data)}")

    # Each helper process loads PyTorch's GPU libraries, which takes a lot of
    # memory on Windows, so keep the number small.
    workers = 3
    train_loader = DataLoader(
        train_data, batch_size=BATCH_SIZE, shuffle=True, drop_last=True,
        num_workers=workers, persistent_workers=True, pin_memory=True,
    )
    validation_loader = DataLoader(
        validation_data, batch_size=32, num_workers=0,
    )

    model = SiameseUNet(widths=WIDTHS).to(DEVICE)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=LEARNING_RATE, total_steps=EPOCHS * len(train_loader),
    )
    scaler = torch.amp.GradScaler(enabled=DEVICE.type == "cuda")
    criterion = DiceBCELoss()
    CHECKPOINTS.mkdir(exist_ok=True)
    best = None
    first_epoch = 1

    if STATE.exists() and not fresh:
        state = torch.load(STATE, map_location=DEVICE, weights_only=False)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
        scaler.load_state_dict(state["scaler"])
        best, first_epoch = state["best"], state["epoch"] + 1
        print(f"Continuing after round {state['epoch']}.")

    for epoch in range(first_epoch, EPOCHS + 1):
        model.train()
        started = time.perf_counter()
        total_loss = 0.0
        for before, after, mask in train_loader:
            before, after, mask = (t.to(DEVICE, non_blocking=True) for t in (before, after, mask))
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast(DEVICE.type, enabled=DEVICE.type == "cuda"):
                loss = criterion(model(before, after), mask)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            total_loss += loss.item()

        result = validate(model, validation_loader)
        print(
            f"Epoch {epoch}/{EPOCHS} | loss {total_loss / len(train_loader):.4f} | "
            f"validation dice {result['dice']:.4f} precision {result['precision']:.4f} "
            f"recall {result['recall']:.4f} at {result['threshold']:.2f} | "
            f"{time.perf_counter() - started:.0f}s",
            flush=True,
        )
        if best is None or result["dice"] > best["dice"]:
            best = {**result, "epoch": epoch}
            torch.save(
                {"model_state_dict": model.state_dict(), "widths": WIDTHS, **best},
                CHECKPOINTS / "best_model.pth",
            )
        torch.save({
            "model": model.state_dict(), "optimizer": optimizer.state_dict(),
            "scheduler": scheduler.state_dict(), "scaler": scaler.state_dict(),
            "best": best, "epoch": epoch,
        }, STATE)

    calibration = {
        "threshold": best["threshold"],
        "epoch": best["epoch"],
        **{f"validation_{k}": best[k] for k in ("precision", "recall", "dice", "iou")},
    }
    (CHECKPOINTS / "decision_threshold.json").write_text(
        json.dumps(calibration, indent=4) + "\n", encoding="utf-8"
    )
    STATE.unlink()
    print("Best:", calibration)


if __name__ == "__main__":
    main()
