import assert from 'node:assert/strict';
import test from 'node:test';
import type { TestContext } from 'node:test';
import { DEFAULT_BOARD_ADDRESS, cameraFrameUrl, decodeCameraFrame, setLed, streamFrames } from './camera.ts';

function mockDecoder(t: TestContext, decode: (source: ImageBitmapSource) => Promise<ImageBitmap>): void {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'createImageBitmap');
  Object.defineProperty(globalThis, 'createImageBitmap', {
    value: decode, configurable: true, writable: true,
  });
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'createImageBitmap', previous);
    else Reflect.deleteProperty(globalThis, 'createImageBitmap');
  });
}

function frame(close: () => void): ImageBitmap {
  return { width: 320, height: 240, close };
}

test('the default address uses the ESP32 mDNS hostname', () => {
  assert.equal(cameraFrameUrl(DEFAULT_BOARD_ADDRESS), 'http://coffee-pot.local/camera/frame');
});

test('board addresses resolve to the camera endpoint', () => {
  assert.equal(cameraFrameUrl(' 192.168.0.100 '), 'http://192.168.0.100/camera/frame');
  assert.equal(cameraFrameUrl('localhost:8080'), 'http://localhost:8080/camera/frame');
  assert.equal(cameraFrameUrl('https://camera.local/old?query=1'), 'https://camera.local/camera/frame');
  assert.equal(cameraFrameUrl('[::1]:8080'), 'http://[::1]:8080/camera/frame');
  for (const value of ['', 'http://', 'bad address', 'ftp://camera.local', 'http://user:pass@camera.local']) {
    assert.throws(() => cameraFrameUrl(value));
  }
});

test('LED commands send empty POSTs to the selected board', async (t) => {
  const urls: string[] = [];
  t.mock.method(globalThis, 'fetch', async (url: string, options: RequestInit) => {
    urls.push(url);
    assert.equal(options.method, 'POST');
    assert.equal(options.credentials, 'omit');
    assert.equal(options.body, undefined);
    assert.ok(options.signal instanceof AbortSignal);
    return new Response(null, { status: 204 });
  });
  await setLed(' 192.168.0.100:8081 ', true);
  await setLed('https://board.local/path', false);
  assert.deepEqual(urls, ['http://192.168.0.100:8081/led/on', 'https://board.local/led/off']);
});

test('LED commands reject invalid addresses and report HTTP failures', async (t) => {
  const request = t.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 503 }));
  await assert.rejects(setLed('bad address', true), /valid hostname/);
  assert.equal(request.mock.callCount(), 0);
  await assert.rejects(setLed('board.local', false), /HTTP 503/);
  assert.equal(request.mock.callCount(), 1);
});

test('each frame is displayed and released before the next request; stopping cancels it', async (t) => {
  const controller = new AbortController();
  const nextRequest = Promise.withResolvers<void>();
  const events: string[] = [];
  let count = 0;
  t.mock.method(globalThis, 'fetch', async (url: RequestInfo | URL, options: RequestInit = {}) => {
    assert.equal(url, 'http://camera.local/camera/frame');
    assert.equal(options.cache, 'no-store');
    assert.equal(options.signal, controller.signal);
    events.push('fetch');
    if (++count === 1) return new Response(new Blob(['frame']));
    nextRequest.resolve();
    const signal = options.signal;
    assert.ok(signal);
    return new Promise<Response>((_resolve, reject) => {
      signal.addEventListener('abort', () => reject(signal.reason), { once: true });
    });
  });
  mockDecoder(t, async () => frame(() => { events.push('close'); }));

  const streaming = streamFrames('http://camera.local/camera/frame', controller.signal,
    () => events.push('display'));
  await nextRequest.promise;
  assert.deepEqual(events, ['fetch', 'display', 'close', 'fetch']);
  controller.abort();
  await streaming;
  assert.equal(count, 2);
});

test('an HTTP failure stops acquisition instead of hammering the board', async (t) => {
  const request = t.mock.method(globalThis, 'fetch', async () => new Response('', { status: 500 }));
  await assert.rejects(streamFrames('http://camera.local/camera/frame', new AbortController().signal,
    () => assert.fail('A failed response must not be displayed')), /HTTP 500/);
  assert.equal(request.mock.callCount(), 1);
});

test('stopping during decoding releases the decoded frame without displaying it', async (t) => {
  const controller = new AbortController();
  const decoding = Promise.withResolvers<void>();
  const decoded = Promise.withResolvers<ImageBitmap>();
  let closed = false;
  const request = t.mock.method(globalThis, 'fetch', async () => new Response(new Blob(['frame'])));
  mockDecoder(t, () => {
    decoding.resolve();
    return decoded.promise;
  });
  const streaming = streamFrames('http://camera.local/camera/frame', controller.signal,
    () => assert.fail('A cancelled frame must not be displayed'));
  await decoding.promise;
  controller.abort();
  decoded.resolve(frame(() => { closed = true; }));
  await streaming;
  assert.equal(closed, true);
  assert.equal(request.mock.callCount(), 1);
});

test('a drawing failure still releases the decoded image', async (t) => {
  let closed = false;
  t.mock.method(globalThis, 'fetch', async () => new Response(new Blob(['frame'])));
  mockDecoder(t, async () => frame(() => { closed = true; }));
  await assert.rejects(streamFrames('http://camera.local/camera/frame', new AbortController().signal,
    () => { throw new Error('Drawing failed'); }), /Drawing failed/);
  assert.equal(closed, true);
});

test('invalid image data stops the stream', async (t) => {
  const request = t.mock.method(globalThis, 'fetch', async () => new Response('not an image'));
  mockDecoder(t, async () => { throw new Error('Cannot decode image'); });
  await assert.rejects(streamFrames('http://camera.local/camera/frame', new AbortController().signal,
    () => assert.fail('An invalid image must not be displayed')), /Cannot decode image/);
  assert.equal(request.mock.callCount(), 1);
});

test('raw responses are converted into ImageData before creating a browser bitmap', async (t) => {
  class TestImageData {
    constructor(public data: Uint8ClampedArray, public width: number, public height: number) {}
  }
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'ImageData');
  Object.defineProperty(globalThis, 'ImageData', { value: TestImageData, configurable: true });
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'ImageData', previous);
    else Reflect.deleteProperty(globalThis, 'ImageData');
  });
  const expected = frame(() => {});
  mockDecoder(t, async (source) => {
    assert.ok(source instanceof TestImageData);
    assert.equal(source.width, 2);
    assert.equal(source.height, 1);
    assert.deepEqual(Array.from(source.data), [255, 0, 0, 255, 0, 0, 255, 255]);
    return expected;
  });
  const response = new Response(new Uint8Array([0xf8, 0x00, 0x00, 0x1f]), {
    headers: { 'Content-Type': 'image/x.rgb565; width=2; height=1; byte-order=big-endian' },
  });
  assert.equal(await decodeCameraFrame(response), expected);
});

test('cancellation prevents conversion after receiving a raw response body', async (t) => {
  const controller = new AbortController();
  controller.abort();
  mockDecoder(t, async () => assert.fail('A cancelled response must not be decoded'));
  const response = new Response(new Uint8Array([0xf8, 0x00]), {
    headers: { 'Content-Type': 'image/x.rgb565; width=1; height=1; byte-order=big-endian' },
  });
  await assert.rejects(decodeCameraFrame(response, controller.signal), { name: 'AbortError' });
});
