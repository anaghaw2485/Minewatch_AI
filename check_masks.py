
from PIL import Image
from pathlib import Path
import numpy as np

locations = ["India_03", "India_06"]

for location in locations:

    mask_folder = Path("data/processed") / location / "masks"

    total_white = 0
    total_black = 0
    patches_with_changes = 0

    mask_files = list(mask_folder.glob("*.png"))

    for mask_path in mask_files:
        mask = np.array(Image.open(mask_path).convert("L"))

        white = np.sum(mask == 255)
        black = np.sum(mask == 0)

        total_white += white
        total_black += black

        if white > 0:
            patches_with_changes += 1

    total = total_white + total_black

    print("\nLocation:", location)
    print("Total patches:", len(mask_files))
    print("Patches containing white pixels:", patches_with_changes)
    print("Patches without white pixels:", len(mask_files) - patches_with_changes)
    print("White pixels:", total_white)
    print("Black pixels:", total_black)
    print("White percentage:", round(total_white / total * 100, 2))
