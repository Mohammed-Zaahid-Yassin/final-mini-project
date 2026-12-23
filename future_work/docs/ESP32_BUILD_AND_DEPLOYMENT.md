# ESP32 Build and Deployment Guide (Future Work — Untested)

> [!WARNING]
> **UNTESTED DRAFT GUIDE.** The C source files in `future_work/esp32/` have not been built, flashed, or executed on ESP32 hardware. Treat this file solely as future-work scaffolding.

## Planned Directory Layout (`future_work/`)
- `future_work/esp32/partitions.csv`: Custom 4 MB partition table with `bsgs_data` (`0x280000` at `0x110000`).
- `future_work/esp32/common/`: Shared C types (`crypto_types.h`) and Zero-Trust XOR-MAC (`zt_mac.c`).
- `future_work/esp32/esp32_sensor/`: Draft sensor node firmware.
- `future_work/esp32/esp32_decryptor/`: Draft decryptor firmware (`decrypt_each.c`, `flash_bsgs.c`, `kangaroo.c`, `main.c`).
- `future_work/common/include/kangaroo_params.h`: Parameter table exported from Python integer-space simulation.

## Planned ESP-IDF Steps (Not Yet Executed)
1. Generate `benchmarks/bsgs_table.bin` in Python (`python -m scripts.build_flash_table --entries 208333 --output benchmarks/bsgs_table.bin`).
2. Flash `benchmarks/bsgs_table.bin` to `0x110000` using `esptool.py`.
3. Update `future_work/esp32/esp32_decryptor/main/flash_bsgs.c` (`i < ceil(W/m)` loop fix) and `kangaroo.c` (`8 * sqrt(W)` step cap) before compilation.
4. Build and flash `esp32_decryptor` and `esp32_sensor` with ESP-IDF v5.1 and capture raw serial logs for verification.
