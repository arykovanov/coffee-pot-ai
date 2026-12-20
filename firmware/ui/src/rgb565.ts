export const RGB565_MEDIA_TYPE = 'image/x.rgb565';

export type Rgb565Format = {
  width: number;
  height: number;
  byteOrder: 'big-endian' | 'little-endian';
};

function validDimension(value: number): boolean {
  return Number.isInteger(value) && value > 0 && value <= 4096;
}

export function parseRgb565ContentType(contentType: string): Rgb565Format | null {
  const [mediaType, ...parts] = contentType.split(';');
  if (![RGB565_MEDIA_TYPE, 'image/rgb565'].includes(mediaType.trim().toLowerCase())) return null;

  const parameters = new Map<string, string>();
  for (const part of parts) {
    const match = /^\s*([\w-]+)\s*=\s*(?:"([^"\\]*)"|([^\s";]+))\s*$/.exec(part);
    if (!match) throw new Error('Invalid RGB565 Content-Type parameter.');
    const name = match[1].toLowerCase();
    if (parameters.has(name)) throw new Error(`Duplicate RGB565 parameter: ${name}.`);
    parameters.set(name, match[2] ?? match[3]);
  }

  const widthText = parameters.get('width') ?? '';
  const heightText = parameters.get('height') ?? '';
  const width = Number(widthText);
  const height = Number(heightText);
  if (!/^\d+$/.test(widthText) || !/^\d+$/.test(heightText)
      || !validDimension(width) || !validDimension(height)) {
    throw new Error('RGB565 width and height must be integers between 1 and 4096.');
  }
  const byteOrder = parameters.get('byte-order')?.toLowerCase();
  if (byteOrder !== 'big-endian' && byteOrder !== 'little-endian') {
    throw new Error('RGB565 byte-order must be big-endian or little-endian.');
  }
  return { width, height, byteOrder };
}

export function rgb565ToRgba(
  buffer: ArrayBuffer,
  { width, height, byteOrder }: Rgb565Format,
): Uint8ClampedArray<ArrayBuffer> {
  if (!validDimension(width) || !validDimension(height)) {
    throw new Error('RGB565 width and height must be integers between 1 and 4096.');
  }
  const expectedBytes = width * height * 2;
  if (buffer.byteLength !== expectedBytes) {
    throw new Error(`Invalid RGB565 frame size: expected ${expectedBytes} bytes, received ${buffer.byteLength}.`);
  }

  const pixels = new DataView(buffer);
  const rgba = new Uint8ClampedArray(width * height * 4);
  const littleEndian = byteOrder === 'little-endian';
  for (let source = 0, target = 0; source < expectedBytes; source += 2, target += 4) {
    const pixel = pixels.getUint16(source, littleEndian);
    const red = pixel >>> 11;
    const green = (pixel >>> 5) & 0x3f;
    const blue = pixel & 0x1f;
    rgba[target] = (red << 3) | (red >>> 2);
    rgba[target + 1] = (green << 2) | (green >>> 4);
    rgba[target + 2] = (blue << 3) | (blue >>> 2);
    rgba[target + 3] = 255;
  }
  return rgba;
}
