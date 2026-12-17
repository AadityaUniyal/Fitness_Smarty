/** Meal photos are shrunk on the device before upload: about 1024 px on the long side is plenty to name the
 * foods, keeps uploads near 150–300 KB on slow mobile data, and drops the camera's location data (EXIF). */

export const MAX_PHOTO_SIDE = 1024;

/** The size to draw an image at so its long side is at most `max`, keeping the shape. */
export function fitWithin(width: number, height: number, max = MAX_PHOTO_SIDE): { width: number; height: number } {
  const scale = Math.min(1, max / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

/** A JPEG of the photo, shrunk, as base64 without the data: prefix. */
export async function shrinkPhoto(file: File): Promise<{ data: string; mimeType: 'image/jpeg' }> {
  if (!file.type.startsWith('image/')) throw new Error('That file isn’t a photo.');
  const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => {
    throw new Error('That photo couldn’t be opened. Try a JPEG or PNG.');
  });
  const { width, height } = fitWithin(bitmap.width, bitmap.height);
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('This browser can’t prepare photos.');
  context.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.82));
  if (!blob) throw new Error('This browser can’t prepare photos.');
  const dataUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error('That photo couldn’t be read.'));
    reader.readAsDataURL(blob);
  });
  return { data: dataUrl.slice(dataUrl.indexOf(',') + 1), mimeType: 'image/jpeg' };
}
