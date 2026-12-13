import torch
import torch.nn as nn
import torch.nn.functional as F


class ConvBlock(nn.Module):
    def __init__(self, in_ch, out_ch):
        super().__init__()

        self.net = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),

            nn.Conv2d(out_ch, out_ch, 3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.net(x)


class Encoder(nn.Module):
    def __init__(self, in_ch=3, widths=(16, 32, 64, 128)):
        super().__init__()

        self.blocks = nn.ModuleList()
        self.pool = nn.MaxPool2d(2)

        prev = in_ch
        for width in widths:
            self.blocks.append(ConvBlock(prev, width))
            prev = width

    def forward(self, x):
        features = []

        for i, block in enumerate(self.blocks):
            x = block(x)
            features.append(x)

            if i < len(self.blocks) - 1:
                x = self.pool(x)

        return features


class SiameseUNet(nn.Module):
    def __init__(
        self,
        in_channels=3,
        widths=(16, 32, 64, 128),
        out_channels=1,
    ):
        super().__init__()

        if len(widths) < 2:
            raise ValueError("SiameseUNet requires at least two encoder widths.")

        self.encoder = Encoder(in_channels, widths)
        self.decoders = nn.ModuleList()

        for i in range(len(widths) - 1, 0, -1):
            current_channels = widths[i]
            next_channels = widths[i - 1]

            # Keep the original input channel count so existing trained
            # checkpoints remain compatible.
            decoder_in = current_channels + (2 * next_channels)
            self.decoders.append(ConvBlock(decoder_in, next_channels))

        self.head = nn.Conv2d(widths[0], out_channels, 1)

    def _encode_pair(self, before, after):
        """
        During inference, encode both images in one batched encoder call.
        In training, retain the original two-pass behavior so BatchNorm
        training statistics behave as they did in the original model.
        """
        if self.training:
            return self.encoder(before), self.encoder(after)

        batch_size = before.shape[0]
        combined = torch.cat((before, after), dim=0)
        combined_features = self.encoder(combined)

        before_features = []
        after_features = []

        for feature in combined_features:
            before_feature, after_feature = feature.split(batch_size, dim=0)
            before_features.append(before_feature)
            after_features.append(after_feature)

        return before_features, after_features

    def forward(self, before, after):
        if before.ndim != 4 or after.ndim != 4:
            raise ValueError("before and after must be 4D tensors: [B, C, H, W].")

        if before.shape != after.shape:
            raise ValueError(
                "before and after tensors must have identical shapes; "
                f"got {tuple(before.shape)} and {tuple(after.shape)}."
            )

        f1, f2 = self._encode_pair(before, after)

        # Bottleneck feature difference.
        x = torch.abs(f1[-1] - f2[-1])

        for i, decoder in enumerate(self.decoders):
            skip1 = f1[-2 - i]
            skip2 = f2[-2 - i]

            x = F.interpolate(
                x,
                size=skip1.shape[-2:],
                mode="bilinear",
                align_corners=False,
            )

            # Preserve the original trained architecture and checkpoint shape.
            x = torch.cat((x, skip1, skip2), dim=1)
            x = decoder(x)

        return self.head(x)
