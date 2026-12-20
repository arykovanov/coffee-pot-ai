# ESP32 camera viewer

A single-page React application written entirely in TypeScript for the board's
`GET /camera/frame` endpoint. Application and test sources use `.ts`/`.tsx`;
JavaScript source files are not allowed.
The viewer supports the firmware's raw RGB565 response and browser-decodable
images such as JPEG. RGB565 is expanded to RGBA in the browser; no JPEG encoding
is required on the ESP32.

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

Open the local URL printed by Vite, enter the ESP32 IP address, and select
**Start camera**. A hostname, optional port, or full HTTP/HTTPS address also works.
The address is remembered locally. Select **Stop** to cancel acquisition or submit
a new address to reconnect. The last displayed frame remains visible when stopped.

The next request starts immediately after the previous image has been decoded and
drawn. There is no polling interval, intentional delay, or concurrent frame queue.
Responses bypass the browser cache; decoded image resources are released after
each draw. A request or decoding failure stops acquisition and displays an error;
select **Start camera** to retry.

The UI and board must be reachable from the same browser. When served from a
different origin, the board must send `Access-Control-Allow-Origin` (already
configured in `ryk_main.cpp`). Use the local HTTP dev URL for an HTTP board;
an HTTPS page may block HTTP camera requests. Browser local-network permission
may also need to be granted.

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
