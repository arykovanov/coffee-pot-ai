#pragma once

#include <esp_err.h>


namespace Ryk
{
  class CamOV7670
  {
  public:
    ~CamOV7670();
    esp_err_t Init(void);
    esp_err_t GetJpeg(uint8_t** img, size_t* len);
  };

}
