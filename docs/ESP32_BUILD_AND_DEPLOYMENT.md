# ESP32 Build and Deployment Guide

This guide provides instructions for configuring, compiling, flashing, and testing the ESP32 sensor and decryptor nodes using ESP-IDF v5.1.

---

## 1. Prerequisites
- **Toolchain:** ESP-IDF v5.1 (`xtensa-esp32-elf-gcc`)
- **Python:** 3.10+ with `esptool.py` and `pyserial`
- **Target Microcontrollers:**
  - Node 1: ESP32 DevKitC / WROOM-32 (Sensor Node with DHT22)
  - Node 2: ESP32 DevKitC / WROOM-32 (Decryptor Node with Flash-BSGS & Kangaroo)

---

## 2. Directory Layout
```text
esp32/
├── partitions.csv               # Custom 4 MB partition table with 2.5 MB bsgs_data
├── common/                      # Shared cryptographic structs, math, and ZT MACs
│   ├── include/
│   │   ├── crypto_types.h       # Point, Ciphertext, and packet structs
│   │   ├── zt_mac.h             # Zero-Trust XOR-MAC evaluation
│   │   └── kangaroo_params.h    # Calibrated Kangaroo parameters
│   └── src/
│       └── zt_mac.c
├── esp32_sensor/                # Sensor Node Firmware
│   ├── CMakeLists.txt
│   ├── sdkconfig.defaults
│   └── main/
│       ├── main.c              # Reading DHT22, Lifted ElGamal encrypt, Hop-1 MAC
│       └── dht22.c
└── esp32_decryptor/             # Decryptor Node Firmware
    ├── CMakeLists.txt
    ├── sdkconfig.defaults
    └── main/
        ├── main.c              # Core-1 crypto task, MQTT client, state machine
        ├── flash_bsgs.c        # Mapped flash table binary search
        ├── kangaroo.c          # Jacobian Pollard's Kangaroo with DPs
        └── decrypt_each.c      # 1,201-entry baseline
```

---

## 3. Configuration & Compilation

### Step 1: Export ESP-IDF Environment
```bash
# Linux / macOS / WSL
. $HOME/esp/esp-idf/export.sh

# Windows PowerShell
& $env:USERPROFILE\esp\esp-idf\export.ps1
```

### Step 2: Build and Flash BSGS Binary Table
Generate `bsgs_table.bin` from Python:
```bash
python scripts/build_flash_table.py --output benchmarks/bsgs_table.bin
```
Flash binary table directly to offset `0x110000`:
```bash
esptool.py --chip esp32 --port COM_DECRYPTOR --baud 921600 write_flash 0x110000 benchmarks/bsgs_table.bin
```

### Step 3: Build & Flash Decryptor Firmware
```bash
cd esp32/esp32_decryptor
idf.py set-target esp32
idf.py build
idf.py -p COM_DECRYPTOR flash monitor
```

### Step 4: Build & Flash Sensor Firmware
```bash
cd esp32/esp32_sensor
idf.py set-target esp32
idf.py build
idf.py -p COM_SENSOR flash monitor
```

---

## 4. Hardware Verification & Serial Logging
Outputs are formatted with epoch headers and machine-readable execution times:
```text
====================================================
Privacy-Preserving IoT Aggregation — Epoch Summary
====================================================
Epoch ID:                  42
Sensors accepted:          8
Duplicate packets:         1
Authentication failures:  0
Aggregation status:        SUCCESS

Recovery algorithm:        Pollard's Kangaroo
Search width:              9,601
Search steps:              [measured]
Recovery latency:          [measured] ms
Peak algorithm memory:     [measured] bytes

Recovered encoded sum:     [measured]
Average temperature:       [measured] °C

Result verification:       PASS
====================================================
```

