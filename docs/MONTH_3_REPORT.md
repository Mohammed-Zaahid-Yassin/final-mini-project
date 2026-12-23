# Month 3 Report: Binary MMAP Table, Frame Framing Arithmetic & Software Pipeline Scaling

## 1. Milestone Summary
Month 3 built the precomputed binary BSGS lookup table (`benchmarks/bsgs_table.bin`), the binary Hop-1/Hop-2 packet aggregator (`scripts/aggregator_mqtt.py`), and synthetic throughput/payload scaling scripts (`scripts/synthetic_injector.py`):

1. **Precomputed Binary BSGS Table (`scripts/build_flash_table.py`):** Generates `benchmarks/bsgs_table.bin` with $M = 208,333$ packed 12-byte `<QI` records (`2,499,996` bytes $\approx 2.38$ MiB). Entries are sorted strictly ascending by **little-endian `<Q` (`uint64`)** order, verified to match every binary search in `src/bsgs.py` (`solve_bsgs_mmap`) and `benchmark_software.py`.
2. **Packet Serialization Arithmetic (`scripts/aggregator_mqtt.py`):**
   - **Hop-1 Sensor Frame:** Exactly **210 bytes** (`C1[65] + C2[65] + Seq[8] + Epoch[8] + T_i[32] + MAC1[32]`).
   - **Hop-2 Aggregate Frame:** Exactly **`208 + ceil(N / 8)` bytes** (`C1_agg[65] + C2_agg[65] + Epoch[8] + N[4] + BitmaskLen[2] + Bitmask[ceil(N/8)] + MAC_agg[32] + MAC2[32]`).
3. **512-Byte Application Frame Wall:** Under a 512-byte payload budget (excluding MQTT topic strings and MQTT fixed/variable transport headers):
   $$208 + \lceil N / 8 \rceil \le 512 \implies \lceil N / 8 \rceil \le 304 \implies N_{\text{frame\_limit}} = \mathbf{2,432\text{ identities}}$$
   *(Note: Previous drafts erroneously stated 194 bytes fixed overhead / 2,544 sensors; this discrepancy has been corrected throughout `src/config.py`, `aggregator_mqtt.py`, and all reports.)*

---

## 2. Synthetic Pipeline & Serialization Results (`results/synthetic_scaling.csv`, Commit `39c4fba`)

Measured on Windows 11 (Python 3.14.3, `fastecdsa 4.0.0`, deterministic `seed=42`):

| Sensor Count ($N$) | Sensor Encrypt Runtime | Aggregator Runtime | Hop-1 Cumulative Traffic | Bitmask Size ($\lceil N/8 \rceil$) | Fixed Hop-2 Bytes | Hop-2 Total Bytes | $\le 512$ B Budget? |
|---:|---:|---:|---:|---:|---:|---:|:---:|
| **100** | 0.269 s (372 msg/s) | 0.145 s (691 msg/s) | 21,000 B | 13 B | 208 B | **221 B** | Yes (291 B headroom) |
| **1,000** | 2.497 s (400 msg/s) | 1.352 s (739 msg/s) | 210,000 B | 125 B | 208 B | **333 B** | Yes (179 B headroom) |
| **5,000** | 12.643 s (395 msg/s) | 6.860 s (729 msg/s) | 1,050,000 B | 625 B | 208 B | **833 B** | **No (+321 B over)** |

---

## 3. Software Verification
- Integration test suite: `tests/test_mqtt_aggregation.py` (`3` tests verifying 210 B Hop-1 frames, $208 + \lceil N/8 \rceil$ Hop-2 serialization, and MMAP `<Q` sorted lookup).
- Total passing suite across repository: **87 passed** (`results/logs/pytest_all.log`).
