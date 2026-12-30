#include "ryk_camera.h"
#include "Qemu.h"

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

static const camera_config_t camera_config = {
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
    .frame_size = FRAMESIZE_VGA,    //QQVGA-UXGA, For ESP32, do not use sizes above QVGA when not JPEG. The performance of the ESP32-S series has improved a lot, but JPEG mode always gives better frame rates.

    .jpeg_quality = 12, //0-63, for OV series camera sensors, lower number means higher quality
    .fb_count = 2,       //When jpeg mode is used, if fb_count more than one, the driver will work in continuous mode.
    .fb_location = CAMERA_FB_IN_PSRAM,
    .grab_mode = CAMERA_GRAB_WHEN_EMPTY,
    .sccb_i2c_port = 0,
    .jpeg_buffer_size = 0, //Set to a custom size in bytes for JPEG mode, or 0 to use the default size
};

static esp_err_t ReadCameraConfig(Ryk::CameraConfig& config)
{
  sensor_t* sensor = esp_camera_sensor_get();
  const auto* info = sensor ? esp_camera_sensor_get_info(&sensor->id) : nullptr;
  if (!info)
    return ESP_ERR_INVALID_STATE;

  // The driver can clamp the requested size to the sensor's maximum.
  const auto size = sensor->status.framesize;
  if (size != FRAMESIZE_QQVGA && size != FRAMESIZE_QVGA && size != FRAMESIZE_VGA)
    return ESP_ERR_NOT_SUPPORTED;
  if (sensor->pixformat != PIXFORMAT_RGB565)
    return ESP_ERR_NOT_SUPPORTED;

  config = {
      .Sensor = info->name,
      .Width = resolution[size].width,
      .Height = resolution[size].height,
      .PixelFormat = "RGB565",
      .ByteOrder = "big-endian",
  };
  return ESP_OK;
}

namespace Ryk
{
  void CapturedImage::ReturnFrame::operator()(void* frame) const noexcept
  {
    esp_camera_fb_return(static_cast<camera_fb_t*>(frame));
  }

  std::span<const std::uint8_t> CapturedImage::GetData() const
  {
    const auto* frame = static_cast<const camera_fb_t*>(Frame.get());
    if (!frame)
      return BorrowedData;
    return {frame->buf, frame->len};
  }

  CameraOV7670::~CameraOV7670()
  {
    if (Config.Sensor && !QemuFrame)
      esp_camera_deinit();
  }

  esp_err_t CameraOV7670::Init()
  {
    if (IsInQemu())
      return InitQemu();

    ESP_RETURN_ON_ERROR(esp_camera_init(&camera_config), TAG, "Failed to initialize camera");
    const esp_err_t err = ReadCameraConfig(Config);
    if (err != ESP_OK)
    {
      ESP_LOGE(TAG, "Invalid camera configuration: %s", esp_err_to_name(err));
      esp_camera_deinit();
    }
    return err;
  }

  CapturedImage CameraOV7670::GetImage()
  {
    if (QemuFrame)
      return GetQemuImage();

    if (!Config.Sensor)
      return {};

    camera_fb_t* pic = esp_camera_fb_get();
    if (!pic)
      return {};

    CapturedImage image(pic, pic->timestamp.tv_sec * 1'000'000LL + pic->timestamp.tv_usec);
    if (!pic->buf || pic->format != PIXFORMAT_RGB565 || pic->width != Config.Width ||
        pic->height != Config.Height || pic->len != Config.Width * Config.Height * 2)
    {
      ESP_LOGE(TAG, "Frame does not match the active camera configuration");
      return {};
    }
    return image;
  }
}
