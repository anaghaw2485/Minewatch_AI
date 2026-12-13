import cv2
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

folder = Path("data/MineNetCD/MCD/India_06")

before = cv2.imread(str(folder / "im1.jpg"))
after = cv2.imread(str(folder / "im2.jpg"))

if before is None or after is None:
    raise FileNotFoundError("Satellite images not found")

# Select a surrounding region away from the central mining pit
# Coordinates are based on the original 6144 x 9216 images.
x1, y1 = 500, 500
x2, y2 = 2500, 2500

before_crop = before[y1:y2, x1:x2]
after_crop = after[y1:y2, x1:x2]

# Convert to grayscale
gray1 = cv2.cvtColor(before_crop, cv2.COLOR_BGR2GRAY)
gray2 = cv2.cvtColor(after_crop, cv2.COLOR_BGR2GRAY)

# Resize for faster processing
gray1 = cv2.resize(gray1, None, fx=0.5, fy=0.5)
gray2 = cv2.resize(gray2, None, fx=0.5, fy=0.5)

# Detect SIFT features
sift = cv2.SIFT_create(nfeatures=3000)

kp1, des1 = sift.detectAndCompute(gray1, None)
kp2, des2 = sift.detectAndCompute(gray2, None)

print("T1 keypoints:", len(kp1))
print("T2 keypoints:", len(kp2))

if des1 is None or des2 is None:
    raise RuntimeError("Could not detect sufficient features")

# Match descriptors
matcher = cv2.BFMatcher()

matches = matcher.knnMatch(des1, des2, k=2)

good = []

for pair in matches:
    if len(pair) == 2:
        m, n = pair

        if m.distance < 0.7 * n.distance:
            good.append(m)

print("Good matches:", len(good))

if len(good) < 4:
    raise RuntimeError("Insufficient matches for alignment estimation")

p1 = np.float32([kp1[m.queryIdx].pt for m in good])
p2 = np.float32([kp2[m.trainIdx].pt for m in good])

# Estimate affine transformation using RANSAC
matrix, inliers = cv2.estimateAffinePartial2D(
    p1,
    p2,
    method=cv2.RANSAC,
    ransacReprojThreshold=3
)

if matrix is None:
    raise RuntimeError("Transformation estimation failed")

print("Geometric inliers:", int(inliers.sum()), "/", len(good))
print("Estimated affine transformation:")
print(matrix)

# Visualize matches
match_image = cv2.drawMatches(
    gray1, kp1,
    gray2, kp2,
    good[:100],
    None,
    flags=cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS
)

output = Path("outputs/regional_alignment.png")

cv2.imwrite(str(output), match_image)

print("Saved:", output)

# Display result
plt.figure(figsize=(16, 7))
plt.imshow(cv2.cvtColor(match_image, cv2.COLOR_BGR2RGB))
plt.title("Regional Satellite Image Feature Matching")
plt.axis("off")
plt.show()