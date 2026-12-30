#include "ryk_camera.h"

#include <esp_timer.h>

#include <iterator>
#include <new>

namespace Ryk
{
  namespace
  {
    constexpr CameraConfig QemuConfig{"OV7670", 160, 120, "RGB565", "big-endian"};
    constexpr std::size_t FrameBytes = QemuConfig.Width * QemuConfig.Height * 2;
  }

  esp_err_t CameraOV7670::InitQemu()
  {
    if (QemuFrame)
      return ESP_OK;

    QemuFrame.reset(new (std::nothrow) std::uint8_t[FrameBytes]);
    if (!QemuFrame)
      return ESP_ERR_NO_MEM;

    constexpr std::uint16_t colours[] = {0xffff, 0xffe0, 0x07ff, 0x07e0, 0xf81f, 0xf800, 0x001f, 0x0000};
    for (std::size_t i = 0; i < QemuConfig.Width * QemuConfig.Height; ++i)
    {
      const auto pixel = colours[(i % QemuConfig.Width) * std::size(colours) / QemuConfig.Width];
      QemuFrame[2 * i] = pixel >> 8;
      QemuFrame[2 * i + 1] = pixel & 0xff;
    }
    Config = QemuConfig;
    return ESP_OK;
  }

  CapturedImage CameraOV7670::GetQemuImage() const
  {
    return CapturedImage({QemuFrame.get(), FrameBytes}, esp_timer_get_time());
  }
}
