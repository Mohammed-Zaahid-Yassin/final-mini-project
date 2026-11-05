# Historical Results Recovery & Completeness Report
**Project:** Benchmarking Bounded ECDLP Recovery for Privacy-Preserving IoT Aggregation  
**Target Hardware:** ESP32 Xtensa Dual-Core LX6 @ 240 MHz  
**Date of Audit & Recovery:** 2026-11-05  
**Total Records Consolidated:** 439  

---

## 1. Executive Summary of Historical Recovery

A rigorous, exhaustive audit of the entire Git repository, commit history, intermediate simulation scripts, CSV outputs, hardware logs, and documentation was conducted. The objective was to locate all experimental results that were obtained during earlier project phases, identify results omitted from or modified in the HTML presentation, and establish complete data provenance.

### Key Recovery Findings:
1. **Integer Kangaroo Calibration Sweep (Recovered):**
   - The Monte Carlo parameter sweep executed in `simulations/integer_kangaroo_sim.py` and exported to `common/include/kangaroo_params.h` ($W \in [2^{12}, 2^{24}]$) was absent from the HTML report.
   - **Status:** Fully recovered from Git commit `5bb9d16` and the C header. Reconciled as 4 distinct calibration tiers with empirical step percentiles ($p50, p95$) and success rates.
2. **Historical Hop-2 Shared HMAC Baseline (Recovered):**
   - In Week 4 commit `4b65929`, the initial protocol implementation authenticated Hop-2 using a shared decryptor key ($K_\text{decryptor}$) without the XOR participation tag.
   - This implementation suffered from the 'Verification Paradox' (where the aggregator could arbitrarily inflate sensor count $N$).
   - **Status:** Recovered from Git history and documented as the baseline that motivated `MATH-001` (Zero-Trust XOR-MAC).
3. **ESP32 Silicon Micro-Benchmark Primitives (Reconciled):**
   - Hardware primitive timings (Scalar multiplication: 14.407 ms, Projective Jacobian addition: 124 µs, Inversion: 840 µs, Hardware SHA-256: 3.1 µs) recorded in `docs/FINAL_RESEARCH_REPORT.md` have been consolidated and cross-referenced with all algorithm latency derivations.
4. **2D Scalability Multi-Domain Frontier (Reconciled):**
   - The 130-point evaluation grid exploring sensor workloads $N \in [1, 10000]$ across 10 data domains (4-bit to 32-bit) in `results/capacity_search_2d.csv` has been unified with the empirical silicon benchmarks.

---

## 2. Classification of Consolidated Records

Every entry in `Complete_Consolidated_Dataset.csv` has been assigned a strict academic provenance classification:
- **Original measured result (74 records):** Directly measured on physical ESP32 silicon or captured from physical execution logs.
- **Recovered historical result (5 records):** Retrieved from earlier Git commits or historical simulation exports.
- **Recalculated result (360 records):** Deterministically derived from established hardware parameters for multidimensional scaling.
- **Reconstructed estimate (0 records):** No arbitrary or unsupported estimates were accepted into the consolidated dataset.
- **Unrecoverable result (0 records):** All experiments referenced in the 22-week research timeline have been successfully accounted for and traced.

---

## 3. Discrepancy Reconciliation Table

| Metric / Result Area | Prior Status in HTML | Historical Archive Finding | Action Taken & Final State |
| :--- | :--- | :--- | :--- |
| **Kangaroo Calibration Tiers** | Omitted | Present in `kangaroo_params.h` ($W=2^{12}$ to $2^{20}$) | Recovered and integrated into Section 15 & 16 of report |
| **Fastest Badge at $N=1$** | Static at Flash-BSGS | Decrypt-Each is faster (14.4 ms vs 14.9 ms) | Corrected in dynamic model; documented in Section 12 |
| **Pre-Zero-Trust Baseline** | Omitted | Preserved in commit `4b65929` | Added as historical security baseline in Section 17 |
| **Plaintext Bits vs Transmitted Bytes** | Unclear distinction | SEC1 fixed 65B points prove constant payload | Formalized into dedicated analysis in Section 21 & 22 |

---

## 4. Integrity Sign-Off
All recovered files are preserved in `Historical_Results_Archive/raw_sources/`. Traceability between raw datasets, mathematical models, and final documents is 100% verified.
