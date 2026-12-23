# Month 5 Report: Bounded ECDLP Decryption Software Benchmarks & Calibration

## 1. Milestone Summary
Month 5 evaluated the three plaintext recovery pipelines (**Naive Decrypt-Each**, **Memory-Mapped BSGS**, and **Pollard's Kangaroo with Distinguished Points**) across increasing sensor fleet sizes $N$ and wide plaintext bit widths in reproducible Python software, alongside calibrating Kangaroo's step cap from `4 * sqrt(W)` to `8 * ceil(sqrt(W))`.

> **Provenance Clarification:** Previously cited hardware timings (`14.4 ms`, `38.5 ms`, `87.4 ms`, `124 µs`, `TWDT`) lacked raw ESP32 logs and were deleted. Draft ESP-IDF files (`decrypt_each.c`, `flash_bsgs.c`, `kangaroo.c`) now reside in [`future_work/esp32/esp32_decryptor/`](../future_work/esp32/esp32_decryptor/) marked **UNTESTED**.

---

## 2. Empirical Python Benchmark Comparison (`results/software_benchmark.csv`, Commit `39c4fba`)

Measured on Windows 11 (Intel i5-13450HX, Python 3.14.3, `fastecdsa 4.0.0`) with Kangaroo default cap = `8 * ceil(sqrt(W))` loop iterations (`16 * ceil(sqrt(W))` combined jumps):

| Sensor Count ($N$) | Search Width ($W$) | Trials | Decrypt-Each (ms) | MMAP BSGS (ms) | Kangaroo $8\sqrt{W}$ (ms) | BSGS Success | Kangaroo Success |
|---:|---:|---:|---:|---:|---:|:---:|:---:|
| **1** | 1,201 | 30 | **0.240** | 1.309 | 52.134 | 30/30 | 30/30 |
| **2** | 2,401 | 30 | **0.474** | 1.314 | 43.793 | 30/30 | 30/30 |
| **5** | 6,001 | 30 | **1.176** | 1.324 | 108.938 | 30/30 | 30/30 |
| **10** | 12,001 | 30 | 2.372 | **1.326** | 393.161 | 30/30 | 30/30 |
| **50** | 60,001 | 30 | 11.914 | **1.345** | 374.769 | 30/30 | 30/30 |
| **100** | 120,001 | 30 | 23.891 | **1.350** | 179.239 | 30/30 | 30/30 |
| **500** | 600,001 | 30 | 118.352 | **1.569** | 1678.817 | 30/30 | 30/30 |
| **1,000** | 1,200,001 | 10 | 238.049 | **1.803** | 511.566 | 10/10 | 10/10 |
| **2,500** | 3,000,001 | 10 | 597.329 | **2.968** | 541.584 | 10/10 | 10/10 |

- At $N = 1$, **Decrypt-Each** (`0.240 ms` / `0.237 ms` in `cross.py`) is fastest.
- At $N = 2,500$, **MMAP BSGS** achieves a **201.26x speedup** over Decrypt-Each (`2.968 ms` vs `597.329 ms`).
- Increasing Kangaroo's cap from `4*sqrt(W)` to `8*ceil(sqrt(W))` raised real P-256 success rates (`results/kangaroo_cap_comparison.csv`, 100 trials) from **67/100** to **100/100** at $N = 10$, and from **83/100** to **100/100** at $N = 100$.
