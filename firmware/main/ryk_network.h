#pragma once

#include <esp_err.h>

#include <cstdint>
#include <optional>

namespace Ryk
{
  // Initialize Wifi for realboard and Ethernet for QEMU.
  // Wifi is initialized via provisioning with Bluetooth
  // and Espressif BLE provisioning application:
  //   * https://play.google.com/store/apps/details?id=com.espressif.provble

  esp_err_t StartNetwork(const char* hostname);

  // Times before the first SNTP synchronization have no trusted UTC value.
  std::optional<std::int64_t> ToUnixMilliseconds(std::int64_t uptimeUs);
}
