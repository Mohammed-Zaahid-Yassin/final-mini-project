# Final Research Report — Software-Only Verification of Bounded ECDLP Recovery for Privacy-Preserving IoT Aggregation

## 1. Research Overview & Strict Provenance Scope

This research evaluates bounded elliptic-curve discrete logarithm (ECDLP) plaintext recovery over **NIST P-256 Lifted ElGamal** under a **Zero-Trust, Hop-Authenticated Aggregation** protocol across **87 automated pytest tests**, deterministic **Known-Answer Test (KAT) vectors**, **240 executed security attack trials (`ATK-01..ATK-12`)**, and reproducible Python software benchmarks (`benchmark_software.py`, `sweep.py`, `cross.py`).

> **Software-Only Truthfulness Audit:** Earlier drafts referenced unlogged ESP32 silicon timings (`14.4074 ms`, `124 µs`, `840 µs`, `N=2` crossover, `374x` speedup, `5,000 ms` TWDT watchdogs) and an erroneous 194-byte Hop-2 offset (`2,544` sensor ceiling). Auditing the repository and git history confirmed zero raw ESP32 logs or compiled binaries exist. All unlogged hardware claims have been deleted, draft C firmware moved to [`future_work/esp32/`](../future_work/esp32/), and hardware latency modeling isolated strictly into [`src/esp32_crossover_model.py`](../src/esp32_crossover_model.py) under the label **`ESP32 analytical model, not measured`**.

---

## 2. Core Protocol Architecture & Explicit Security Boundary

- **Hop-1 Sensor Packet (`scripts/aggregator_mqtt.py`):** Exactly **210 bytes** (`C1[65] + C2[65] + Seq[8] + Epoch[8] + ZT_Tag[32] + Hop1_MAC[32]`), invariant across arbitrary plaintext bit widths (`4-bit` to `32-bit`).
- **Hop-2 Aggregate Frame (`scripts/aggregator_mqtt.py`):** Exactly **`208 + ceil(N/8)` bytes** (`C1_agg[65] + C2_agg[65] + Epoch[8] + N[4] + len(Mask)[2] + Bitmask[ceil(N/8)] + XOR_MAC_agg[32] + Hop2_MAC[32]`). Under a 512-byte application frame budget (excluding MQTT topic strings and MQTT fixed/variable transport headers), the hard binary framing limit is **`2,432` sensor identities**.
- **Explicit Limitation on Zero-Trust XOR Tag (`src/authentication.py`):** Each per-sensor tag $T_i = \operatorname{HMAC}(K_i, \text{sid}_i \parallel \text{epoch})$ authenticates only `(sensor_id, epoch)`. Because $T_i$ **does NOT cover ciphertexts $(C_{1i}, C_{2i})$**, passing XOR-MAC verification detects forged un-submitted sensor identities when the aggregator lacks $K_i$, **but does NOT prove aggregate ciphertext correctness**.
- **Security Enforcement (`results/graph5_protocol_validation.csv`):** All **12** scenarios (`ATK-01`..`ATK-12`, 20 executed trials each = 240 protocol executions) achieved `100.0%` enforcement.

---

## 3. Observed Python Software Benchmark Results (`commit 39c4fba`)

### 3.1 Fine-Grained Crossover (`cross.py` / `results/crossover_sweep.csv`, 200 trials/$N$)
- **Individual Regime ($N = 1..5$):** Naive Decrypt-Each is faster than MMAP BSGS (`N=1`: **0.237 ms** vs **1.299 ms**; `N=5`: **1.189 ms** vs **1.317 ms**).
- **Empirical Python Crossover ($N = 6$):** **MMAP BSGS (1.312 ms)** outperforms **Decrypt-Each (1.418 ms)** and remains faster for every larger $N$ tested (`N=15`: **1.339 ms** vs **3.598 ms**).

### 3.2 Macro Scaling (`benchmark_software.py` / `results/software_benchmark.csv`, Cap = `8*ceil(sqrt(W))`)
- At $N = 1,000$ ($W = 1{,}200{,}001$): Decrypt-Each = **238.049 ms**, MMAP BSGS = **1.803 ms** (`10/10`), Kangaroo = **511.566 ms** (`10/10`).
- At $N = 2,500$ ($W = 3{,}000{,}001$): Decrypt-Each = **597.329 ms**, MMAP BSGS = **2.968 ms** (**201.26x speedup**, `10/10`), Kangaroo = **541.584 ms** (`10/10`).

### 3.3 Precomputed BSGS Table Sort Order & Wide-Domain Sweep (`sweep.py`)
- Verified `benchmarks/bsgs_table.bin` (`208,333` records $\times$ 12 bytes = `2,499,996` bytes) is sorted ascending by little-endian `<Q` (`uint64`) SHA-256 fingerprint (matching `src/bsgs.py:binary_search_packed_table`), **not** raw big-endian byte order.
- Wide-domain sweep (`results/domain_sweep.csv`, `15` trials per tier): `16-bit` **0.64 ms**, `20-bit` **0.88 ms**, `24-bit` **11.12 ms**, `28-bit` **121.47 ms**, `32-bit` **2,317.69 ms** (`15/15` across all five tiers).

### 3.4 Pollard's Kangaroo Default Cap Calibration (`8*ceil(sqrt(W))`)
- Measured across `100` real P-256 curve walks (`results/kangaroo_cap_comparison.csv`):
  - `N = 10` (`W = 12,001`): `4*sqrt(W)` scored **67/100 (67.0%)**; **`8*sqrt(W)`** and `16*sqrt(W)` both scored **100/100 (100.0%)**.
  - `N = 100` (`W = 120,001`): `4*sqrt(W)` scored **83/100 (83.0%)**; **`8*sqrt(W)`** and `16*sqrt(W)` both scored **100/100 (100.0%)**.

---

## 4. Separate Section: ESP32 Analytical Crossover Model (`not measured`)

Implemented in [`src/esp32_crossover_model.py`](../src/esp32_crossover_model.py) using explicit **`ASSUMED`** operation timings from [`src/esp32_model_config.py`](../src/esp32_model_config.py) with equal optimizations assumed on both paths (shared hardware `scalar_mult`, batch inversion + sorted LUT for Decrypt-Each; cached `(100*N)*G` + `y_parity` for Aggregate+BSGS).

- **Baseline Model Crossover ($N = 1..20$):** Smallest $N$ from which Aggregate+BSGS stays faster is **$N = 7$** (`70.764 ms` vs `72.511 ms`).
- **16-Profile Perturbation Sensitivity (`0.5x`, `2.0x`, `worst_overhead_vs_best_smul`):** Range **$N = 4$** (`scalar_mult@2.0x`) to **$>20$** (`worst_overhead_vs_best_smul`), with `N = 4..18` across single-parameter perturbations.

---

## 5. Untested Hardware Future Work & Master Deliverables

- Unbuilt/untested ESP-IDF C firmware and flash partition plans reside in [`future_work/esp32/`](../future_work/esp32/) and remain **untested on silicon**.
- Full tabular and visual records are automatically generated from CSVs into:
  - [`../Complete_Research_Results_Report.pdf`](../Complete_Research_Results_Report.pdf)
  - [`../Complete_Research_Results_Report.docx`](../Complete_Research_Results_Report.docx)
  - [`../results/research_simulation_report.html`](../results/research_simulation_report.html)
