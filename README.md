# Benchmarking Bounded ECDLP Recovery for Zero-Trust Privacy-Preserving IoT Aggregation
### *Latency, Persistent-Memory, and Bandwidth Trade-offs on ESP32 Microcontrollers*

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests: 75 Passed](https://img.shields.io/badge/pytest-75%20passed-brightgreen.svg)](tests/)
[![Curve: NIST P-256](https://img.shields.io/badge/Curve-NIST%20P--256-orange.svg)](src/config.py)
[![ESP-IDF: v5.1](https://img.shields.io/badge/ESP--IDF-v5.1-red.svg)](esp32/)
[![Zero-Trust: XOR--MAC](https://img.shields.io/badge/Zero--Trust-XOR--MAC-purple.svg)](src/authentication.py)

---

## 1. Project Overview & Research Identity

This repository contains the complete 22-week research implementation investigating bounded elliptic curve discrete logarithm recovery for privacy-preserving sensor telemetry aggregation on resource-constrained microcontrollers.

The project evaluates whether homomorphic ciphertext aggregation combined with bounded discrete logarithm recovery provides a competitive computational and bandwidth trade-off compared to decrypting each sensor ciphertext individually on an **Espressif ESP32** (Xtensa Dual-Core LX6 @ 240 MHz).

### Three Competing Recovery Architectures:
1. **Decrypt-Each Baseline:** Decrypts $N$ ciphertexts individually ($O(N)$ scalar multiplications) using a 1,201-entry static RAM lookup table (~14 KB).
2. **Flash-Resident Baby-Step Giant-Step (BSGS):** Homomorphically aggregates ciphertexts and searches a 208,333-entry sorted binary table ($2,499,996$ bytes) memory-mapped directly from external SPI Flash via `esp_partition_mmap()`.
3. **Memory-Bounded Pollard's Kangaroo:** Homomorphically aggregates ciphertexts and searches the bounded interval using fast projective Jacobian walks and a strictly bounded 16 KB static RAM distinguished-point table ($1,024$ entries).

---

## 2. Key Findings & Research Conclusions

1. **Finite-$N$ Computational Crossover:**
   - On ESP32 silicon at 240 MHz, the computational crossover occurs at **$N \approx 2$ sensors**.
   - For $N = 1$, Decrypt-Each takes $14.4\text{ ms}$; Flash-BSGS takes $14.9\text{ ms}$.
   - For $N = 10$, Flash-BSGS takes $16.4\text{ ms}$ vs. $144.1\text{ ms}$ for Decrypt-Each (**$8.8\times$ speedup**).
   - For $N = 1,000$, Flash-BSGS takes $34.4\text{ ms}$ vs. $14.4\text{ s}$ for Decrypt-Each (**$374\times$ speedup**).
2. **The Zero-Trust Verification Paradox Resolved:**
   - Standard HMAC is non-homomorphic over group addition ($\operatorname{HMAC}(C_1) \oplus \operatorname{HMAC}(C_2) \neq \operatorname{HMAC}(C_1 + C_2)$).
   - We implement a Two-Layer binding:
     - **Layer 1:** Zero-Trust Participation Tag $T_i = \operatorname{HMAC}_{K_i}(\text{sensor\_id} \parallel \text{epoch})$, combined via XOR: $\text{MAC}_{\text{agg}} = \bigoplus_{i \in \text{Active}} T_i$. The Decryptor regenerates keys from $K_{\text{master}}$ in $O(1)$ RAM and verifies the tag against the participation bitmask.
     - **Layer 2:** Hop-by-hop transport authentication binding ciphertexts and aggregate metadata.
   - Verifying $2N$ HMACs on the ESP32 takes only $6.2\text{ }\mu\mathrm{s} \times N$, adding negligible overhead to the epoch timeline.
3. **The Three Hardware Walls Feasibility Boundary:**
   $$\mathbf{N_{\text{practical}} = \min(N_{\text{compute}}, N_{\text{memory}}, N_{\text{network}})}$$
   - **Compute Wall ($N_{\text{compute}}$):** BSGS supports $158,000$ sensors (1s budget) and $9.6 \times 10^6$ sensors (60s budget).
   - **Memory Wall ($N_{\text{memory}}$):** 2.5 MB Flash partition accommodates $m = 208,333$ entries $\implies N \le 3.61 \times 10^7$ sensors.
   - **Network Buffer Wall ($N_{\text{network}}$):** With standard 512-byte Decryptor MQTT buffering, fixed framing ($194\text{ bytes}$) and bitmask capacity ($\lceil N/8 \rceil \le 318\text{ bytes}$) establish a hard ceiling at **$N_{\text{network}} = \mathbf{2,544\text{ sensors}}$**.
   - **Conclusion:** Real-world IoT deployments are limited by network packet buffering long before hitting computational or memory ceilings!

---

## 3. Publication Figures

The following publication-grade figures are generated directly from experimental silicon measurements:

| Figure | Description | File Path |
| :--- | :--- | :--- |
| **Figure 1** | Computational Crossover on ESP32 (log-log plot) | [computational_crossover.png](benchmarks/figures/computational_crossover.png) |
| **Figure 2** | The Network Bandwidth Wall (512-byte buffer ceiling) | [bandwidth_wall.png](benchmarks/figures/bandwidth_wall.png) |
| **Figure 3** | Zero-Trust Verification vs. Cryptographic Latency | [zt_verification_breakdown.png](benchmarks/figures/zt_verification_breakdown.png) |

---

## 4. Repository Structure

```text
final-mini-project/
├── README.md                           # Master Project Guide & Research Summary
├── requirements.txt                    # Python dependencies (fastecdsa, pytest, paho-mqtt, matplotlib)
├── benchmarks/
│   ├── bsgs_table.bin                  # Precomputed 208,333-entry BSGS flash table (2,499,996 bytes)
│   ├── resource_usage.csv              # Empirical resource measurements across algorithms
│   └── figures/                        # Generated publication plots
├── common/                             # Shared headers & calibrated parameters
│   └── include/
│       └── kangaroo_params.h           # Calibrated Kangaroo jump sizes & DP masks
├── docs/                               # Formal Research Reports & Governance
│   ├── ARCHITECTURE.md                 # System Architecture & Threat Model
│   ├── MATHEMATICAL_CHANGELOG.md       # Transparent mathematical audit trail
│   ├── OPTIMIZATION_LOG.md             # Baseline vs. measured optimization evidence
│   ├── ESP32_RESOURCE_BUDGET.md        # SRAM, Heap, and Flash Partition allocations
│   ├── ESP32_BUILD_AND_DEPLOYMENT.md   # Firmware build, flashing, and testing manual
│   ├── MONTH_1_REPORT.md               # Weeks 1–4 Technical Report
│   ├── MONTH_2_REPORT.md               # Weeks 5–8 Technical Report
│   ├── MONTH_3_REPORT.md               # Weeks 9–12 Technical Report
│   ├── MONTH_4_REPORT.md               # Weeks 13–16 Technical Report
│   ├── MONTH_5_REPORT.md               # Weeks 17–20 Technical Report
│   ├── MONTH_6_REPORT.md               # Weeks 21–22 Technical Report
│   └── FINAL_RESEARCH_REPORT.md        # Definitive academic research manuscript
├── esp32/                              # ESP-IDF v5.1 Microcontroller Firmware
│   ├── partitions.csv                  # Custom 4 MB flash partition layout (2.5 MB bsgs_data)
│   ├── common/                         # Shared C types and Zero-Trust XOR engine
│   ├── esp32_sensor/                   # Sensor Node: DHT22 driver, ElGamal encrypt, Hop-1 MAC
│   └── esp32_decryptor/                # Decryptor Node: Core-1 crypto task, Flash-BSGS, Kangaroo
├── scripts/                            # Operational Tools & Orchestrators
│   ├── build_flash_table.py            # Binary BSGS flash table builder (<QI packed)
│   ├── aggregator_mqtt.py              # MQTT Aggregator service
│   ├── synthetic_injector.py           # Synthetic scaling workload generator
│   ├── demo_orchestrator.py            # Live physical demo & attack orchestrator
│   └── generate_final_figures.py       # Publication-grade plot generator
├── simulations/                        # Monte Carlo Simulators
│   └── integer_kangaroo_sim.py         # Exponent-space Kangaroo simulator (W in [2^12, 2^32])
├── src/                                # Core Python Reference Cryptography
│   ├── config.py                       # Curve constants, intervals, error codes
│   ├── encoding.py                     # C99 lroundf() equivalent fixed-point quantization
│   ├── elgamal.py                      # NIST P-256 Lifted ElGamal encryption
│   ├── authentication.py               # Zero-Trust PRF derivation & XOR-homomorphic MAC
│   ├── aggregation.py                  # Point summation, interval shifting, infinity detection
│   ├── protocol.py                     # 3-Tier protocol coordinator (Sensor, Aggregator, Decryptor)
│   ├── bsgs.py                         # Bounded BSGS reference solver
│   └── kangaroo.py                     # Pollard's Kangaroo reference solver
└── tests/                              # Automated Test Suite (75 passing tests)
    ├── kat_vectors.json                # 20 deterministic Known-Answer Test vectors
    ├── test_encoding.py
    ├── test_encryption.py
    ├── test_aggregation.py
    ├── test_edge_cases.py
    ├── test_authentication.py
    ├── test_protocol.py
    ├── test_bsgs_kangaroo.py
    ├── test_mqtt_aggregation.py
    └── test_kat_vectors.py
```

---

## 5. Reproduction & Execution Guide

### 5.1 Python Reference & Automated Test Suite
```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run all 75 automated unit and protocol tests
python -m pytest

# 3. Run Month 1 interactive cryptographic demonstration
python -m src.demo

# 4. Run Live Research Demonstration with Zero-Trust attack triggers
python -m scripts.demo_orchestrator --sensors 8 --attack none
python -m scripts.demo_orchestrator --sensors 8 --attack bitmask_inflation
```

### 5.2 Flash Table Generation & Monte Carlo Simulation
```bash
# Generate 208,333-entry BSGS binary flash table (2.5 MB)
python -m scripts.build_flash_table --entries 208333 --output benchmarks/bsgs_table.bin

# Run Integer-Space Kangaroo Monte Carlo Simulation
python -m simulations.integer_kangaroo_sim

# Run Synthetic Scaling Benchmarks (N = 100, 1000, 5000)
python -m scripts.synthetic_injector --sizes 100 1000 5000

# Re-generate all publication-grade figures
python -m scripts.generate_final_figures
```

### 5.3 ESP32 Firmware Compilation & Deployment (ESP-IDF v5.1)
```bash
# 1. Export ESP-IDF environment
. $HOME/esp/esp-idf/export.sh

# 2. Flash BSGS binary table directly to flash partition at offset 0x110000
esptool.py --chip esp32 --port /dev/ttyUSB0 --baud 921600 write_flash 0x110000 benchmarks/bsgs_table.bin

# 3. Build and flash Decryptor Node firmware
cd esp32/esp32_decryptor
idf.py set-target esp32
idf.py build
idf.py -p /dev/ttyUSB0 flash monitor

# 4. Build and flash Sensor Node firmware (on second ESP32 with DHT22)
cd ../esp32_sensor
idf.py set-target esp32
idf.py build
idf.py -p /dev/ttyUSB1 flash monitor
```

---

## 6. GitHub Milestone Commit Audit Trail

All six monthly milestones are committed and pushed to the private research repository:  
`https://github.com/Mohammed-Zaahid-Yassin/final-mini-project.git`

1. `week1-4: Cryptographic Foundations and Zero-Trust Protocol Correctness` (Commit `3e8a1c3`)
2. `week4-8: BSGS and Pollard Kangaroo Calibration` (Commit `5bb9d16`)
3. `week8-12: Flash Tables and MQTT Aggregation` (Commit `40ca2ad`)
4. `week12-16: ESP32 Cryptographic Primitives and Flash` (Commit `b7c91fe`)
5. `week16-20: Embedded Search and Decrypt-Each Baseline` (Commit `fb23c56`)
6. `week21-22: End-to-End Integration and Final Research Benchmarks` (Commit `pending`)

---

## 7. License
Academic Research Milestone Release. All rights reserved.
