# Future Work: Untested ESP32 Hardware Prototypes

> [!WARNING]
> **UNTESTED HARDWARE ARTIFACTS — DO NOT REPORT AS MEASURED OR EXECUTED RESULTS**
>
> This directory contains draft ESP-IDF C firmware, partition definitions, and architectural planning documents prepared for future embedded prototyping. None of the code in `future_work/esp32/` or `future_work/common/` has been compiled with ESP-IDF, flashed to an ESP32, or executed on physical hardware or an emulator. Zero hardware timing, RAM, flash, or watchdog measurements exist.

## Contents

- `esp32/partitions.csv`: Draft 4 MB SPI flash layout reserving 2.5 MB (`0x280000`) for `bsgs_data`. **Untested.**
- `esp32/common/`: Draft C structs (`crypto_types.h`) and HMAC-SHA256 Zero-Trust XOR-MAC engine (`zt_mac.c`). **Untested.**
- `esp32/esp32_sensor/`: Draft sensor firmware (DHT22 reading, P-256 ElGamal encryption). **Untested.**
- `esp32/esp32_decryptor/`: Draft decryptor firmware (`decrypt_each.c`, `flash_bsgs.c`, `kangaroo.c`, `main.c`). **Untested.**
  - Note on draft `flash_bsgs.c`: loops `i <= m` instead of `ceil(search_width / m)` when `search_width > m^2`; must be corrected before any future hardware build.
  - Note on draft `kangaroo.c`: uses `step_cap = 8 * sqrt_w`, aligned with the updated Python reference default (`8 * ceil(sqrt(W))`), but remains **untested on hardware**.
- `common/include/kangaroo_params.h`: C header exported from `simulations/integer_kangaroo_sim.py`. Values come purely from Python integer-space simulation, **not ESP32 hardware tests**.
- `docs/ESP32_BUILD_AND_DEPLOYMENT.md`: Draft ESP-IDF build instructions. **Untested.**
- `docs/ESP32_RESOURCE_BUDGET.md`: Architectural memory layout plan and theoretical capacity equations. Not measured on hardware.

For ESP32 performance analysis in the current software-only phase, see the separate **ESP32 Analytical Model** (`src/esp32_crossover_model.py` and `src/esp32_model_config.py`), whose outputs are strictly labelled **"ESP32 analytical model, not measured"**.
