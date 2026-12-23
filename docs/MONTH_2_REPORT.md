# Month 2 Report: Bounded Discrete Logarithm Recovery (`src/bsgs.py`, `src/kangaroo.py`)

## 1. Milestone Summary
Month 2 implemented deterministic bounded discrete logarithm recovery algorithms in software over NIST P-256 (`secp256r1`) to resolve the shifted aggregate point $P' = P - (100N)G = kG$ over $[0, 1200N]$ without individual ciphertext decryption:

1. **Shanks' Baby-Step Giant-Step (BSGS):** Implemented in $O(\sqrt{W})$ time and table entries using sorted 64-bit truncated SHA-256 X-coordinate fingerprints (`benchmarks/bsgs_table.bin` and in-memory `solve_bsgs`).
2. **Pollard's Kangaroo with Distinguished Points (DP):** Implemented alternating Tame and Wild curve walks in `src/kangaroo.py` with a 20-entry geometric jump table and bounded DP storage (max `1,024` records $\times$ 16 B = `16,384` B equivalent capacity).
3. **Integer Exponent-Space Simulation (`simulations/integer_kangaroo_sim.py`):** Built a deterministic SHA-256 state-hashed simulator across $W \in \{2^{12}, 2^{16}, 2^{20}, 2^{24}\}$, later calibrated to a default loop iteration cap of **$8\lceil\sqrt{W}\rceil$ pairs** ($16\lceil\sqrt{W}\rceil$ total jumps).
4. **Differential Correctness:** Verified exact mathematical recovery equivalence across `tests/test_bsgs_kangaroo.py` (`15` tests in current suite; **87 passed** across all `tests/`).

---

## 2. Algorithmic Specifications

### 2.1 Baby-Step Giant-Step (`src/bsgs.py`)
- **Interval Parameters:** $W = 1200N + 1$, optimal baby-step count $m = \lceil\sqrt{W}\rceil$, giant-step ceiling $\lceil W / m \rceil$.
- **Table Sorting:** In the precomputed `benchmarks/bsgs_table.bin` file (`M = 208,333` records $\times$ 12 B = `2,499,996` B), entries `<QI` are sorted ascending by **little-endian `<Q` (`uint64`)** order, matching `binary_search_packed_table` and `solve_bsgs_mmap`.

### 2.2 Pollard's Kangaroo (`src/kangaroo.py`)
- **Jump Table (`build_jump_table`):** 20-entry geometric sequence $s_r = \max(1, \lfloor 0.5\sqrt{W} \cdot (4/3)^{r - 10} \rfloor)$ centered near $\frac{1}{2}\sqrt{W}$.
- **Distinguished Point Predicate:** $\operatorname{LSB}_d(\operatorname{Trunc}_{32}(\operatorname{SHA256}(\operatorname{pack}_{>32}(X_P)))) == 0$.
- **Default Step Cap:** Updated from $4\lceil\sqrt{W}\rceil$ to **$8\lceil\sqrt{W}\rceil$ loop iterations** ($16\lceil\sqrt{W}\rceil$ total Tame+Wild jumps) after real P-256 curve runs in `cross.py` showed timeouts under $4\sqrt{W}$ (`67/100` at $N=10$, `83/100` at $N=100$) vs **`100/100`** under $8\sqrt{W}$.

---

## 3. Integer-Space Kangaroo Simulation Results (`results/integer_kangaroo_sim.csv`)

Deterministic sweep (`seed=42`, `50` trials per width tier, default cap = $8\lceil\sqrt{W}\rceil$ loop iterations):

| Search Width ($W$) | $\log_2(W)$ | $k_{\text{jumps}}$ | $d$ (DP bits) | Cap (Total Jumps) | Observed Success | p50 Steps | p95 Steps | Max DP Occupancy |
|---:|---:|---:|---:|---:|:---:|---:|---:|---:|
| $2^{12}$ (`4,096`) | 12 | 20 | 2 | 1,024 | 50/50 (100.0%) | 212 | 248 | 77 / 1024 |
| $2^{16}$ (`65,536`) | 16 | 20 | 4 | 4,096 | 50/50 (100.0%) | 1,168 | 1,346 | 95 / 1024 |
| $2^{20}$ (`1,048,576`) | 20 | 20 | 6 | 16,384 | 50/50 (100.0%) | 5,094 | 5,848 | 96 / 1024 |
| $2^{24}$ (`16,777,216`) | 24 | 20 | 8 | 65,536 | 50/50 (100.0%) | 21,520 | 23,872 | 104 / 1024 |

> **Scope Note:** All ESP32 hardware partition/watchdog concepts (`esp_partition_mmap`, `TWDT`) are **untested on silicon** and relocated to [`future_work/`](../future_work/README.md). Integer simulation results apply to SHA-256 integer walks and are benchmarked separately on real NIST P-256 curve points in Month 5 & Month 6.
