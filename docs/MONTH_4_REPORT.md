# Month 4 Report: Architecture & Draft C Port (Untested Future Work)

## 1. Milestone Summary
Month 4 translated the core cryptographic primitives (`P-256` Lifted ElGamal helpers, binary protocol packet definitions, and HMAC Zero-Trust participation tag routines) into draft ESP-IDF v5.1 C modules and partition definitions.

> **Software-Only Audit Status:** Neither physical ESP32 silicon hardware execution nor an ESP-IDF emulator benchmark was executed in this repository. All C files and partition plans from Month 4 have been relocated under [`future_work/esp32/`](../future_work/esp32/) and [`future_work/docs/`](../future_work/docs/) and are classified strictly as **UNTESTED FUTURE WORK**. All unlogged per-primitive millisecond/microsecond claims previously listed in earlier drafts (`14.4 ms`, `124 µs`, `840 µs`, heap watermarks) were deleted due to zero raw hardware logs.

---

## 2. Draft Hardware Artifacts Relocated (`future_work/esp32/`)

- `future_work/esp32/partitions.csv`: Draft 4 MB SPI flash layout reserving 2.5 MB (`0x280000`) for `bsgs_data` (**untested**).
- `future_work/esp32/common/include/crypto_types.h`: Draft packed struct definitions setting `MAX_SENSORS_SUPPORTED = 2432` to align with the `208 + ceil(N/8)` Hop-2 frame limit under a 512-byte application frame budget (excluding MQTT transport headers).
- `future_work/esp32/common/src/zt_mac.c`: Draft C implementation of per-sensor HKDF/HMAC and XOR participation tag accumulation (**untested**).
- `future_work/esp32/esp32_sensor/`: Draft sensor node firmware (**untested**).
- `future_work/esp32/esp32_decryptor/`: Draft decryptor firmware (**untested**; note `flash_bsgs.c` loops `i <= m` instead of `ceil(W/m)` when `W > m^2` and must be corrected prior to any future hardware build).

---

## 3. Separate Analytical Modeling Path

In place of unmeasured firmware claims, ESP32 timing behavior is evaluated analytically using real P-256 operation counts instrumented in [`src/esp32_crossover_model.py`](../src/esp32_crossover_model.py) combined with explicitly `ASSUMED` primitive costs in [`src/esp32_model_config.py`](../src/esp32_model_config.py) (**"ESP32 analytical model, not measured"**).
