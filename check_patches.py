from PIL import Image
import matplotlib.pyplot as plt
from pathlib import Path

base = Path("data/processed/India_03")

before = Image.open(base / "before/patch_0000.png")
after = Image.open(base / "after/patch_0000.png")
mask = Image.open(base / "masks/patch_0000.png")

fig, axes = plt.subplots(1, 3, figsize=(15, 5))

axes[0].imshow(before)
axes[0].set_title("Before Image")

axes[1].imshow(after)
axes[1].set_title("After Image")

axes[2].imshow(mask, cmap="gray")
axes[2].set_title("Ground Truth Mask")

for ax in axes:
    ax.axis("off")

plt.tight_layout()
plt.savefig("patch_visualization.png")
plt.show()

print("Mask unique values:", sorted(set(mask.getdata())))
print("Visualization saved as patch_visualization.png")
