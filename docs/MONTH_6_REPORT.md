# Month 6 Report: Complete Crossover Profiling, Wide-Domain Sweeps & Verification Integration

## 1. Milestone Summary
Month 6 consolidates reproducible Python software crossover sweeps, wide plaintext domain evaluations (up to 32-bit intervals), automated CSV-to-HTML/DOCX/PDF reporting pipelines, and the separate **ESP32 Analytical Crossover Model (`not measured`)**.

---

## 2. Measured Python Software Crossover & Scaling (`cross.py` & `sweep.py`)

### 2.1 Fine-Grained Python Crossover (`results/crossover_sweep.csv`, 200 trials/$N$)
- **Decrypt-Each Optimal Region ($N = 1..5$):** Latency scales linearly from **0.237 ms** ($N=1$) to **1.189 ms** ($N=5$), outperforming MMAP BSGS (**1.299–1.317 ms**).
- **Verified Crossover ($N = 6$):** **MMAP BSGS (`1.312 ms`)** becomes faster than **Decrypt-Each (`1.418 ms`)** and maintains its advantage across all $N \ge 6$ (`N = 15`: `1.339 ms` vs `3.598 ms`).

### 2.2 Wide Plaintext Domain Sweep (`results/domain_sweep.csv`, `M = 208,333` Table)
- Using the sorted little-endian `<Q` binary table (`benchmarks/bsgs_table.bin`, `2,499,996` bytes), MMAP BSGS recovered **15/15 (100%)** across all tested domain sizes:
  - `16-bit`: **0.64 ms** (`1` giant step)
  - `20-bit`: **0.88 ms** (`6` giant steps)
  - `24-bit`: **11.12 ms** (`81` giant steps)
  - `28-bit`: **121.47 ms** (`1,289` giant steps)
  - `32-bit`: **2,317.69 ms** (`20,616` giant steps)

### 2.3 Network Framing Capacity Ceiling
- Per `scripts/aggregator_mqtt.py`, the serialized Hop-2 container length is strictly **`208 + ceil(N / 8)` bytes**, fixing the 512-byte application frame limit (excluding MQTT topic strings and transport headers) at **$N = 2,432$ identities**.

---

## 3. Separate ESP32 Analytical Crossover Model (`not measured`)

Without fabricating silicon measurements, [`src/esp32_crossover_model.py`](../src/esp32_crossover_model.py) instruments equally optimized Python P-256 execution counts (`N = 1..20`, Montgomery batch inversion + sorted LUT for Decrypt-Each; cached `(100*N)*G` + `y_parity` for Agg+BSGS) using explicit `ASSUMED` timings from [`src/esp32_model_config.py`](../src/esp32_model_config.py):
- **Baseline Analytical Crossover:** **$N = 7$** (`70.764 ms` vs `72.511 ms`).
- **16-Profile Perturbation Sensitivity (`0.5x`, `2.0x`, `worst_overhead_vs_best_smul`):** Range **$N = 4$ to $>20$** (`4..18` within single-parameter perturbations; `>20` under `worst_overhead_vs_best_smul`).

---

## 4. Automated Test & Publication Status
- Automated `pytest` verification: **87 passed** (`results/logs/pytest_all.log`).
- Deliverables generated strictly from CSV logs: [`Complete_Research_Results_Report.pdf`](../Complete_Research_Results_Report.pdf), [`Complete_Research_Results_Report.docx`](../Complete_Research_Results_Report.docx), and [`results/research_simulation_report.html`](../results/research_simulation_report.html).
