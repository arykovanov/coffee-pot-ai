# ESP32 camera viewer

A single-page React application written entirely in TypeScript for the board's
`GET /camera/frame` endpoint. Application and test sources use `.ts`/`.tsx`;
JavaScript source files are not allowed.
The viewer supports the firmware's raw RGB565 response and browser-decodable
images such as JPEG. RGB565 is expanded to RGBA in the browser; no JPEG encoding
is required on the ESP32.

## GitHub Pages

After deployment, open the [camera viewer](https://arykovanov.github.io/coffee-pot-ai/)
from a device on the board's network. Select **Start camera** and allow local
network access if prompted. The viewer defaults to `coffee-pot.local` and
remembers the last address you used. If the hostname does not resolve, enter
the board's private IP address. The browser requests frames and sends LED
commands directly to the board. Keep the unauthenticated HTTP API on a trusted
local network.

Some browsers block HTTP requests from an HTTPS page. If the browser blocks
access, use the [local development server](#run-locally).

### Publish the viewer

In the repository, select **Settings → Pages → Build and deployment → Source →
GitHub Actions**. On pushes to `main` that change `firmware/ui/` or
[`pages.yml`](../../.github/workflows/pages.yml), the viewer is published only
after the [firmware build](../../.github/workflows/firmware.yml) succeeds for
the same commit. To publish manually, select **Actions → Build ESP32-S3 firmware
→ Run workflow** and choose `main`.

The workflow runs the tests, builds with the base path reported by Pages
(`/coffee-pot-ai/` for the default project URL), and publishes only `dist/`.
Local builds still use `/`.

## Raw frame response

The firmware describes its tightly packed, row-major RGB565 bytes with this
private media type (dimensions come from the captured frame):

```http
Content-Type: image/x.rgb565; width=640; height=480; byte-order=big-endian
```

Each pixel is 16 bits: red in bits 15–11, green in bits 10–5, blue in bits 4–0.
`big-endian` sends the high byte first, matching the camera driver's default
RGB565 interpretation. The decoder also supports `little-endian`. Rows have no
padding, and the body must contain exactly `width * height * 2` bytes.

The TypeScript functions `parseRgb565ContentType()` and `rgb565ToRgba()` validate
the metadata and payload and produce opaque RGBA pixels for `ImageData`.
Dimensions must be between 1 and 4096. `decodeCameraFrame()` selects the raw
decoder from the response type and creates the bitmap drawn by the viewer.
The previous `image/rgb565` spelling is accepted with the same required
parameters. Bare raw bytes without metadata and raw YUV422 are not supported.

`image/x.rgb565` is a private agreement between this firmware and UI, not an
IANA-registered format. RFC 6838 section 3.4 permits the unregistered `x.` tree
for private/local use by agreement but discourages it for general deployment.

## Run locally

Use Node.js 22.12 or newer:

```sh
cd firmware/ui
npm ci
npm run dev
```

Open the local URL printed by Vite and select **Start camera**. The address
defaults to `coffee-pot.local` unless you saved another address. An IP address,
optional port, or full HTTP/HTTPS URL also works. Select **Stop** to cancel
acquisition or submit a new address to reconnect. The last displayed frame
remains visible when stopped.

The next request starts immediately after the previous image has been decoded and
drawn. There is no polling interval, intentional delay, or concurrent frame queue.
Responses bypass the browser cache; decoded image resources are released after
each draw. A request or decoding failure stops acquisition and displays an error;
select **Start camera** to retry.

The browser must be able to reach the board. For cross-origin requests the
board must send `Access-Control-Allow-Origin`, already configured in `ryk_main.cpp`.

## Validate and build

```sh
npm test
npm run build
npm run preview
```

Both tests and production builds run strict TypeScript checking first. Run
`npm run typecheck` to check types independently. Tests run through `tsx`.

The production files are written to `dist/`. The app runs independently of the
firmware; this change does not add static-file serving to the ESP32.
