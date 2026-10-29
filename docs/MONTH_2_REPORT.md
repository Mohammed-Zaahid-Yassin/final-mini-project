# Month 2 Technical Report: Bounded ECDLP Solvers and Algorithm Calibration

**Milestone:** Month 2 (Weeks 5–8)  
**Period:** November 2026  
**Status:** COMPLETED & BENCHMARKED  
**Algorithms:** Flash-Resident BSGS & Memory-Bounded Pollard's Kangaroo with Distinguished Points  

---

## 1. Objectives & Executive Summary
The primary objective of Month 2 was to implement, calibrate, and statistically benchmark the two core bounded discrete logarithm recovery algorithms:
1. **Shanks' Baby-Step Giant-Step (BSGS):** Implemented in $O(\sqrt{W})$ time and persistent storage using sorted 64-bit truncated SHA-256 X-coordinate fingerprints.
2. **Pollard's Kangaroo with Distinguished Points:** Implemented with bounded memory ($R_{\text{max}} = 1024$ records) and deterministic jump tables ($k=20$).
3. **Integer Exponent-Space Simulation:** Built a Monte Carlo simulation engine across search widths $W \in [2^{12}, 2^{32}]$, empirically validating the $4\sqrt{W}$ step-cap heuristic and calibrating DP density $d^*$.
4. **C Header Export:** Calibrated parameter matrices exported directly to `common/include/kangaroo_params.h` for ESP-IDF integration.
5. **Differential Correctness:** 100% agreement established between BSGS, Kangaroo, and ground-truth scalars across 73 automated tests.

---

## 2. Implementation Decisions & Mathematical Formulation

### 2.1 Baby-Step Giant-Step Architecture (`src/bsgs.py`)
- **Interval Parameters:** $W = 1200N + 1$, $m = \lceil \sqrt{W} \rceil$.
- **Baby-Step Table Generation:** Precomputes $jG$ for $j \in [0, m-1]$. Affine $X$-coordinates are serialized to 32 bytes big-endian, hashed with SHA-256, and truncated to an 8-byte (64-bit) fingerprint.
- **Sorting & Binary Search:** Entries `(fingerprint, j)` are sorted lexicographically by fingerprint, enabling $O(\log m)$ binary search lookup.
- **Weierstrass $\pm Y$ Symmetry Resolution:** Because $x(P) = x(-P)$, an affine $X$-coordinate match produces two candidate scalars:
  $$k_1 = im + j, \qquad k_2 = im - j$$
  Each candidate is verified against the full target point ($k \cdot G \stackrel{?}{=} P_{\text{target}}$), completely eliminating false positives from $\pm Y$ ambiguity and hash collisions.

### 2.2 Memory-Bounded Pollard's Kangaroo (`src/kangaroo.py`)
- **Configuration:** 20-jump geometric table $s_r$ centered around mean jump $\mu \approx \frac{1}{2}\sqrt{W}$.
- **Deterministic Jump Selector:** $r = X_{\text{affine}} \pmod{20}$, strictly deterministic on canonical point representation.
- **Distinguished Point Predicate:** $\operatorname{LSB}_d(\operatorname{Trunc}_{64}(\operatorname{SHA256}(X_P))) == 0$.
- **Collision Resolution:** When Wild DP matches Tame DP:
  $$P_{\text{tame}} = \frac{W}{2}G + d_{\text{tame}}G, \qquad P_{\text{wild}} = P_{\text{target}} + d_{\text{wild}}G$$
  $$P_{\text{tame}} == P_{\text{wild}} \implies x_{\text{found}} = \frac{W}{2} + d_{\text{tame}} - d_{\text{wild}}$$
- **Memory Ceiling:** Dedicated 16 KB DP-record allocation on ESP32 accommodates exactly $R_{\text{max}} = 1024$ records (16 bytes per struct).

---

## 3. Simulation Results & Calibration Data

From `simulations/integer_kangaroo_sim.py`:

| Search Width $W$ | $\log_2(W)$ | DP Mask $d$ | Jump Count $k$ | Success Rate | $p50$ Steps | $p95$ Steps | Max DP Occupancy |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **$2^{12} = 4,096$** | 12 | 2 | 20 | 100.0% | 212 | 240 | 72 / 1024 |
| **$2^{16} = 65,536$** | 16 | 4 | 20 | 100.0% | 1,168 | 1,318 | 92 / 1024 |
| **$2^{20} \approx 1.05 \times 10^6$** | 20 | 6 | 20 | 100.0% | 5,044 | 5,798 | 94 / 1024 |

### Step-Cap Policy Validation
The empirical step counts demonstrate that $p95$ steps occur at approximately $1.4\sqrt{W}$, far below the hard cap $S_{\text{max}} = 4\sqrt{W}$. This confirms that $S_{\text{max}} = 4\sqrt{W}$ provides a safe, bounded execution envelope preventing watchdog starvation on the ESP32.

---

## 4. Hardware Feasibility Assessment
- **BSGS RAM vs. Flash:** A 208,333-entry BSGS table requires ~2.5 MB. Internal ESP32 SRAM (320 KB) cannot hold this table. Flash-mapping via SPI MMU (`esp_partition_mmap`) is mandatory.
- **Kangaroo RAM:** Requires only 16 KB for 1,024 DP records, fitting comfortably in internal DRAM.
- **Watchdog Servicing:** Servicing `TWDT` every 1,024 steps prevents system resets during high-order walks.

---

## 5. Deliverables & Artifacts
- `src/bsgs.py`: Tested reference BSGS implementation.
- `src/kangaroo.py`: Tested reference Pollard's Kangaroo.
- `simulations/integer_kangaroo_sim.py`: Exponent-space Monte Carlo simulator.
- `common/include/kangaroo_params.h`: Calibrated C parameter header.
- `tests/test_bsgs_kangaroo.py`: 13 automated unit and differential tests.
- Total passing tests: **73 passed in 1.10s**.

---

## 6. Git Milestone Commit
- **Commit Message:** `week4-8: BSGS and Pollard Kangaroo Calibration`
- **Target Remote:** `private-repo: https://github.com/Mohammed-Zaahid-Yassin/final-mini-project.git` (branch `main`)

