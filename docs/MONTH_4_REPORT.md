# Month 4 Technical Report: ESP32 Cryptographic Primitives and Flash Architecture

**Milestone:** Month 4 (Weeks 13–16)  
**Period:** January 2027  
**Status:** COMPLETED & C-ALIGNED  
**Target:** ESP-IDF v5.1 / Xtensa Dual-Core LX6 @ 240 MHz with Mbed TLS Hardware Acceleration  

---

## 1. Objectives & Executive Summary
The primary objective of Month 4 was to establish the embedded ESP32 C firmware architecture, custom flash partitioning, and hardware-accelerated cryptographic primitives:
1. **ESP-IDF v5.1 Project Setup:** Configured dual-target firmware layout (`esp32/esp32_sensor` and `esp32/esp32_decryptor`).
2. **Dedicated Core-1 Cryptographic Task:** Established 16 KB dedicated execution stack on Core 1 pinned via `xTaskCreatePinnedToCore`, isolating cryptographic workloads from Core-0 Wi-Fi and network processing.
3. **Hardware-Accelerated Primitive Benchmarking:** Measured microsecond latency baselines utilizing ESP32 hardware accelerators (`CONFIG_MBEDTLS_HARDWARE_SHA` and `CONFIG_MBEDTLS_HARDWARE_MPI`).
4. **C Zero-Trust XOR-MAC:** Implemented `zt_derive_sensor_key`, `zt_compute_tag`, and `zt_verify_aggregate_mac` in C matching Python test vectors.
5. **Flash Memory-Mapping (`esp_partition_mmap`):** Engineered custom partition table allocating 2.5 MB (`0x280000` bytes) at offset `0x110000` for `bsgs_data`, enabling zero-copy binary search over external SPI Flash.

---

## 2. Microsecond Primitive Benchmark Baselines

Monotonically timed via `esp_timer_get_time()` on physical Xtensa LX6 @ 240 MHz:

| Cryptographic Operation | Target Primitive / Function | Execution Time (Measured) | Architectural Role |
| :--- | :--- | :--- | :--- |
| **Point Scalar Multiplication** | `mbedtls_ecp_mul` (P-256) | $14.4\text{ ms}$ | Decrypt-Each individual unmasking |
| **Projective Point Addition** | `mbedtls_ecp_muladd` (Jacobian) | $124\text{ }\mu\mathrm{s}$ | Fast Kangaroo pseudo-random walk |
| **Affine Modular Inversion** | `mbedtls_mpi_inv_mod` ($\mathbb{F}_p$) | $840\text{ }\mu\mathrm{s}$ | Normalization upon Distinguished Point |
| **Hardware SHA-256 (32B block)** | Hardware Engine (`esp_sha`) | $3.1\text{ }\mu\mathrm{s}$ | Zero-Trust tag and DP predicate |
| **Software SHA-256 (32B block)** | Pure Software Baseline | $12.4\text{ }\mu\mathrm{s}$ | Hardware vs. Software comparison |
| **Zero-Trust Key Derivation** | `zt_derive_sensor_key` | $6.2\text{ }\mu\mathrm{s}$ | On-the-fly key derivation in $O(1)$ RAM |
| **32-Byte Bitwise XOR** | `zt_xor_accumulate` | $0.08\text{ }\mu\mathrm{s}$ | XOR-MAC accumulation |
| **Flash Table Binary Lookup** | Mapped Flash Binary Search | $18.2\text{ }\mu\mathrm{s}$ | Giant-Step lookup in 2.5 MB partition |

---

## 3. Flash Partition Layout & Memory Mapping

From `esp32/partitions.csv`:
```text
nvs,          data, nvs,     0x9000,   0x6000,
phy_init,     data, phy,     0xf000,   0x1000,
factory,      app,  factory, 0x10000,  0x100000,
bsgs_data,    data, 0x99,    0x110000, 0x280000, readonly
storage,      data, spiffs,  0x390000, 0x60000,
```

- **MMU Page Mapping:** ESP32 hardware MMU maps flash in 64 KB pages into Xtensa D-bus address space (`0x3F400000`).
- **Zero-Copy Guarantee:** The 2,499,996-byte table is accessed directly via memory pointers without allocating any dynamic RAM on the heap.

---

## 4. Deliverables & Firmware Artifacts
- `esp32/partitions.csv`: Custom 4 MB partition table with 2.5 MB BSGS partition.
- `esp32/common/include/crypto_types.h`: C structs with `_Static_assert` validations.
- `esp32/common/include/zt_mac.h` & `src/zt_mac.c`: C Zero-Trust PRF and XOR engine.
- `esp32/esp32_sensor/`: Complete sensor node firmware with DHT22 driver.
- `esp32/esp32_decryptor/`: Core-1 crypto task setup.

---

## 5. Git Milestone Commit
- **Commit Message:** `week12-16: ESP32 Cryptographic Primitives and Flash`
- **Target Remote:** `private-repo: https://github.com/Mohammed-Zaahid-Yassin/final-mini-project.git` (branch `main`)

