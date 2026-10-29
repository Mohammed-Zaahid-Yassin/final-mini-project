# Mathematical Change Log

This document records all modifications to mathematical functions, algorithms, cryptographic primitives, encodings, and parameters throughout the 22-week research project.

---

## Change Entry: MATH-001 — Zero-Trust Participation Authentication (XOR-Homomorphic MAC)
- **Date:** 2026-10-29
- **Milestone:** Month 1 (Week 2 & Week 4)
- **Target Files:** `src/authentication.py`, `src/protocol.py`, `tests/test_authentication.py`
- **Original Behavior:**
  - Hop-1 HMAC covered $(C_1, C_2, \text{Seq}, \text{Epoch})$ using a per-sensor key $K_i$.
  - Hop-2 HMAC covered $(C_{1,\text{agg}}, C_{2,\text{agg}}, N, \text{Epoch}, \text{Bitmask})$ using a key shared between Aggregator and Decryptor.
  - **Identified Defect:** The "Verification Paradox" — an untrusted Aggregator could fabricate the participant count $N$ or claim offline sensors participated, and the Decryptor could not verify individual participation without receiving all $N$ ciphertexts, destroying $O(1)$ transmission overhead.
- **Revised Equation / Formulation:**
  - **Key Derivation:** $K_i = \operatorname{HMAC\_SHA256}(K_{\text{master}}, \operatorname{pack}_{>I}(\text{sensor\_id}))$
  - **Zero-Trust Participation Tag:** $T_i = \operatorname{HMAC\_SHA256}(K_i, \operatorname{pack}_{>I}(\text{sensor\_id}) \parallel \operatorname{pack}_{>Q}(\text{epoch}))$
  - **XOR-Homomorphic Aggregate Tag:** $\text{MAC}_{\text{agg}} = \bigoplus_{i \in \text{Active}} T_i$
  - **Hop-1 Ciphertext Integrity:** $M_i = \operatorname{HMAC\_SHA256}(K_i, C_{1i} \parallel C_{2i} \parallel \operatorname{pack}_{>Q}(\text{Seq}_i) \parallel T_i)$
  - **Hop-2 Aggregator Binding:** $\text{MAC}_{\text{hop2}} = \operatorname{HMAC\_SHA256}(K_{\text{dec}}, C_{1,\text{agg}} \parallel C_{2,\text{agg}} \parallel \operatorname{pack}_{>Q}(\text{epoch}) \parallel \text{Bitmask} \parallel \text{MAC}_{\text{agg}})$
- **Correctness & Security Argument:**
  - $K_{\text{master}}$ is held exclusively by the Decryptor ($O(1)$ storage).
  - The Decryptor regenerates $K_i$ and $T_i$ on the fly for each active sensor identified in the Bitmask and checks $\bigoplus T_i \stackrel{?}{=} \text{MAC}_{\text{agg}}$.
  - If the Aggregator inflates $N$ or claims false sensor presence, the reconstructed XOR sum will not match $\text{MAC}_{\text{agg}}$ with overwhelming probability ($1 - 2^{-256}$).
  - Self-cancellation ($A \oplus A = 0$) is mitigated by strict duplicate rejection per epoch prior to XOR summation.
- **ESP32 Feasibility Impact:**
  - Decryptor verifies $\text{MAC}_{\text{agg}}$ via $2N$ hardware-accelerated HMAC-SHA256 operations and $N$ 32-byte XOR operations.
  - Zero memory growth on sensor nodes; constant 32-byte $\text{MAC}_{\text{agg}}$ overhead on Hop-2 network transmission.
- **Status:** APPROVED & INTEGRATED FOR MONTH 1.

---

## Change Entry: MATH-002 — Fixed-Point Quantization Rounding Parity
- **Date:** 2026-10-29
- **Milestone:** Month 1 (Week 1)
- **Target Files:** `src/encoding.py`
- **Original Behavior:** Standard Python `round()` implements round-half-to-even (Banker's rounding).
- **Identified Defect:** C99 `lroundf()` on the ESP32 breaks halfway ties away from zero ($\pm 0.5 \to \pm 1.0$). Discrepant rounding leads to mismatched $M$ scalars on boundary values, breaking ECDLP recovery.
- **Revised Formulation:**
  $$\text{round\_away\_from\_zero}(v) = \begin{cases} \lfloor v + 0.5 \rfloor & \text{if } v \ge 0 \\ \lceil v - 0.5 \rceil & \text{if } v < 0 \end{cases}$$
- **Correctness Argument:** Exactly emulates IEEE 754 / C99 `lroundf()`, guaranteeing differential parity between Python test vectors and Xtensa C compilation.
- **Status:** VERIFIED & PASSING.

---

## Change Entry: MATH-003 — Affine Interval Shifting and Point at Infinity Short-Circuit
- **Date:** 2026-10-29
- **Milestone:** Month 1 (Week 3)
- **Target Files:** `src/aggregation.py`, `src/elgamal.py`
- **Original Behavior:** Decryption point $P = C_{2,\text{agg}} - x C_{1,\text{agg}} = M_{\text{sum}} G$.
- **Revised Formulation:**
  - Shifted point: $P' = P - (100N)G = (M_{\text{sum}} - 100N)G$.
  - Candidate space reduced from $[100N, 1300N]$ to $[0, 1200N]$, search width $W = 1200N + 1$.
  - If $M_{\text{sum}} = 100N$ (all sensors report $-40^\circ\mathrm{C}$), $P' = \mathcal{O}$ (Point at Infinity).
  - Explicit short-circuit detection: `is_infinity(P')` returns $M_{\text{sum}} = 100N$ in $O(1)$ time without invoking DLP solvers.
- **Status:** VERIFIED & PASSING.

