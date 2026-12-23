# Mathematical Change Log

This document records all modifications to mathematical functions, algorithms, cryptographic primitives, encodings, and parameters across the software research codebase.

---

## Change Entry: MATH-001 — Two-Layer Authentication & XOR Participation Tag
- **Date:** 2026-10-29 (clarified 2026-12-23)
- **Milestone:** Month 1 (Week 2 & Week 4)
- **Target Files:** `src/authentication.py`, `src/protocol.py`, `tests/test_authentication.py`
- **Original Behavior:**
  - Hop-1 HMAC covered $(C_1, C_2, \text{Seq}, \text{Epoch})$ using a per-sensor key $K_i$.
  - Hop-2 HMAC covered $(C_{1,\text{agg}}, C_{2,\text{agg}}, N, \text{Epoch}, \text{Bitmask})$ using a key shared between Aggregator and Decryptor.
- **Revised Equation / Formulation:**
  - **Key Derivation:** $K_i = \operatorname{HMAC\_SHA256}(K_{\text{master}}, \operatorname{pack}_{>I}(\text{sensor\_id}))$
  - **Participation Tag:** $T_i = \operatorname{HMAC\_SHA256}(K_i, \operatorname{pack}_{>I}(\text{sensor\_id}) \parallel \operatorname{pack}_{>Q}(\text{epoch}))$
  - **XOR Aggregate Tag:** $\text{MAC}_{\text{agg}} = \bigoplus_{i \in \text{Active}} T_i$
  - **Hop-1 Ciphertext Integrity:** $M_i = \operatorname{HMAC\_SHA256}(K_i, \mathcal{D}_1 \parallel \operatorname{pack}_{>I}(\text{sid}_i) \parallel C_{1i} \parallel C_{2i} \parallel \operatorname{pack}_{>Q}(\text{Seq}_i) \parallel \operatorname{pack}_{>Q}(\text{epoch}) \parallel T_i)$
  - **Hop-2 Aggregator Binding:** $\text{MAC}_{\text{hop2}} = \operatorname{HMAC\_SHA256}(K_{\text{dec}}, \mathcal{D}_2 \parallel C_{1,\text{agg}} \parallel C_{2,\text{agg}} \parallel \operatorname{pack}_{>I}(N) \parallel \operatorname{pack}_{>Q}(\text{epoch}) \parallel \operatorname{len}(B) \parallel \text{Bitmask} \parallel \text{MAC}_{\text{agg}})$
- **Security Capabilities and Explicit Limitation:**
  - $K_{\text{master}}$ is held exclusively by the Decryptor ($O(1)$ key storage).
  - The Decryptor regenerates $K_i$ and $T_i$ for each active bit in `Bitmask` and checks $\bigoplus T_i \stackrel{?}{=} \text{MAC}_{\text{agg}}$.
  - If an untrusted Aggregator lacks sensor keys and claims an offline sensor participated, the XOR sum fails verification. Duplicate submissions within an epoch are rejected to prevent $A \oplus A = 0$ self-cancellation.
  - **Explicit Limitation:** Because $T_i$ binds only `(sensor_id, epoch)` and does **not** cover the ciphertext $(C_{1i}, C_{2i})$, the XOR participation tag **does NOT prove aggregate correctness** (it cannot prove the aggregate ciphertext equals the sum of those listed sensors' actual readings or detect ciphertext substitution by a malicious Aggregator).

---

## Change Entry: MATH-002 — Fixed-Point Quantization Rounding Parity
- **Date:** 2026-10-29
- **Milestone:** Month 1 (Week 1)
- **Target Files:** `src/encoding.py`
- **Original Behavior:** Python built-in `round()` uses round-half-to-even.
- **Revised Formulation:**
  $$\text{round\_away\_from\_zero}(v) = \begin{cases} \lfloor v + 0.5 \rfloor & \text{if } v \ge 0 \\ \lceil v - 0.5 \rceil & \text{if } v < 0 \end{cases}$$
- **Correctness Argument:** Emulates C99 `lroundf()` tie-breaking semantics for fixed-point scalars $M \in [100, 1300]$. Verified in `tests/test_encoding.py`.

---

## Change Entry: MATH-003 — Affine Interval Shifting and Point at Infinity Short-Circuit
- **Date:** 2026-10-29
- **Milestone:** Month 1 (Week 3)
- **Target Files:** `src/aggregation.py`, `src/elgamal.py`
- **Revised Formulation:**
  - Shifted point: $P' = P - (100N)G = (M_{\text{sum}} - 100N)G$.
  - Candidate interval mapped to $[0, 1200N]$ with width $W = 1200N + 1$.
  - If $M_{\text{sum}} = 100N$ (all sensors report $-40^\circ\mathrm{C}$), $P' = \mathcal{O}$ (Point at Infinity).
  - Explicit short-circuit: `is_infinity(P')` returns $M_{\text{sum}} = 100N$ immediately without invoking BSGS or Kangaroo.

---

## Change Entry: MATH-004 — Pseudorandom State Hashing in Integer-Space Kangaroo Simulation
- **Date:** 2026-10-29
- **Milestone:** Month 2 (Weeks 5–8)
- **Target Files:** `simulations/integer_kangaroo_sim.py`
- **Identified Problem:** Pure integer addition $pos + s$ lacks the modular algebraic coordinate mixing of P-256 point addition, causing integer-only walks with $pos \pmod{k}$ to stall in cycles or fail to collide.
- **Revised Formulation:** In the integer-space simulator, jump selection and DP evaluation hash canonical 32-byte big-endian state with SHA-256:
  $$r = \operatorname{int}(\operatorname{SHA256}(\operatorname{pack}_{>32}(pos))[:4]) \pmod{k}$$
  $$\operatorname{DP}(pos) = 1 \iff \operatorname{LSB}_d(\operatorname{Trunc}_{32}(\operatorname{SHA256}(\operatorname{pack}_{>32}(pos)))) == 0$$
- **Scope Note:** Because SHA-256 state hashing differs from the EC modulo selector $X_P \pmod{k}$ in `src/kangaroo.py`, integer-simulation success rates do not guarantee identical failure rates on real P-256 walks.

---

## Change Entry: MATH-005 — Kangaroo Default Step Cap Calibration ($4\sqrt{W} \to 8\sqrt{W}$) & Type Fix
- **Date:** 2026-12-23
- **Target Files:** `src/kangaroo.py`, `src/elgamal.py`, `src/config.py`, `simulations/integer_kangaroo_sim.py`
- **Identified Defects:**
  1. `src/elgamal.py` referenced `Optional[int]` without importing `Optional` from `typing` (failing on Python 3.12).
  2. Default Kangaroo loop iteration cap $4\lceil\sqrt{W}\rceil$ exhibited substantial timeouts on real P-256 curve walks (previously observed in Python software trials).
  3. `src/config.MAX_SENSORS = 2544` assumed 194 fixed bytes instead of the implemented `208 + ceil(N/8)` Hop-2 frame (`2,432` max identities in 512 bytes, excluding MQTT headers).
- **Corrections Applied:**
  1. Added `Optional` import in `src/elgamal.py`.
  2. Increased default Kangaroo loop cap in `src/kangaroo.py` and `simulations/integer_kangaroo_sim.py` to `8 * ceil(sqrt(W))` loop iterations (`16 * ceil(sqrt(W))` combined Tame+Wild jumps).
  3. Corrected `MAX_SENSORS = 2432` in `src/config.py`.
  4. Documented BSGS `<Q` little-endian sort order in `src/bsgs.py` (`verify_packed_table_sort_order`, `binary_search_packed_table`, `solve_bsgs_mmap`).
