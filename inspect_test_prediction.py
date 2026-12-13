from pathlib import Path
import numpy as np
import onnxruntime as ort
from PIL import Image

BASE = Path(__file__).resolve().parent
DATA = BASE / "data" / "processed" / "India_06"
OUT = BASE / "outputs" / "test_inspection"

OUT.mkdir(parents=True, exist_ok=True)

options = ort.SessionOptions()
options.intra_op_num_threads = 8
options.inter_op_num_threads = 1

session = ort.InferenceSession(
    str(BASE / "checkpoints" / "minewatch_siamese.onnx"),
    sess_options=options,
    providers=["CPUExecutionProvider"]
)

files = sorted((DATA / "before").glob("patch_*.png"))

for index in [0, 100, 300, 500, 700]:

    path = files[index]
    name = path.name

    before = np.asarray(
        Image.open(path).convert("RGB"),
        dtype=np.float32
    ).transpose(2, 0, 1)[None] / 255.0

    after_img = Image.open(DATA / "after" / name).convert("RGB")
    after = np.asarray(after_img, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0

    gt = np.asarray(
        Image.open(DATA / "masks" / name).convert("L")
    ) > 127

    logits = session.run(
        None,
        {"before": before, "after": after}
    )[0]

    probs = 1 / (1 + np.exp(-np.clip(logits[0, 0], -80, 80)))
    pred = probs >= 0.80

    mask = (pred * 255).astype(np.uint8)

    overlay = np.asarray(after_img).copy()
    overlay[pred] = (
        0.55 * overlay[pred].astype(np.float32)
        + 0.45 * np.array([255, 0, 0])
    ).astype(np.uint8)

    Image.fromarray(mask).save(OUT / f"{index}_prediction.png")
    Image.fromarray((gt * 255).astype(np.uint8)).save(OUT / f"{index}_ground_truth.png")
    Image.fromarray(overlay).save(OUT / f"{index}_overlay.png")
    after_img.save(OUT / f"{index}_after.png")

print("Inspection images saved:", OUT)
