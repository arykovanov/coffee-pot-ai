import { parseRgb565ContentType, rgb565ToRgba } from './rgb565.ts';

export const DEFAULT_BOARD_ADDRESS = 'coffee-pot.local';

function boardUrl(address: string, path: string): string {
  const value = address.trim();
  if (!value) throw new Error('Enter the ESP32 hostname or IP address.');
  let url: URL;
  try {
    url = new URL(value.includes('://') ? value : `http://${value}`);
  } catch {
    throw new Error('Enter a valid hostname, IP address or HTTP URL, optionally including a port.');
  }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) {
    throw new Error('Use an HTTP or HTTPS board address without a username or password.');
  }
  return new URL(path, url.origin).href;
}

export function cameraFrameUrl(address: string): string {
  return boardUrl(address, '/camera/frame');
}

export async function setLed(address: string, on: boolean): Promise<void> {
  const response = await fetch(boardUrl(address, on ? '/led/on' : '/led/off'), {
    method: 'POST', credentials: 'omit', signal: AbortSignal.timeout(3000),
  });
  if (!response.ok) throw new Error(`LED returned HTTP ${response.status}.`);
}

export async function decodeCameraFrame(response: Response, signal?: AbortSignal): Promise<ImageBitmap> {
  const format = parseRgb565ContentType(response.headers.get('Content-Type') ?? '');
  if (format) {
    const buffer = await response.arrayBuffer();
    signal?.throwIfAborted();
    const image = new ImageData(rgb565ToRgba(buffer, format), format.width, format.height);
    return createImageBitmap(image);
  }
  const blob = await response.blob();
  signal?.throwIfAborted();
  return createImageBitmap(blob);
}

export async function streamFrames(
  url: string,
  signal: AbortSignal,
  displayFrame: (frame: ImageBitmap) => void,
): Promise<void> {
  try {
    while (!signal.aborted) {
      const response = await fetch(url, { signal, cache: 'no-store', credentials: 'omit' });
      if (!response.ok) throw new Error(`Camera returned HTTP ${response.status}.`);
      const frame = await decodeCameraFrame(response, signal);
      try {
        if (signal.aborted) return;
        displayFrame(frame);
      } finally {
        frame.close();
      }
      // Display and release this frame before immediately requesting the next one.
    }
  } catch (error) {
    if (!signal.aborted) throw error;
  }
}
