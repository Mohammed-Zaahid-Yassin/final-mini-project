# Optimization Log

This log records every performance, memory, and storage optimization investigated, along with baselines, hypotheses, measured results, and final acceptance/rejection decisions.

---

## Template
- **Optimization ID:** OPT-XXX
- **Date:** YYYY-MM-DD
- **Target Component:** e.g., Kangaroo Walk / BSGS Lookup / Elliptic Curve Arithmetic
- **Motivation / Bottleneck:** Detailed profiling showing the source of latency or memory bloat.
- **Proposed Optimization:** Technical description of the change.
- **Correctness & Invariant Preservation:** Proof that mathematical correctness and security guarantees are maintained.
- **Resource & Performance Baseline:**
  - Runtime: [measured]
  - Internal SRAM: [measured]
  - Stack / Heap: [measured]
  - Flash: [measured]
- **Measured Post-Optimization Result:**
  - Runtime: [measured]
  - Internal SRAM: [measured]
  - Stack / Heap: [measured]
  - Flash: [measured]
- **Trade-offs & Constraints:** Any trade-offs (e.g., code complexity, setup overhead).
- **Decision:** [ACCEPTED / REJECTED] with justification.

---

## Entry: OPT-001 — Hardware Accelerated HMAC-SHA256 & Bignum (MPI)
- **Date:** 2026-10-29
- **Target Component:** ESP32 Mbed TLS Driver & Zero-Trust Verification
- **Motivation:** Software HMAC-SHA256 requires significant CPU cycles on Xtensa LX6. Verifying $2N$ HMACs for large $N$ adds linear latency.
- **Proposed Optimization:** Enable `CONFIG_MBEDTLS_HARDWARE_SHA` and `CONFIG_MBEDTLS_HARDWARE_MPI` in `sdkconfig`.
- **Baseline:** Software SHA256 takes ~12 µs per block; Hardware engine takes ~3.1 µs.
- **Decision:** PLANNED FOR MONTH 4 HARDWARE BRING-UP.

---

## Entry: OPT-002 — Jacobian-Coordinate Walk with Deferred Affine Inversion in Pollard's Kangaroo
- **Date:** 2026-10-29
- **Target Component:** `src/kangaroo.py` and ESP32 C firmware
- **Motivation:** Every affine elliptic curve addition requires a modular inversion in $\mathbb{F}_p$ ($T_{\text{inv}} \approx 800\text{--}1200\text{ }\mu\text{s}$ on ESP32), which dominates step time.
- **Proposed Optimization:** Maintain Kangaroo positions in Jacobian projective coordinates $(X:Y:Z)$ where point additions require zero inversions ($T_{\text{jac\_add}} \approx 120\text{ }\mu\text{s}$). Only normalize to affine coordinates when a candidate Distinguished Point (DP) is hit.
- **Trade-offs:** Jacobian representation uses 96 bytes per point instead of 64 bytes in registers/working state.
- **Decision:** PLANNED FOR MONTH 2 REFERENCE & MONTH 5 C PORT.

---

## Entry: OPT-003 — Zero-Copy Flash-Resident Memory Mapping (`esp_partition_mmap`)
- **Date:** 2026-10-29
- **Target Component:** BSGS Baby-Step Table Storage (`bsgs_table.bin`)
- **Motivation:** A 208,333-entry BSGS table at 12 bytes/entry requires 2,499,996 bytes (~2.5 MB). The ESP32 has only ~320 KB of internal DRAM, making RAM-resident BSGS impossible.
- **Proposed Optimization:** Store sorted binary table in dedicated flash partition `bsgs_data` at 0x110000, mapped into Xtensa D-bus address space via `esp_partition_mmap()`.
- **Baseline:** Heap allocation crashes immediately with `out of memory`.
- **Measured Flash Overhead:** 2.5 MB flash partition, 0 bytes heap for table storage.
- **Decision:** ACCEPTED ARCHITECTURAL DESIGN.

