#pragma once

#include <esp_err.h>

#include <cstddef>
#include <cstdint>
#include <memory>
#include <span>

namespace Ryk
{
  struct CameraConfig
  {
    const char* Sensor;
    std::size_t Width;
    std::size_t Height;
    const char* PixelFormat;
    const char* ByteOrder;
  };

  class CapturedImage
  {
  public:
    CapturedImage() = default;

    // The view is valid only while this image owns the buffer.
    std::span<const std::uint8_t> GetData() const;

  private:
    friend class CameraOV7670;
    explicit CapturedImage(void* frame) : Frame(frame) {}

    struct ReturnFrame
    {
      void operator()(void* frame) const noexcept;
    };

    std::unique_ptr<void, ReturnFrame> Frame;
  };

  class CameraOV7670
  {
  public:
    CameraOV7670() = default;
    ~CameraOV7670();
    CameraOV7670(const CameraOV7670&) = delete;
    CameraOV7670& operator=(const CameraOV7670&) = delete;

    esp_err_t Init();
    const CameraConfig& GetConfig() const { return Config; }
    CapturedImage GetImage();

  private:
    CameraConfig Config{};
  };
}
