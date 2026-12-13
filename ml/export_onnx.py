from pathlib import Path
import sys
import torch
import torch.nn as nn
import torch.nn.functional as F
import onnx

ML_DIR = Path(__file__).resolve().parent
ROOT = ML_DIR.parent

sys.path.insert(0, str(ML_DIR))

from model import SiameseUNet


CHECKPOINT = ROOT / "checkpoints" / "best_model.pth"
OUTPUT = ROOT / "checkpoints" / "minewatch_siamese_batch.onnx"

BATCH_SIZE = 4


class ONNXCompatibleSiamese(nn.Module):

    def __init__(self, original_model):
        super().__init__()
        self.encoder = original_model.encoder
        self.decoders = original_model.decoders
        self.head = original_model.head

    def forward(self, before, after):

        batch_size = before.shape[0]

        combined = torch.cat((before, after), dim=0)

        features = self.encoder(combined)

        before_features = []
        after_features = []

        for feature in features:
            before_features.append(feature[:batch_size])
            after_features.append(feature[batch_size:])

        x = torch.abs(
            before_features[-1] - after_features[-1]
        )

        for i, decoder in enumerate(self.decoders):

            skip1 = before_features[-2 - i]
            skip2 = after_features[-2 - i]

            x = F.interpolate(
                x,
                size=skip1.shape[-2:],
                mode="bilinear",
                align_corners=False,
            )

            x = torch.cat((x, skip1, skip2), dim=1)

            x = decoder(x)

        return self.head(x)


def main():

    device = torch.device("cpu")

    original_model = SiameseUNet(
        widths=(16, 32, 64, 128)
    )

    checkpoint = torch.load(
        CHECKPOINT,
        map_location=device,
        weights_only=True
    )

    state = (
        checkpoint["model_state_dict"]
        if "model_state_dict" in checkpoint
        else checkpoint
    )

    original_model.load_state_dict(state)
    original_model.eval()

    model = ONNXCompatibleSiamese(original_model)
    model.eval()

    before = torch.randn(
        BATCH_SIZE, 3, 256, 256
    )

    after = torch.randn(
        BATCH_SIZE, 3, 256, 256
    )

    with torch.inference_mode():

        torch.onnx.export(
            model,
            (before, after),
            str(OUTPUT),
            input_names=["before", "after"],
            output_names=["change_mask"],
            opset_version=17,
            dynamo=False,
        )

    onnx.checker.check_model(str(OUTPUT))

    print("Batch-compatible ONNX export successful!")
    print("Fixed batch size:", BATCH_SIZE)
    print("Saved:", OUTPUT)


if __name__ == "__main__":
    main()
