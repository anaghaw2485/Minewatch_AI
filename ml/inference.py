from pathlib import Path
import json
import os
import time
from threading import Lock

import numpy as np
from PIL import Image, ImageFilter

try:
    import onnxruntime as ort
except ImportError:
    ort = None

# PyTorch is only the fallback engine. The server runs on ONNX Runtime alone,
# so PyTorch (several hundred MB) need not be installed to deploy.
try:
    import torch
    from .model import SiameseUNet
except ImportError:
    torch = None
    SiameseUNet = None


# =====================================
# CONFIGURATION
# =====================================

BASE_DIR = Path(__file__).resolve().parents[1]

CHECKPOINT_PATH = BASE_DIR / "checkpoints" / "best_model.pth"
ONNX_PATH = BASE_DIR / "checkpoints" / "minewatch_siamese.onnx"
THRESHOLD_PATH = BASE_DIR / "checkpoints" / "decision_threshold.json"

DEVICE = "cpu"

PATCH_SIZE = 256

CPU_THREADS = max(
    1, int(os.getenv("MINEWATCH_TORCH_THREADS", "4"))
)

ORT_THREADS = max(
    1, int(os.getenv("MINEWATCH_ORT_THREADS", "8"))
)

# One tile at a time by default: with 4 tiles ONNX Runtime needs about 830 MB,
# with 1 about 140 MB, and runs only a few percent slower per tile.
BATCH_SIZE = max(
    1, int(os.getenv("MINEWATCH_INFERENCE_BATCH_SIZE", "1"))
)

if torch is not None:
    torch.set_num_threads(CPU_THREADS)

_MODEL = None
_MODEL_LOAD_ATTEMPTED = False
_MODEL_LOCK = Lock()


# =====================================
# ONNX MODEL WRAPPER
# =====================================

class ONNXModel:

    def __init__(self, session, threshold):

        self.session = session
        self.decision_threshold = threshold

    def eval(self):
        return self


# =====================================
# LOAD MODEL
# =====================================

def load_model_if_available(force_reload=False):

    global _MODEL, _MODEL_LOAD_ATTEMPTED

    with _MODEL_LOCK:

        if _MODEL is not None and not force_reload:
            return _MODEL

        if _MODEL_LOAD_ATTEMPTED and not force_reload and _MODEL is None:
            return None

        _MODEL_LOAD_ATTEMPTED = True

        threshold = 0.5

        if THRESHOLD_PATH.exists():

            with open(THRESHOLD_PATH, "r", encoding="utf-8") as file:
                threshold_data = json.load(file)

            threshold = float(
                threshold_data.get("threshold", threshold)
            )

        if not 0.0 <= threshold <= 1.0:
            raise ValueError("Invalid decision threshold.")

        # =================================
        # FIRST PRIORITY: ONNX
        # =================================

        if ort is not None and ONNX_PATH.exists():

            try:

                options = ort.SessionOptions()

                options.intra_op_num_threads = ORT_THREADS
                options.inter_op_num_threads = 1
                # Without these, ONNX Runtime keeps its largest working memory
                # reserved after each run, which a 512 MB server cannot afford.
                options.enable_cpu_mem_arena = False
                options.enable_mem_pattern = False

                options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                options.graph_optimization_level = (
                    ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                )

                session = ort.InferenceSession(
                    str(ONNX_PATH),
                    sess_options=options,
                    providers=["CPUExecutionProvider"]
                )

                _MODEL = ONNXModel(session, threshold)

                print("ONNX Siamese U-Net loaded successfully.")
                print("Provider:", session.get_providers())
                print("Decision threshold:", threshold)
                print("ONNX CPU threads:", ORT_THREADS)

                return _MODEL

            except Exception as error:

                print("ONNX loading failed:", error)
                print("Trying PyTorch fallback...")

        # =================================
        # PYTORCH FALLBACK
        # =================================

        if torch is None:

            print("PyTorch is not installed; no fallback model available.")
            _MODEL = None
            return None

        if not CHECKPOINT_PATH.exists():

            print("No trained model checkpoint found.")
            _MODEL = None
            return None

        try:

            checkpoint = torch.load(
                CHECKPOINT_PATH,
                map_location=DEVICE,
                weights_only=True
            )

            # The first model was saved without its widths.
            widths = (16, 32, 64, 128)
            if isinstance(checkpoint, dict):
                widths = tuple(checkpoint.get("widths", widths))
            model = SiameseUNet(widths=widths).to(DEVICE)

            state_dict = (
                checkpoint["model_state_dict"]
                if isinstance(checkpoint, dict)
                and "model_state_dict" in checkpoint
                else checkpoint
            )

            model.load_state_dict(state_dict)

            model.eval()
            model.decision_threshold = threshold

            _MODEL = model

            print("PyTorch Siamese U-Net loaded as fallback.")
            print("Decision threshold:", threshold)

            return _MODEL

        except Exception as error:

            print("Model loading failed:", error)

            _MODEL = None
            return None


# =====================================
# ONNX PATCH INFERENCE
# =====================================

def predict_with_onnx(before, after, model):

    started_at = time.perf_counter()

    before_array = np.asarray(before.convert("RGB"), dtype=np.uint8)
    after_array = np.asarray(after.convert("RGB"), dtype=np.uint8)
    height, width, _ = before_array.shape

    pad = ((0, -height % PATCH_SIZE), (0, -width % PATCH_SIZE), (0, 0))
    before_array = np.pad(before_array, pad, mode="reflect")
    after_array = np.pad(after_array, pad, mode="reflect")
    prediction_mask = np.zeros(before_array.shape[:2], dtype=bool)

    corners = [
        (y, x)
        for y in range(0, before_array.shape[0], PATCH_SIZE)
        for x in range(0, before_array.shape[1], PATCH_SIZE)
    ]

    # Older exports take a fixed number of tiles; newer ones take any number.
    tiles_per_run = model.session.get_inputs()[0].shape[0]
    if not isinstance(tiles_per_run, int):
        tiles_per_run = BATCH_SIZE

    def stack(image, group):
        tiles = np.stack([image[y:y + PATCH_SIZE, x:x + PATCH_SIZE] for y, x in group])
        return np.ascontiguousarray(tiles.transpose(0, 3, 1, 2), dtype=np.float32) / 255.0

    for start in range(0, len(corners), tiles_per_run):
        group = corners[start:start + tiles_per_run]
        before_input = stack(before_array, group)
        after_input = stack(after_array, group)
        missing = tiles_per_run - len(group)
        if missing and isinstance(model.session.get_inputs()[0].shape[0], int):
            # A fixed-size model needs a full batch; the extra tiles are ignored.
            before_input = np.concatenate([before_input, np.repeat(before_input[-1:], missing, 0)])
            after_input = np.concatenate([after_input, np.repeat(after_input[-1:], missing, 0)])

        logits = model.session.run(None, {"before": before_input, "after": after_input})[0]
        # sigmoid(logit) >= threshold, without computing the sigmoid
        threshold = min(max(model.decision_threshold, 1e-6), 1 - 1e-6)
        changed = logits[:, 0] >= np.log(threshold / (1 - threshold))
        for (y, x), tile in zip(group, changed):
            prediction_mask[y:y + PATCH_SIZE, x:x + PATCH_SIZE] = tile

    elapsed = time.perf_counter() - started_at
    print(
        f"ONNX inference completed: {len(corners)} patches in {elapsed:.2f}s "
        f"(threads={ORT_THREADS})."
    )
    return prediction_mask[:height, :width]


# =====================================
# PYTORCH PATCH INFERENCE FALLBACK
# =====================================

def predict_with_pytorch(before, after, model):

    started_at = time.perf_counter()

    before_array = (
        np.asarray(before.convert("RGB"), dtype=np.float32) / 255.0
    )

    after_array = (
        np.asarray(after.convert("RGB"), dtype=np.float32) / 255.0
    )

    height, width, _ = before_array.shape

    pad_h = (PATCH_SIZE - height % PATCH_SIZE) % PATCH_SIZE
    pad_w = (PATCH_SIZE - width % PATCH_SIZE) % PATCH_SIZE

    if pad_h or pad_w:

        before_array = np.pad(
            before_array,
            ((0, pad_h), (0, pad_w), (0, 0)),
            mode="reflect"
        )

        after_array = np.pad(
            after_array,
            ((0, pad_h), (0, pad_w), (0, 0)),
            mode="reflect"
        )

    padded_height, padded_width, _ = before_array.shape

    prediction_mask = np.zeros(
        (padded_height, padded_width),
        dtype=np.uint8
    )

    batch_before = []
    batch_after = []
    positions = []

    processed = 0

    def process_batch():

        nonlocal processed

        if not batch_before:
            return

        before_batch = np.stack(
            batch_before
        ).transpose(0, 3, 1, 2).copy()

        after_batch = np.stack(
            batch_after
        ).transpose(0, 3, 1, 2).copy()

        with torch.inference_mode():

            logits = model(
                torch.from_numpy(before_batch),
                torch.from_numpy(after_batch)
            )

            predictions = (
                torch.sigmoid(logits) >= model.decision_threshold
            ).to(torch.uint8).cpu().numpy()

        for index, (y, x) in enumerate(positions):

            prediction_mask[
                y:y + PATCH_SIZE,
                x:x + PATCH_SIZE
            ] = predictions[index, 0]

        processed += len(batch_before)

        batch_before.clear()
        batch_after.clear()
        positions.clear()

    for y in range(0, padded_height, PATCH_SIZE):

        for x in range(0, padded_width, PATCH_SIZE):

            batch_before.append(
                before_array[y:y + PATCH_SIZE, x:x + PATCH_SIZE]
            )

            batch_after.append(
                after_array[y:y + PATCH_SIZE, x:x + PATCH_SIZE]
            )

            positions.append((y, x))

            if len(batch_before) >= BATCH_SIZE:
                process_batch()

    process_batch()

    elapsed = time.perf_counter() - started_at

    print(
        f"PyTorch inference completed: "
        f"{processed} patches in {elapsed:.2f}s."
    )

    return prediction_mask[:height, :width].astype(bool)


# =====================================
# MAIN PATCH INFERENCE ROUTER
# =====================================

def predict_with_patches(before, after, model):

    if before.size != after.size:
        raise ValueError(
            "Before and after images must have identical dimensions."
        )

    if isinstance(model, ONNXModel):

        return predict_with_onnx(
            before,
            after,
            model
        )

    return predict_with_pytorch(
        before,
        after,
        model
    )


# =====================================
# MAIN PREDICTION FUNCTION
# =====================================

def predict_change(before, after, threshold=25, model=None):

    if before.size != after.size:
        raise ValueError(
            "Before and after images must have identical dimensions."
        )

    if model is None:
        model = load_model_if_available()

    if model is not None:

        model.eval()

        mask = predict_with_patches(
            before,
            after,
            model
        )

        return mask, "Trained Siamese U-Net (ONNX/Patch-Based)"

    # =================================
    # RGB DIFFERENCE FALLBACK
    # =================================

    a = np.asarray(
        before.convert("RGB"),
        dtype=np.float32
    )

    b = np.asarray(
        after.convert("RGB"),
        dtype=np.float32
    )

    diff = np.mean(
        np.abs(a - b),
        axis=2
    )

    filtered = Image.fromarray(
        np.uint8(np.clip(diff * 2, 0, 255))
    ).filter(
        ImageFilter.MedianFilter(5)
    )

    mask = np.asarray(filtered) > threshold * 2.55

    return mask, "RGB difference baseline (demo)"
