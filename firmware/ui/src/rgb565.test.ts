import assert from 'node:assert/strict';
import test from 'node:test';
import { parseRgb565ContentType, rgb565ToRgba } from './rgb565.ts';
import type { Rgb565Format } from './rgb565.ts';

const header = 'image/x.rgb565; width=3; height=2; byte-order=big-endian';

test('parses private RGB565 dimensions, parameter order, case, and quoted values', () => {
  assert.deepEqual(parseRgb565ContentType(header), { width: 3, height: 2, byteOrder: 'big-endian' });
  assert.deepEqual(parseRgb565ContentType(' Image/X.RGB565 ; HEIGHT="1"; byte-order="LITTLE-ENDIAN"; width=2'),
    { width: 2, height: 1, byteOrder: 'little-endian' });
  assert.deepEqual(parseRgb565ContentType(header.replace('image/x.rgb565', 'image/rgb565')),
    { width: 3, height: 2, byteOrder: 'big-endian' });
});

test('leaves encoded images to the native browser decoder', () => {
  for (const value of ['', 'image/jpeg', 'image/png', 'application/octet-stream']) {
    assert.equal(parseRgb565ContentType(value), null);
  }
});

test('rejects missing or malformed raw frame metadata', () => {
  for (const value of [
    'image/x.rgb565',
    'image/x.rgb565; width=3; byte-order=big-endian',
    'image/x.rgb565; width=3; height=2',
    header.replace('width=3', 'width=0'),
    header.replace('width=3', 'width=-3'),
    header.replace('width=3', 'width=3.5'),
    header.replace('width=3', 'width=1e3'),
    header.replace('width=3', 'width=0x3'),
    header.replace('width=3', 'width=4097'),
    header.replace('big-endian', 'native'),
    `${header}; width=4`,
    `${header}; invalid`,
    `${header}; width="4`,
  ]) {
    assert.throws(() => parseRgb565ContentType(value), /RGB565/, value);
  }
});

for (const byteOrder of ['big-endian', 'little-endian'] as const) {
  test(`converts ${byteOrder} RGB565 colors to opaque RGBA in row order`, () => {
    const buffer = new ArrayBuffer(12);
    const data = new DataView(buffer);
    [0xf800, 0x07e0, 0x001f, 0x0000, 0xffff, 0x8410].forEach((pixel, index) => {
      data.setUint16(index * 2, pixel, byteOrder === 'little-endian');
    });
    assert.deepEqual(Array.from(rgb565ToRgba(buffer, { width: 3, height: 2, byteOrder })), [
      255, 0, 0, 255, 0, 255, 0, 255, 0, 0, 255, 255,
      0, 0, 0, 255, 255, 255, 255, 255, 132, 130, 132, 255,
    ]);
  });
}

test('rejects incomplete and oversized bodies before allocating the RGBA buffer', () => {
  const format: Rgb565Format = { width: 3, height: 2, byteOrder: 'big-endian' };
  for (const bytes of [0, 1, 10, 11, 13, 14]) {
    assert.throws(() => rgb565ToRgba(new ArrayBuffer(bytes), format), /expected 12 bytes/);
  }
  for (const width of [0, -1, 1.5, 4097, Infinity, NaN]) {
    assert.throws(() => rgb565ToRgba(new ArrayBuffer(12), { ...format, width }), /width and height/);
  }
});
