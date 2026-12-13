import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from pathlib import Path

folder = Path("data/MineNetCD/MCD/India_06")

before = np.array(Image.open(folder / "im1.jpg"))
after = np.array(Image.open(folder / "im2.jpg"))
mask = np.array(Image.open(folder / "ref.png"))

fig, axes = plt.subplots(1, 3, figsize=(18, 8))

axes[0].imshow(before)
axes[0].set_title("Original T1 - 2013")

axes[1].imshow(after)
axes[1].set_title("Original T2 - 2022")

axes[2].imshow(mask, cmap="gray")
axes[2].set_title("Original Reference Mask")

for ax in axes:
    ax.axis("off")

plt.tight_layout()
plt.savefig("outputs/original_india06.png", dpi=150)
plt.show()