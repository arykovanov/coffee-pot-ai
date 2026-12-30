# coffee-pot-ai

Coffee pot Computer Vision alarm

## OV7076 camera module.

This camera model can produce RGB565 and YUV422 image formats.
I'll research which of two methods potentially requre less resources for inference and can lead to a smaller models.
Here is the research that can be usefull in training with YUV422 format: `https://openaccess.thecvf.com/content_CVPRW_2020/papers/w26/Hickey_Hierarchical_Color_Learning_in_Convolutional_Neural_Networks_CVPRW_2020_paper.pdf`

In the follwing picture you can see wiring of camera:

![Alt text describing the image](doc/esp32-s3-wrrom-1-ov7670.drawio.svg)

## LED illumination board

Eight white 5 mm LEDs illuminate the coffee so the camera can capture the foam
and the rim of the cezve. The LEDs face the pot in two rows of four. Position
the board to one side and aim the light across the surface to reduce glare.

Each LED has its own 330 Ω resistor on the regulated 5 V supply. A 2N3904 NPN
transistor switches all eight LEDs together. The ESP32-S3 drives its base
through a separate 330 Ω resistor. A 10 kΩ pull-down keeps the LEDs off when
the control input is floating.

The [circuit diagram and perfboard layout](doc/Cezve-light.pdf) show a
16 × 20 grid of isolated pads at 2.54 mm pitch. The coordinates below refer
to the rear view on page 2.

| Lead | Rear pad (column, row) | Connection |
| --- | --- | --- |
| `+` | (1, 19) | Regulated 5 V supply |
| `S` | (4, 19) | ESP32-S3 GPIO 1 (3.3 V, high turns the LEDs on) |
| `−` | (6, 20) | Common ground for the ESP32-S3 and the 5 V supply |

The firmware turns the LEDs on at startup. Use the **LED** switch in the
camera viewer to turn them on or off during capture.

## Read the device ID and camera configuration

```sh
curl http://coffee-pot.local/device/info
curl http://coffee-pot.local/camera/config
```

`GET /device/info` returns `device_id` as a string. The ESP32-S3 uses its
factory MAC address, which stays the same across reboots. QEMU returns
`{"device_id":"qemu-esp32s3"}` for simulated captures.

`GET /camera/config` reports the detected sensor and active image layout
without capturing a frame. A 640 × 480 camera returns the following JSON.

```json
{
  "sensor": "OV7670",
  "width": 640,
  "height": 480,
  "pixel_format": "RGB565",
  "byte_order": "big-endian"
}
```

To check the reported layout against a real frame, run
`COFFEE_POT_ADDRESS=coffee-pot.local python3 -m pytest tests/test_camera_config.py`.

## Collect raw camera images

Run from the repository root with Python 3.10 or newer. No extra packages are required.

```sh
python3 scripts/collect_images.py ~/coffee-data --lighting night
python3 scripts/collect_images.py 192.168.0.100 ~/coffee-data --lighting day --count 100
```

Run the script once per brew. The address defaults to `coffee-pot.local`.
Each run creates a new folder under the supplied directory. The session ID
is the UTC start time to the second, for example `~/coffee-data/20261227T120000Z/`.
If the folder already exists, the script waits one second and retries once.

`session.json` records the session ID, `device_id`, optional `--lighting`
description and the full `/camera/config` response under `camera`. The collector
requires a valid camera configuration and checks each frame against it before
saving. The `led_on_at_start` field records the last successful GPIO setting
reported by `GET /led/config` at startup. Later LED changes are not tracked.
If the device ID or LED state is unavailable, the collector warns and records
`null` for that field.

The `files` array in `session.json` lists the saved frames in capture order.
Each entry contains a relative filename, the SHA-256 digest of the raw bytes
and a single UTC capture timestamp with millisecond precision.

```json
{
  "filename": "20261230T065341.407465Z_160x120_rgb565_big-endian.raw",
  "sha256": "564561a062e6b530f66868885826464fff8d80b655dbd28de8f6aff854a8f383",
  "captured_at_utc": "2026-12-30T06:53:41.283Z"
}
```

The ESP32-S3 synchronizes its clock over SNTP in the background. For frames
captured after the first synchronization, `GET /camera/frame` sends the camera's
capture start time in the `X-Captured-At-Ms` header as Unix milliseconds.
Recording continues without the header, including on older firmware. In that
case `captured_at_utc` is `null`.

The script requests one frame at a time from `GET /camera/frame`. Press Ctrl+C
to stop or use `--count` for a fixed number of images. The collector updates
`session.json` every 32 frames and on exit. The final update records the
end time, frame count, status (`completed`, `stopped` or `failed`) and any
capture error. If the process ends abruptly, the status can remain
`recording` and the newest raw files may be missing from the list.

Each `.raw` file contains the original RGB565 bytes without a header.
The filename records the host's UTC receive time, dimensions and byte order,
for example `20261227T120000.123456Z_640x480_rgb565_big-endian.raw`.
At 640 × 480 each frame takes 614,400 bytes. Capture stops on a failed
request or an invalid frame and leaves previous images in place.
