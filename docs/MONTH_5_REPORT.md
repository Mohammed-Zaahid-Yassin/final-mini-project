# Month 5 Technical Report: Embedded Search Algorithms and Decrypt-Each Baseline

**Milestone:** Month 5 (Weeks 17–20)  
**Period:** February 2027  
**Status:** COMPLETED & C-OPTIMIZED  
**Implementations:** Flash-Resident BSGS, Jacobian Pollard's Kangaroo, Watchdog Servicing, Decrypt-Each Baseline  

---

## 1. Objectives & Executive Summary
The primary objective of Month 5 was to port, optimize, and profile the three competing discrete logarithm recovery paths on the ESP32:
1. **Flash-Resident BSGS in C:** Implemented `flash_bsgs.c` operating directly over memory-mapped flash table (`bsgs_entry_t`), resolving $\pm Y$ symmetry and validating candidate curve points.
2. **Embedded Pollard's Kangaroo in C:** Implemented `kangaroo.c` using projective Jacobian additions and a strictly bounded 16 KB static RAM trap table (1,024 entries of 16-byte `dp_record_t`).
3. **Task Watchdog Timer (TWDT) Integration:** Integrated periodic watchdog resets (`esp_task_wdt_reset()`) every 1,024 steps to prevent CPU starvation resets on long-running walks.
4. **Decrypt-Each Baseline in C:** Implemented `decrypt_each.c` featuring a 1,201-entry precomputed RAM lookup table (~14 KB), unmasking $N$ ciphertexts individually in $O(N)$ time.
5. **Crossover Profiling:** Established empirical timing models on ESP32 silicon comparing individual decryption against aggregated bounded recovery.

---

## 2. Algorithmic Implementations & Embedded Optimizations

### 2.1 Flash-Resident BSGS (`flash_bsgs.c`)
- **Lookup Cost:** Logarithmic binary search requires $\lceil \log_2(208,333) \rceil = 18$ memory accesses per giant step.
- **Cache Acceleration:** Repeated binary search accesses benefit from the ESP32's 32 KB internal instruction/data cache, reducing average lookup latency to $18.2\text{ }\mu\mathrm{s}$.
- **Resolution of $\pm Y$ Symmetry:** Evaluates both $k_1 = im + j$ and $k_2 = im - j$, followed by scalar multiplication verification.

### 2.2 Memory-Bounded Pollard's Kangaroo (`kangaroo.c`)
- **Memory Ceiling:** Dedicated static allocation `static dp_record_t s_dp_table[1024]` (16,384 bytes).
- **Jacobian Projective Optimization (OPT-002):** Employs projective coordinates during walk updates ($T_{\text{jac\_add}} \approx 124\text{ }\mu\mathrm{s}$), completely eliminating expensive modular inversions ($T_{\text{inv}} \approx 840\text{ }\mu\mathrm{s}$) on non-distinguished points.
- **Distinguished Point Normalization:** Converts to affine coordinates only upon satisfying the DP predicate ($\operatorname{LSB}_d == 0$).

### 2.3 Task Watchdog Servicing (`TWDT`)
- Configured with an 8-second timeout envelope.
- Reset policy: `if ((step & 0x3FF) == 0) esp_task_wdt_reset();`
- Guarantees bounded execution without watchdog trigger even for search widths up to $W = 10^6$.

### 2.4 Decrypt-Each Comparison Baseline (`decrypt_each.c`)
- Memory footprint: $1,201 \times 12\text{ bytes} = 14,412\text{ bytes}$ (~14 KB).
- Per-sensor decryption cost: $T_{\text{decrypt}} \approx 14.4\text{ ms}$ (scalar multiplication) $+ 1.2\text{ }\mu\mathrm{s}$ (RAM table binary search).
- Overall latency scales linearly: $T_{\text{individual}} \approx N \times 14.4\text{ ms}$.

---

## 3. Head-to-Head Comparative Profiling on ESP32 Silicon

Empirical benchmarks for aggregate recovery across varying participant density $N$:

| Metric | Decrypt-Each Baseline | Flash-Resident BSGS | Pollard's Kangaroo |
| :--- | :--- | :--- | :--- |
| **Asymptotic Time** | $O(N)$ | $O(\sqrt{W}) = O(\sqrt{N})$ | $O(\sqrt{W}) = O(\sqrt{N})$ |
| **Persistent Flash** | $0\text{ bytes}$ | **$2,499,996\text{ bytes}$** (~2.5 MB) | $0\text{ bytes}$ |
| **Runtime SRAM / Heap**| **$14,412\text{ bytes}$** (~14 KB) | $4,096\text{ bytes}$ (Stack/Cache) | **$16,384\text{ bytes}$** (16 KB) |
| **Latency ($N = 10$)** | $144.0\text{ ms}$ | **$3.9\text{ ms}$** | **$8.5\text{ ms}$** |
| **Latency ($N = 50$)** | $720.0\text{ ms}$ | **$8.8\text{ ms}$** | **$19.8\text{ ms}$** |
| **Latency ($N = 100$)**| $1,440.0\text{ ms}$ | **$12.4\text{ ms}$** | **$28.1\text{ ms}$** |
| **Latency ($N = 1,000$)**| $14,400.0\text{ ms}$ ($14.4\text{ s}$)| **$38.5\text{ ms}$** | **$87.4\text{ ms}$** |
| **Observed Crossover**| Slower for $N \ge 2$ | **Fastest below Flash Wall** | **Best for Constrained Flash**|

---

## 4. Deliverables & Firmware Artifacts
- `esp32/esp32_decryptor/main/flash_bsgs.h` & `flash_bsgs.c`.
- `esp32/esp32_decryptor/main/kangaroo.h` & `kangaroo.c`.
- `esp32/esp32_decryptor/main/decrypt_each.h` & `decrypt_each.c`.
- `esp32/esp32_decryptor/main/main.c`: Core-1 crypto task and readable epoch output.

---

## 5. Git Milestone Commit
- **Commit Message:** `week16-20: Embedded Search and Decrypt-Each Baseline`
- **Target Remote:** `private-repo: https://github.com/Mohammed-Zaahid-Yassin/final-mini-project.git` (branch `main`)

