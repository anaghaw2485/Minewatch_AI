import cv2
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

# Load original satellite images
folder = Path("data/MineNetCD/MCD/India_06")

before = cv2.imread(str(folder / "im1.jpg"))
after = cv2.imread(str(folder / "im2.jpg"))

if before is None or after is None:
    raise FileNotFoundError("Could not load satellite images")

# Convert to grayscale
gray_before = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY)
gray_after = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY)

# Resize for faster feature detection
scale = 0.25

gray_before = cv2.resize(gray_before, None, fx=scale, fy=scale)
gray_after = cv2.resize(gray_after, None, fx=scale, fy=scale)

# Detect and match features using SIFT
sift = cv2.SIFT_create(nfeatures=3000)

keypoints1, descriptors1 = sift.detectAndCompute(
    gray_before, None
)

keypoints2, descriptors2 = sift.detectAndCompute(
    gray_after, None
)

print("T1 keypoints:", len(keypoints1))
print("T2 keypoints:", len(keypoints2))

# Match features
matcher = cv2.BFMatcher()

matches = matcher.knnMatch(
    descriptors1,
    descriptors2,
    k=2
)

# Lowe's ratio test
good_matches = []

for pair in matches:
    if len(pair) == 2:
        m, n = pair

        if m.distance < 0.7 * n.distance:
            good_matches.append(m)

print("Good matches:", len(good_matches))

# Estimate geometric transformation
if len(good_matches) >= 4:

    points1 = np.float32([
        keypoints1[m.queryIdx].pt
        for m in good_matches
    ])

    points2 = np.float32([
        keypoints2[m.trainIdx].pt
        for m in good_matches
    ])

    matrix, inliers = cv2.findHomography(
        points1,
        points2,
        cv2.RANSAC,
        5.0
    )

    if matrix is not None:

        print(
            "Geometric inliers:",
            int(inliers.sum()),
            "/",
            len(good_matches)
        )

        print("Estimated transformation:")
        print(matrix)

    else:
        print("Homography estimation failed.")

else:
    print("Not enough feature matches.")

# Visualize feature matches
visualization = cv2.drawMatches(
    cv2.cvtColor(gray_before, cv2.COLOR_GRAY2BGR),
    keypoints1,
    cv2.cvtColor(gray_after, cv2.COLOR_GRAY2BGR),
    keypoints2,
    good_matches[:100],
    None,
    flags=cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS
)

output = Path("outputs/alignment_matches.png")

cv2.imwrite(str(output), visualization)

print("Saved visualization:", output)