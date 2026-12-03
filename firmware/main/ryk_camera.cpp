#include "ryk_camera.h"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#ifndef portTICK_RATE_MS
#define portTICK_RATE_MS portTICK_PERIOD_MS
#endif


#include <esp_camera.h>
#include <esp_check.h>

static const char* TAG = "CAMERA";

// Pins arranged in rows.

// First Row
#define CAM_PIN_SIOD 13
#define CAM_PIN_HREF 12
#define CAM_PIN_XCLK 11
#define CAM_PIN_D6 10
#define CAM_PIN_D4 9
#define CAM_PIN_D2 8
#define CAM_PIN_D0 18
#define CAM_PIN_PWDN -1  //power down is not used

// Second Row
#define CAM_PIN_SIOC 17
#define CAM_PIN_VSYNC 16
#define CAM_PIN_PCLK 15
#define CAM_PIN_D7 7
#define CAM_PIN_D5 6
#define CAM_PIN_D3 5
#define CAM_PIN_D1 4
#define CAM_PIN_RESET -1 //software reset will be performed

static camera_config_t camera_config = {
    .pin_pwdn = CAM_PIN_PWDN,
    .pin_reset = CAM_PIN_RESET,
    .pin_xclk = CAM_PIN_XCLK,
    .pin_sccb_sda = CAM_PIN_SIOD,
    .pin_sccb_scl = CAM_PIN_SIOC,

    .pin_d7 = CAM_PIN_D7,
    .pin_d6 = CAM_PIN_D6,
    .pin_d5 = CAM_PIN_D5,
    .pin_d4 = CAM_PIN_D4,
    .pin_d3 = CAM_PIN_D3,
    .pin_d2 = CAM_PIN_D2,
    .pin_d1 = CAM_PIN_D1,
    .pin_d0 = CAM_PIN_D0,
    .pin_vsync = CAM_PIN_VSYNC,
    .pin_href = CAM_PIN_HREF,
    .pin_pclk = CAM_PIN_PCLK,

    //XCLK 20MHz or 10MHz for OV2640 double FPS (Experimental)
    .xclk_freq_hz = 10000000,
    .ledc_timer = LEDC_TIMER_0,
    .ledc_channel = LEDC_CHANNEL_0,

    .pixel_format = PIXFORMAT_RGB565, //YUV422,GRAYSCALE,RGB565,JPEG
    .frame_size = FRAMESIZE_QVGA,    //QQVGA-UXGA, For ESP32, do not use sizes above QVGA when not JPEG. The performance of the ESP32-S series has improved a lot, but JPEG mode always gives better frame rates.

    .jpeg_quality = 12, //0-63, for OV series camera sensors, lower number means higher quality
    .fb_count = 1,       //When jpeg mode is used, if fb_count more than one, the driver will work in continuous mode.
    .fb_location = CAMERA_FB_IN_PSRAM,
    .grab_mode = CAMERA_GRAB_WHEN_EMPTY,
    .jpeg_buffer_size = 0, //Set to a custom size in bytes for JPEG mode, or 0 to use the default size
};

namespace Ryk
{
  CamOV7670::~CamOV7670()
  {
    esp_camera_deinit();
  }

  esp_err_t CamOV7670::Init()
  {
    //initialize the camera
    esp_err_t err = esp_camera_init(&camera_config);
    if (err != ESP_OK)
      ESP_LOGE(TAG, "CamOV7670 Init Failed");

    return err;
  }

  esp_err_t CamOV7670::GetJpeg(uint8_t** jpeg, size_t* jpegLen)
  {
    if (jpeg == nullptr || jpegLen == nullptr)
      return ESP_ERR_INVALID_ARG;

    // ESP_LOGI(TAG, "Taking picture...");
    camera_fb_t *pic = esp_camera_fb_get();
    if (!pic)
    {
      ESP_LOGI(TAG, "Failed to get picture.");
      return ESP_FAIL;
    }

    // ESP_LOGI(TAG, "Converting picture to JPEG...");
    uint8_t* jpegBuf = nullptr;
    size_t jpegBufLen = 0;
    bool converted = frame2jpg(pic, 90, &jpegBuf, &jpegBufLen);

    // ESP_LOGI(TAG, "Return frame for reuse.");
    esp_camera_fb_return(pic);

    if (converted)
    {
      *jpeg = jpegBuf;
      *jpegLen = jpegBufLen;
      return ESP_OK;
    }

    if (jpegBuf != nullptr)
      free(jpegBuf);

    ESP_LOGE(TAG, "Failed to convert picture to JPEG.");
    return ESP_FAIL;

  }
}