#pragma once

#include <esp_err.h>
#include <esp_camera.h>

#include <atomic>
#include <vector>

namespace Ryk
{

  class CapturedImage
  {
  public:
    CapturedImage() = default;
    CapturedImage(CapturedImage&&) = default;
    CapturedImage& operator=(CapturedImage&&) = default;

    ~CapturedImage();

    const camera_fb_t* GetData() const;

  private:
    CapturedImage(camera_fb_t* data);
    CapturedImage(const CapturedImage&) = delete;
    CapturedImage& operator=(const CapturedImage&) = delete;

    friend class CamOV7670;

  private:
    camera_fb_t* Data = nullptr;
  };

  class CamOV7670
  {
  public:
    ~CamOV7670();
    esp_err_t Init(void);

    CapturedImage GetImage();
  };
}
