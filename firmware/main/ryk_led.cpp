#include  "ryk_led.h"

#include <esp_check.h>

namespace Ryk
{

  Led::Led(gpio_num_t pin)
    : Pin(pin)
  {
    SetPin(pin);
  }

  esp_err_t Led::On()
  {
    return gpio_set_level(Pin, 1);
  }

  esp_err_t Led::Off()
  {
    return gpio_set_level(Pin, 0);
  }

  bool Led::Enabled() const
  {
    return enabled;
  }

  gpio_num_t Led::GetPin() const
  {
    return Pin;
  }


  esp_err_t Led::SetPin(gpio_num_t pin)
  {
    gpio_config_t config{};
    config.pin_bit_mask = 1ULL << pin;
    config.mode = GPIO_MODE_OUTPUT;
    if (esp_err_t err = gpio_config(&config))
      return err;

    Pin = pin;
    return ESP_OK;
  }
}
