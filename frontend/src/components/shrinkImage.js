// Big photos are shrunk in the browser before upload, so any size can be chosen
// and the upload stays small. The server shrinks again if it needs to.
const MAX_PIXELS = 16_000_000;
const MAX_BYTES = 20 * 1024 * 1024;

export async function shrinkImage(file) {
  const bitmap = await createImageBitmap(file);
  const { width, height } = bitmap;
  try {
    if (width * height <= MAX_PIXELS && file.size <= MAX_BYTES) return { file, width, height };

    const scale = Math.min(1, Math.sqrt(MAX_PIXELS / (width * height)));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.floor(width * scale));
    canvas.height = Math.max(1, Math.floor(height * scale));
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);

    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.92));
    if (!blob) throw new Error("The image could not be shrunk.");
    const name = file.name.replace(/\.[^.]*$/, "") + ".jpg";
    return {
      file: new File([blob], name, { type: "image/jpeg" }),
      width: canvas.width,
      height: canvas.height,
      shrunkFrom: { width, height },
    };
  } finally {
    bitmap.close();
  }
}
