#pragma once

#include <esp_err.h>
#include <driver/gpio.h>

namespace Ryk
{

  class Led
  {
  public:
    Led(gpio_num_t pin);

    esp_err_t On();
    esp_err_t Off();

    bool Enabled() const;
    gpio_num_t GetPin() const;
    esp_err_t SetPin(gpio_num_t);

  private:
    esp_err_t SetLevel(bool on);

    gpio_num_t Pin;
    bool enabled = false;
  };
}
