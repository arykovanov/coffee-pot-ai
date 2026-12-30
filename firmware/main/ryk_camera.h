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

    // Keep the image and its camera alive while using this view.
    std::span<const std::uint8_t> GetData() const;
    std::int64_t GetCaptureTimeUs() const { return CaptureTimeUs; }

  private:
    friend class CameraOV7670;
    CapturedImage(void* frame, std::int64_t captureTimeUs)
      : Frame(frame), CaptureTimeUs(captureTimeUs) {}
    CapturedImage(std::span<const std::uint8_t> data, std::int64_t captureTimeUs)
      : BorrowedData(data), CaptureTimeUs(captureTimeUs) {}

    struct ReturnFrame
    {
      void operator()(void* frame) const noexcept;
    };

    std::unique_ptr<void, ReturnFrame> Frame;
    std::span<const std::uint8_t> BorrowedData;
    std::int64_t CaptureTimeUs = 0;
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
    esp_err_t InitQemu();
    CapturedImage GetQemuImage() const;

    CameraConfig Config{};
    std::unique_ptr<std::uint8_t[]> QemuFrame;
  };
}
