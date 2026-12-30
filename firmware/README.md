# Firmware baseline

Imported from `arm_preparation/esp32`. This is the existing LeNet inference
demo used to establish the build and QEMU baseline; it is not CoffeeNet or the
Coffee Pot Alarm implementation. The original `Ryk` names and demo behaviour
are retained. Host training code and sample datasets are not imported.

## Build and flash

Use ESP-IDF **6.1.1**, targeting ESP32-S3. Managed component versions are pinned
in `main/idf_component.yml` and resolved in `dependencies.lock`. Application
sources compile as C++20. The configuration selects 16 MB flash and 8 MB octal
PSRAM; confirm these settings against the physical module before flashing.

```bash
source /path/to/esp-idf/export.sh
cd firmware
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

The flash target writes `models/lenet_quantized.tflite` into `model_a` as well
as flashing the application. The existing partition table retains `model_a`
and `model_b` for the imported demo.

On physical hardware, the demo uses BLE Wi-Fi provisioning via the managed
`espressif/network_provisioning` component, replacing the SDK 5.x
`wifi_provisioning` API. It retains the original `ARM_PREP` service name and
demonstration provisioning parameters in `main/ryk_network.cpp`. Read the
assigned DHCP address from the serial log. `GET /device/info` reports the
board's factory MAC address as `device_id`. QEMU uses `qemu-esp32s3`.

## Capture time

After the board obtains an IP address, ESP-IDF starts SNTP with `pool.ntp.org`
and resynchronizes hourly. QEMU uses the host at `10.0.2.2` on UDP port 123
so offline tests can use a local NTP server. Capture and HTTP requests can
proceed while the clock synchronizes.

The driver timestamps the start of each frame in microseconds since boot.
The firmware subtracts the frame's age from the synchronized UTC clock and
sends Unix milliseconds in `X-Captured-At-Ms`. Frames captured before the
first synchronization omit the header, including frames still queued at
the time of synchronization.

## Run in QEMU

With ESP-IDF active and Espressif's Xtensa QEMU already installed:

```bash
cd firmware
idf.py qemu monitor
```

ESP-IDF automatically loads the project-local `idf_ext.py`. It selects 8 MB
emulated PSRAM and forwards host `127.0.0.1:8081` to guest HTTP port 80,
checking for occupied HTTP and monitor ports before launching. ESP-IDF reads
the flash size and Octal PSRAM mode from `sdkconfig`; no SDK changes are needed.

Override defaults with `QEMU_RAM_SIZE=16M` or `QEMU_HTTP_PORT=8082` before
the command. Explicit `-m` or `-nic` options in `--qemu-extra-args` take
precedence over their corresponding defaults and environment variables.
The board uses 8 MB Octal PSRAM; other RAM sizes require a compatible model
and firmware configuration. The default SDK size of 32 MB can exhaust flash
mapping space and cause NVS initialisation to fail.

For debugging, run `idf.py qemu --gdb monitor`, then `idf.py gdb` from
`firmware` in another ESP-IDF terminal. The optional `run_qemu.sh` remains
a convenience wrapper that changes directory and invokes the same command.

Once Ethernet has an IP address, `curl --max-time 5 http://127.0.0.1:8081/`
should return `Hello`. In QEMU, the simulated OV7670 returns a 160 × 120
RGB565 colour-bar pattern. The buzzer accepts commands without driving PWM.
Use a physical board to verify camera capture, sound and illumination.

### Test the running firmware

Keep `idf.py qemu monitor` running. Once HTTP is ready, open another terminal
at the repository root and run the REST smoke test with Python 3.10 or newer.

```bash
python3 tests/qemu_rest.py
```

The client connects to `127.0.0.1:8081`. If you changed `QEMU_HTTP_PORT`, set
the same value in both terminals. It calls all ten routes, including the LED
and buzzer controls, then checks `/` again. Every request must return HTTP 200.

To run the full suite against the same instance, use the forwarded address.

```bash
COFFEE_POT_ADDRESS=127.0.0.1:8081 pytest -q
```

Both commands leave QEMU running. Without `COFFEE_POT_ADDRESS`, pytest skips
the device checks. The LED and buzzer smoke test only runs on loopback.

## QEMU startup compatibility

The same image chooses QEMU Ethernet or physical-board Wi-Fi at runtime:

- QEMU uses the OpenCores MAC and SDK 6.1's generic IEEE 802.3 PHY driver
  for the emulated PHY; the old SDK 5.x DP83848 factory is no longer built in.
- `main/Qemu.h` checks Espressif's `QEMU` signature at
  `SYSCON_DATE_REG - 4`. Both startup code and networking use this helper.
- `bootloader_components/qemu_startup` supplies `bootloader_after_init`.
  In QEMU only, it disables SPI1 CS1 before bootloader flash writes, avoiding
  access to the uninitialised octal PSRAM model.
- `main/PatchQemu.cmake` builds local copies of `adc_common.c` and `rtc_clk.c`.
  Only QEMU skips ADC and BBPLL calibration. ESP-IDF 6.1.1 can request the
  BBPLL clock during USB Serial/JTAG startup, before `app_main()`. QEMU 9.2.2
  never sets the calibration completion bit, so the emulated path records the
  requested frequency and returns. Physical hardware runs both calibrations.
  The SDK checkout stays unchanged. CMake stops if a patch no longer matches.

Physical Wi-Fi, board memory, and peripheral operation still require tests
on the real board.

## Import validation (before camera integration)

Validated with ESP-IDF 6.1 and Espressif QEMU 9.2.2
(`esp_develop_9.2.2_20260417`): full build, retained bootloader hook, 8 MB
emulated PSRAM, automatic Ethernet/DHCP, `GET /` returning `Hello`, and
`POST /` with 784 zero-valued pixels returning ten finite outputs. The HTTP
root also responds after inference. The launcher passes `bash -n`.

The project-local defaults were also validated with plain
`idf.py qemu monitor`: a 16 MB flash image, 8 MB Octal PSRAM, successful
NVS initialisation, Ethernet DHCP, and HTTP `200 Hello`. Checks cover
environment/explicit argument precedence, invalid configuration, and occupied
or duplicate host ports. No shell launcher is required.

QEMU logs RTC/MSPI calibration and unsupported multicast-filter messages;
the IPv4 HTTP smoke checks above pass despite these emulator limitations.
Physical-board boot and BLE/Wi-Fi provisioning have not been validated here.
