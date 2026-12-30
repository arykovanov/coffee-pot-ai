#include "ryk_model.h"
#include "ryk_http_server.h"
#include "ryk_network.h"
#include "ryk_passive_buzzer.h"
#include "ryk_camera.h"
#include "ryk_led.h"
#include "Qemu.h"

#include <esp_check.h>
#include <esp_heap_caps.h>
#include <esp_mac.h>
#include <nvs_flash.h>

#include <cinttypes>
#include <cstdio>
#include <iterator>

static const char* TAG = "Ryk";

class NVSHolder
{
public:
  esp_err_t Init()
  {
    return nvs_flash_init();
  }

  ~NVSHolder()
  {
    nvs_flash_deinit();
  }
};

static Ryk::Model model;
static NVSHolder nvs;
Ryk::Led HighlightLED(GPIO_NUM_1);
Ryk::PassiveBuzzer Buzzer(GPIO_NUM_2);
Ryk::CameraOV7670 Camera;

static esp_err_t HelloHandler(Ryk::Request& req)
{
  return req.SendText("Hello");
}

static esp_err_t GetDeviceInfo(Ryk::Request& req)
{
  if (IsInQemu())
    return req.SendJson({{"device_id", "qemu-esp32s3"}});

  std::uint8_t mac[6];
  if (esp_read_mac(mac, ESP_MAC_EFUSE_FACTORY) != ESP_OK)
    return req.SendError(HTTPD_500_INTERNAL_SERVER_ERROR, "Failed to read device ID");

  char id[sizeof("00:00:00:00:00:00")];
  std::snprintf(id, sizeof(id), MACSTR, MAC2STR(mac));
  return req.SendJson({{"device_id", id}});
}

static esp_err_t GetCameraConfig(Ryk::Request& req)
{
  const auto& camera = Camera.GetConfig();
  nlohmann::json config;
  config["sensor"] = camera.Sensor;
  config["width"] = camera.Width;
  config["height"] = camera.Height;
  config["pixel_format"] = camera.PixelFormat;
  config["byte_order"] = camera.ByteOrder;
  return req.SendJson(config);
}

static esp_err_t GetCameraFrame(Ryk::Request& req)
{
  const auto image = Camera.GetImage();
  const auto data = image.GetData();
  if (data.empty())
    return req.SendError(HTTPD_500_INTERNAL_SERVER_ERROR, "Failed to read image");

  const auto& camera = Camera.GetConfig();
  char contentType[112];
  const int length = std::snprintf(contentType, sizeof(contentType),
      "image/x.rgb565; width=%zu; height=%zu; byte-order=%s", camera.Width, camera.Height, camera.ByteOrder);
  if (length < 0 || static_cast<size_t>(length) >= sizeof(contentType))
    return req.SendError(HTTPD_500_INTERNAL_SERVER_ERROR, "Invalid camera metadata");

  char timestamp[21];
  if (const auto capturedAt = Ryk::ToUnixMilliseconds(image.GetCaptureTimeUs()))
  {
    std::snprintf(timestamp, sizeof(timestamp), "%" PRId64, *capturedAt);
    if (req.SetHeader("X-Captured-At-Ms", timestamp) != ESP_OK)
      return req.SendError(HTTPD_500_INTERNAL_SERVER_ERROR, "Failed to set capture time");
  }

  ESP_LOGI(TAG, "Send image to HTTP client");
  return req.SendBinary(contentType, data.data(), data.size());
}

static esp_err_t TurnLedOn(Ryk::Request& req)
{
  esp_err_t err = HighlightLED.On();
  if (err != ESP_OK)
  {
    req.SendError(httpd_err_code_t::HTTPD_500_INTERNAL_SERVER_ERROR, esp_err_to_name(err));
    return ESP_OK;
  }

  return req.SendText("");
}

static esp_err_t TurnLedOff(Ryk::Request& req)
{
  esp_err_t err = HighlightLED.Off();
  if (err != ESP_OK)
  {
    req.SendError(httpd_err_code_t::HTTPD_500_INTERNAL_SERVER_ERROR, esp_err_to_name(err));
    return ESP_OK;
  }
  return req.SendText("");
}

static esp_err_t GetLedConfig(Ryk::Request& req)
{
  nlohmann::json config;
  config["on"] = HighlightLED.Enabled();
  config["pin"] = HighlightLED.GetPin();
  return req.SendJson(config);
}

static esp_err_t SetLedConfig(Ryk::Request& req)
{
  nlohmann::json config;
  esp_err_t err = req.ReceiveJson(config);
  if (err != ESP_OK)
  {
    req.SendError(httpd_err_code_t::HTTPD_400_BAD_REQUEST, "Invalid JSON");
    return ESP_OK;
  }

  auto pinIt = config.find("pin");
  if (pinIt == config.end() || !pinIt->is_number_unsigned())
  {
    req.SendError(httpd_err_code_t::HTTPD_400_BAD_REQUEST, "Invalid Pin");
    return ESP_OK;
  }
  gpio_num_t pin = static_cast<gpio_num_t>(*pinIt);
  if (pin > GPIO_NUM_MAX)
  {
    req.SendError(httpd_err_code_t::HTTPD_400_BAD_REQUEST, "Invalid Pin");
    return ESP_OK;
  }

  auto onIt = config.find("on");
  if (onIt == config.end() || !onIt->is_boolean())
  {
    req.SendError(httpd_err_code_t::HTTPD_400_BAD_REQUEST, "Invalid 'On' field");
    return ESP_OK;
  }
  if (static_cast<bool>(*onIt))
    err = HighlightLED.On();
  else
    err = HighlightLED.Off();

  if (err != ESP_OK)
  {
    req.SendError(httpd_err_code_t::HTTPD_500_INTERNAL_SERVER_ERROR, "Failed to change LED state");
    return ESP_OK;
  }

  req.SendText("");

  return ESP_OK;
}

static esp_err_t SetBuzzerConfig(Ryk::Request& req)
{
  nlohmann::json config;
  esp_err_t err = req.ReceiveJson(config);
  if (err != ESP_OK)
  {
    req.SendError(httpd_err_code_t::HTTPD_400_BAD_REQUEST, "Invalid JSON");
    return ESP_OK;
  }

  auto pinIt = config.find("pin");
  if (pinIt == config.end() || !pinIt->is_number_unsigned())
  {
    req.SendError(httpd_err_code_t::HTTPD_400_BAD_REQUEST, "Invalid Pin");
    return ESP_OK;
  }

  gpio_num_t pin = static_cast<gpio_num_t>(*pinIt);
  if (pin > GPIO_NUM_MAX)
  {
    req.SendError(httpd_err_code_t::HTTPD_400_BAD_REQUEST, "Invalid Pin");
    return ESP_OK;
  }

  Buzzer.SetPin(pin);

  req.SendText( "");

  return ESP_OK;
}

static esp_err_t BuzzerHandler(Ryk::Request& req)
{
  ESP_LOGI(TAG, "BUZZZZZZZZZZZZ");
  Buzzer.PlayMelody();
  req.SendText("");
  return ESP_OK;
}

static esp_err_t PostModelFunc(Ryk::Request& req)
{
  std::string body;
  esp_err_t err = req.ReceiveBody(body, 1024*1024);
  if (err == ESP_ERR_INVALID_SIZE)
  {
    return req.SendError(HTTPD_400_BAD_REQUEST, "Invalid 'Content-Length'");
  }

  ESP_RETURN_ON_ERROR(err, TAG, "%i - Failed to receive body", err);

  err = model.UpdateModel(body.data(), body.size());
  if (err == ESP_ERR_INVALID_ARG)
    return req.SendError(HTTPD_400_BAD_REQUEST, "Invalid input image");
  else if (err != ESP_OK)
    return req.SendError(HTTPD_500_INTERNAL_SERVER_ERROR, "Internal Error");


  return req.SendText("");
}

Ryk::HttpServer Server;

static constexpr Ryk::HttpServer::Route Routes[] = {
  {HTTP_GET, "/", HelloHandler},
  {HTTP_GET, "/device/info", GetDeviceInfo},
  {HTTP_POST, "/buzz", BuzzerHandler},
  {HTTP_POST, "/buzz/config", SetBuzzerConfig},
  {HTTP_GET, "/camera/frame", GetCameraFrame},
  {HTTP_GET, "/camera/config", GetCameraConfig},
  {HTTP_GET, "/led/config", GetLedConfig},
  {HTTP_POST, "/led/config", SetLedConfig},
  {HTTP_POST, "/led/on", TurnLedOn},
  {HTTP_POST, "/led/off", TurnLedOff},
};
static_assert(std::size(Routes) <= Ryk::HttpServer::MaxHandlers);

extern "C"
void app_main(void)
{
  esp_err_t err = ESP_OK;

  err = nvs.Init();
  ESP_RETURN_VOID_ON_ERROR(err, TAG, "%i - Failed to init NVS", err);


  if (const esp_err_t err = HighlightLED.On())
    ESP_LOGE(TAG, "Failed to turn LED on: %s", esp_err_to_name(err));

  // err = model.Init();
  // ESP_RETURN_VOID_ON_ERROR(err, TAG, "Failed to init model");

  ESP_LOGI(TAG, "Initializing camera");
  for (unsigned i = 0; i < 50; ++i)
  {
    err = Camera.Init();
    if (err == ESP_OK)
      break;

    ESP_LOGI(TAG, "Retrying camera init in 1 second...");
    vTaskDelay(pdMS_TO_TICKS(1000));
  }

  ESP_RETURN_VOID_ON_ERROR(err, TAG, "Failed to init camera");


  err = Ryk::StartNetwork("coffee-pot");
  ESP_RETURN_VOID_ON_ERROR(err, TAG, "Failed to start network");

  err = Server.AddCommonHeader("Access-Control-Allow-Origin", "*");
  ESP_RETURN_VOID_ON_ERROR(err, TAG, "Failed to add CORS header");

  err = Server.Start();
  ESP_RETURN_VOID_ON_ERROR(err, TAG, "Failed to start HTTP server");

  if (Server.AddRoutes(Routes) != ESP_OK)
  {
    err = Server.Stop();
    ESP_RETURN_VOID_ON_ERROR(err, TAG, "Failed to stop HTTP server after configuration error");
  }
}
