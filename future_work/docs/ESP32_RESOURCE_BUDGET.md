# ESP32 Resource Budget Plan (Future Work — Untested)

> [!WARNING]
> **UNTESTED HARDWARE PLAN — NO PHYSICAL ESP32 MEASUREMENTS EXIST.**
> This document records theoretical hardware budget calculations and planned ESP-IDF allocations for future embedded work. No RAM, stack, heap, flash, watchdog, or latency values in this document have been measured on hardware.

---

## 1. Target Hardware Specification (Planned Future Target)
- **SoC:** Espressif ESP32 (Xtensa Dual-Core 32-bit LX6, 240 MHz)
- **Datasheet Physical SRAM:** 520 KB
- **External SPI Flash:** 4 MB (configured in `future_work/esp32/partitions.csv`)

---

## 2. Draft Flash Partition Layout (`future_work/esp32/partitions.csv`, Untested)

| Name | Type | SubType | Offset | Size | Flags | Intended Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `nvs` | data | nvs | `0x009000` | `0x006000` (24 KB) | | Non-Volatile Storage |
| `phy_init` | data | phy | `0x00f000` | `0x001000` (4 KB) | | Radio calibration parameters |
| `factory` | app | factory | `0x010000` | `0x100000` (1 MB) | | Application firmware |
| `bsgs_data` | data | `0x99` | `0x110000` | `0x280000` (2.5 MiB) | `readonly` | Precomputed BSGS table (`benchmarks/bsgs_table.bin`: 208,333 × 12 B = 2,499,996 bytes) |
| `storage` | data | spiffs | `0x390000` | `0x060000` (384 KB) | | Local logs and scratch storage |

---

## 3. Theoretical Storage & Frame Arithmetic (Untested on Hardware)

### 3.1 Precomputed BSGS Table Storage (Arithmetic)
- At 12 bytes per entry (8-byte truncated SHA-256 fingerprint + 4-byte `scalar_idx`), storing $m = 208,333$ entries requires $208,333 \times 12 = 2,499,996$ bytes, fitting inside the planned `0x280000` (2,621,440-byte) partition.
- This is binary file arithmetic (`benchmarks/bsgs_table.bin`); memory-mapping speed and cache misses on ESP32 hardware have **not** been tested.

### 3.2 Kangaroo Trap Table Size (Arithmetic)
- Draft C struct `dp_record_t` is 16 bytes with `_Static_assert(sizeof(dp_record_t) == 16)` in `crypto_types.h`.
- `DP_TABLE_CAPACITY = 1024` records occupies $1024 \times 16 = 16,384$ bytes (16 KB) of static BSS/DRAM if compiled. Untested on hardware.

### 3.3 Aggregate Frame Size Arithmetic (Matching `scripts/aggregator_mqtt.py`)
- Fixed Hop-2 frame components implemented in `scripts/aggregator_mqtt.py`:
  - $C_{1,\text{agg}}$ (65 B) + $C_{2,\text{agg}}$ (65 B) + Epoch (8 B) + $N$ (4 B) + `len_bitmask` (2 B) + $\text{MAC}_{\text{agg}}$ (32 B) + $\text{MAC}_{\text{hop2}}$ (32 B) = **208 fixed bytes**.
- With dynamic participation bitmask $\lceil N / 8 \rceil$ bytes, total frame length is:
  $$B_{\text{hop2}}(N) = 208 + \lceil N / 8 \rceil \text{ bytes}$$
- Under a nominal 512-byte application payload limit (excluding MQTT topic and fixed/variable MQTT headers):
  $$208 + \lceil N / 8 \rceil \le 512 \implies \lceil N / 8 \rceil \le 304 \implies N \le 2,432 \text{ sensor identities}$$
- This is arithmetic on the implemented packet format, **not** an ESP32 network test.

### 3.4 Analytical ESP32 Crossover Model
- Previously reported ESP32 latencies (`14.4 ms`, `124 µs`, `840 µs`, `3.1 µs`, etc.) had **no raw execution logs** and have been **deleted**.
- A transparent, config-driven **"ESP32 analytical model, not measured"** is now provided separately in `src/esp32_model_config.py` and `src/esp32_crossover_model.py`.
