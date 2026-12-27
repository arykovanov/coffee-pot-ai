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

## Collect raw camera images

Run from the repository root with Python 3.10 or newer. No extra packages are required.

```sh
python3 scripts/collect_images.py 192.168.0.100 ~/coffee-data/session-01
```

The script creates the folder and requests one frame at a time from
`GET /camera/frame`. Press Ctrl+C to stop or add `--count 100` for a fixed
number of images. Use a separate folder for each brewing session.

Each `.raw` file contains the original RGB565 bytes without a header.
The filename records the host's UTC receive time, dimensions and byte order,
for example `20261227T120000.123456Z_640x480_rgb565_big-endian.raw`.
At 640 × 480 each frame takes 614,400 bytes. Capture stops on a failed
request or an invalid frame and leaves previous images in place.
