# Optimization Log

This log documents architectural and algorithmic optimizations implemented in the **software** codebase and evaluated in the **separate ESP32 analytical model**, strictly distinguishing measured software timings from unmeasured hardware designs (in `future_work/`).

---

## Entry: OPT-001 — Untested Hardware Acceleration Plan (Moved to `future_work/`)
- **Target Component:** Planned ESP32 Mbed TLS `CONFIG_MBEDTLS_HARDWARE_SHA` & `CONFIG_MBEDTLS_HARDWARE_MPI`
- **Status:** **UNTESTED (Future Work).** No hardware SHA/MPI timing log exists in the repository; all previous hardware timing claims (`3.1 µs`, `12.4 µs`, etc.) were removed due to missing raw logs. See `src/esp32_model_config.py` for explicitly `ASSUMED` analytical parameters.

---

## Entry: OPT-002 — Projective Jacobian Addition Plan & Montgomery Batch Inversion
- **Software Implementation (`src/esp32_crossover_model.py`):**
  - On the **Decrypt-Each** path, unmasked points $P_i = C_{2i} - x \cdot C_{1i}$ are computed in Jacobian projective coordinates $(X_i : Y_i : Z_i)$ and converted to affine $X$-coordinates simultaneously using **Montgomery's Batch Inversion** (`montgomery_batch_invert`), reducing $N$ modular inversions to **1 modular inversion** plus $5N - 3$ field multiplications/squarings ($N \ge 1$).
- **Untested Firmware Draft (`future_work/esp32/esp32_decryptor/main/kangaroo.c`):** Retained under `future_work/` as untested C code.

---

## Entry: OPT-003 — Precomputed Memory-Mapped BSGS Table (`benchmarks/bsgs_table.bin`)
- **Target Component:** `scripts/build_flash_table.py`, `src/bsgs.py` (`solve_bsgs_mmap`), `benchmark_software.py`
- **Design:** Precomputes $M = 208,333$ sorted 12-byte `<QI` entries ($2,499,996$ bytes, sorted by little-endian `uint64` SHA-256 X-fingerprint) mapped read-only via `mmap` for $O(\log M)$ binary search in software.
- **Note on Hardware Partitioning:** External ESP32 SPI flash mapping (`esp_partition_mmap` on `bsgs_data`) is moved to `future_work/` and remains **untested on hardware**.

---

## Entry: OPT-004 — Equal Optimizations in ESP32 Analytical Crossover Model (`src/esp32_crossover_model.py`)
- **Basis:** *"ESP32 analytical model, not measured"*. Both paths assume the same hardware-accelerated `scalar_mult` routine and execute real instrumented Python operations over P-256 to count exact primitives (`N = 1..20`):
  1. **Decrypt-Each:** Sorted 1,201-entry X-coordinate lookup table + Montgomery Batch Inversion + Hop-1 HMAC verification.
  2. **Aggregate + BSGS:** Cached `(100 * N) * G` baseline points (eliminating baseline scalar mult) + `y_parity` bit stored in BSGS table (eliminating candidate verification scalar mult) + binary lookup + Hop-2/ZT XOR-MAC verification.
