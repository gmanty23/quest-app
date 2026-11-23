/**
 * Camera helpers for the BeReal step proofs: open a camera, grab a frame, downscale a picked file.
 * Every photo leaves the browser as a JPEG data URL no larger than MAX_SIDE px (a few hundred kB).
 */
export const MAX_SIDE = 1280;
export const JPEG_QUALITY = 0.85;

export type Facing = "environment" | "user";

/** Scale (w, h) down so the longer side is at most `max`; never scales up. */
export function fitSize(w: number, h: number, max = MAX_SIDE): { w: number; h: number } {
  if (w <= 0 || h <= 0) return { w: 0, h: 0 };
  const k = Math.min(1, max / Math.max(w, h));
  return { w: Math.round(w * k), h: Math.round(h * k) };
}

export function cameraSupported(): boolean {
  return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
}

/** Open the back ("environment") or front ("user") camera. `facingMode` is a preference: a laptop's only webcam answers both. */
export function openCamera(facing: Facing): Promise<MediaStream> {
  return navigator.mediaDevices.getUserMedia({
    video: { facingMode: { ideal: facing }, width: { ideal: 1920 }, height: { ideal: 1440 } },
    audio: false,
  });
}

export function stopStream(stream: MediaStream | null | undefined): void {
  stream?.getTracks().forEach((t) => t.stop());
}

function draw(src: CanvasImageSource, w: number, h: number, mirror: boolean): string {
  const size = fitSize(w, h);
  const canvas = document.createElement("canvas");
  canvas.width = size.w;
  canvas.height = size.h;
  const ctx = canvas.getContext("2d");
  if (!ctx || !size.w) throw new Error("Could not read the camera image.");
  if (mirror) {  // a selfie is saved as the traveller saw it in the preview
    ctx.translate(size.w, 0);
    ctx.scale(-1, 1);
  }
  ctx.drawImage(src, 0, 0, size.w, size.h);
  return canvas.toDataURL("image/jpeg", JPEG_QUALITY);
}

/** The current frame of a playing <video> as a downscaled JPEG data URL. */
export function grabFrame(video: HTMLVideoElement, mirror = false): string {
  return draw(video, video.videoWidth, video.videoHeight, mirror);
}

/** A picked image file (the fallback when the live camera is unavailable) as a downscaled JPEG data URL. */
export async function fileToDataUrl(file: File): Promise<string> {
  if (typeof createImageBitmap === "function") {
    try {
      const bmp = await createImageBitmap(file);
      try {
        return draw(bmp, bmp.width, bmp.height, false);
      } finally {
        bmp.close();
      }
    } catch {
      /* an unusual format: send it as it is, the backend checks it */
    }
  }
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(new Error("Could not read the photo."));
    r.readAsDataURL(file);
  });
}
