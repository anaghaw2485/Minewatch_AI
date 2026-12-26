// Big photos are shrunk in the browser before upload, so any size can be chosen
// and the upload stays small. The server shrinks again if it needs to.
const MAX_PIXELS = 16_000_000;
const MAX_BYTES = 20 * 1024 * 1024;

export const isTiff = file => file.type === "image/tiff" || /\.tiff?$/i.test(file.name);

function encode(bitmap, width, height, quality) {
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.floor(width));
  canvas.height = Math.max(1, Math.floor(height));
  const context = canvas.getContext("2d");
  context.imageSmoothingQuality = "high";
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      blob => (blob ? resolve({ blob, width: canvas.width, height: canvas.height })
                    : reject(new Error("The image could not be shrunk."))),
      "image/jpeg", quality,
    ));
}

// maxBytes: the most this one image may weigh, for hosts that cap the size of a
// request (Vercel: 4.5 MB for both images together). The JPEG quality is lowered
// first and the pixel count only when that is not enough.
export async function shrinkImage(file, { maxBytes = MAX_BYTES } = {}) {
  const limit = Math.min(maxBytes, MAX_BYTES);
  let bitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch (error) {
    if (!isTiff(file)) throw error;
    // Most browsers cannot open TIFF, but the server can: send it unchanged.
    if (file.size <= limit) return { file, unopened: true };
    const tooBig = new Error(`${file.name} is too large to send as TIFF (limit ${(limit / 1048576).toFixed(1)} MB). Save it as JPG or PNG first.`);
    tooBig.forUser = true;
    throw tooBig;
  }
  const { width, height } = bitmap;
  try {
    if (width * height <= MAX_PIXELS && file.size <= limit) return { file, width, height };

    let scale = Math.min(1, Math.sqrt(MAX_PIXELS / (width * height)));
    let result = null;
    for (let attempt = 0; attempt < 8; attempt++) {
      for (const quality of [0.92, 0.85, 0.75]) {
        result = await encode(bitmap, width * scale, height * scale, quality);
        if (result.blob.size <= limit) break;
      }
      if (result.blob.size <= limit) break;
      // Shrink the pixel count in proportion to how far over the limit it is.
      scale *= Math.max(0.5, Math.min(0.9, Math.sqrt(limit / result.blob.size) * 0.95));
    }
    if (result.blob.size > limit) throw new Error("The image could not be made small enough to upload.");
    const name = file.name.replace(/\.[^.]*$/, "") + ".jpg";
    return {
      file: new File([result.blob], name, { type: "image/jpeg" }),
      width: result.width,
      height: result.height,
      shrunkFrom: result.width !== width || result.height !== height ? { width, height } : undefined,
    };
  } finally {
    bitmap.close();
  }
}
