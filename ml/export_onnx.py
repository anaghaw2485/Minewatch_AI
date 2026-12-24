"""Convert checkpoints/best_model.pth into the file the server loads,
checkpoints/minewatch_siamese.onnx, and check that both give the same answers.

    python ml/export_onnx.py
"""
import sys
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
import torch.nn.functional as F

ML_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ML_DIR))
from model import SiameseUNet  # noqa: E402

ROOT = ML_DIR.parent
CHECKPOINT = ROOT / "checkpoints" / "best_model.pth"
OUTPUT = ROOT / "checkpoints" / "minewatch_siamese.onnx"


class ExportWrapper(torch.nn.Module):
    """The same network, with both images going through the encoder together."""

    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, before, after):
        count = before.shape[0]
        features = self.model.encoder(torch.cat((before, after), dim=0))
        first = [f[:count] for f in features]
        second = [f[count:] for f in features]
        x = torch.abs(first[-1] - second[-1])
        for i, decoder in enumerate(self.model.decoders):
            skip1, skip2 = first[-2 - i], second[-2 - i]
            x = F.interpolate(x, size=skip1.shape[-2:], mode="bilinear", align_corners=False)
            x = decoder(torch.cat((x, skip1, skip2), dim=1))
        return self.model.head(x)


def main():
    checkpoint = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    model = SiameseUNet(widths=tuple(checkpoint.get("widths", (16, 32, 64, 128))))
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()
    wrapper = ExportWrapper(model).eval()

    example = (torch.rand(2, 3, 256, 256), torch.rand(2, 3, 256, 256))
    with torch.inference_mode():
        torch.onnx.export(
            wrapper, example, str(OUTPUT),
            input_names=["before", "after"], output_names=["change_mask"],
            dynamic_axes={name: {0: "tiles"} for name in ("before", "after", "change_mask")},
            opset_version=17, dynamo=False,
        )
    onnx.checker.check_model(str(OUTPUT))

    # Compare on a different number of tiles than the export used.
    before, after = torch.rand(3, 3, 256, 256), torch.rand(3, 3, 256, 256)
    with torch.inference_mode():
        expected = model(before, after).numpy()
    session = ort.InferenceSession(str(OUTPUT), providers=["CPUExecutionProvider"])
    actual = session.run(None, {"before": before.numpy(), "after": after.numpy()})[0]
    difference = float(np.abs(actual - expected).max())
    print(f"Saved {OUTPUT}. Largest difference from PyTorch: {difference:.2e}")
    if difference > 1e-3:
        raise SystemExit("The exported model does not match. Do not use it.")


if __name__ == "__main__":
    main()
