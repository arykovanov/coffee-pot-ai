#pragma once

#include <esp_err.h>

namespace Ryk
{
  // Initialize Wifi for realboard and Ethernet for QEMU.
  // Wifi is initialized via provisioning with Bluetooth
  // and Espressif BLE provisioning application:
  //   * https://play.google.com/store/apps/details?id=com.espressif.provble

  esp_err_t StartNetwork(const char* hostname);
}
