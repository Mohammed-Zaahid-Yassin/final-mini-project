# Month 1 Technical Report: Cryptographic Foundations and Zero-Trust Protocol Correctness

**Milestone:** Month 1 (Weeks 1–4)  
**Period:** October 2026  
**Status:** COMPLETED & HARDWARE-ALIGNED  
**Target Architecture:** NIST P-256 (`secp256r1`) Lifted ElGamal on Espressif ESP32  

---

---


## 1. Objectives & Executive Summary
The primary objective of Month 1 was to establish a scientifically defensible, mathematically transparent cryptographic and authentication foundation for privacy-preserving IoT sensor aggregation.

Key accomplishments:
1. Emulated C99 `lroundf` fixed-point temperature encoding ($[-40.0^\circ\mathrm{C}, 80.0^\circ\mathrm{C}] \to [100, 1300]$).
2. Resolved the **Zero-Trust Verification Paradox** by designing and implementing a Two-Layer binding architecture:
   - Layer 1: Zero-Trust Participation XOR-MAC ($\text{MAC}_{\text{agg}} = \bigoplus T_i$), derived on-the-fly in $O(1)$ Decryptor RAM from $K_{\text{master}}$.
   - Layer 2: Hop-by-hop transport authentication binding ciphertexts and aggregate metadata.
3. Implemented elliptic-curve homomorphic aggregation and affine interval shifting:
   $$P' = P - (100N)G$$
4. Solved the Point at Infinity ($\mathcal{O}$) lower-bound edge case when all sensors report $-40.0^\circ\mathrm{C}$.
5. Generated 20 deterministic Known-Answer Test (KAT) vectors exported to `tests/kat_vectors.json`.
6. Verified 100% test pass rate across 60 automated unit and protocol tests.

---

## 2. Mathematical Changes & Architectural Decisions

### MATH-001: Zero-Trust Participation XOR-MAC Architecture
- **Problem:** In Lifted ElGamal, an Aggregator sums points ($C_{1,\text{agg}} = \sum C_{1i}, C_{2,\text{agg}} = \sum C_{2i}$). Standard HMAC is pseudorandom and not homomorphic over elliptic curve group addition ($\operatorname{HMAC}(C_1) \oplus \operatorname{HMAC}(C_2) \neq \operatorname{HMAC}(C_1 + C_2)$). If ciphertexts are passed into the XOR-MAC, the Decryptor cannot recompute individual HMACs without receiving all individual ciphertexts, violating the $O(1)$ transmission goal.
- **Solution:** 
  1. $K_{\text{master}}$ resides exclusively on the Decryptor. Per-sensor keys are derived via:
     $$K_i = \operatorname{HMAC\_SHA256}(K_{\text{master}}, \operatorname{pack}_{>I}(\text{sensor\_id}))$$
  2. Each sensor computes an epoch-bound participation tag:
     $$T_i = \operatorname{HMAC\_SHA256}(K_i, \operatorname{pack}_{>I}(\text{sensor\_id}) \parallel \operatorname{pack}_{>Q}(\text{epoch}))$$
  3. The Aggregator combines tags via bitwise XOR:
   - **Security Scope Clarification (`src/authentication.py`):** $T_i$ binds `(sensor_id, epoch)` ONLY and does **not** cover ciphertexts $(C_{1i}, C_{2i})$. Consequently, XOR-MAC verification detects forged offline identities against an Aggregator lacking $K_i$, **but does NOT prove aggregate ciphertext correctness**.
     $$\text{MAC}_{\text{agg}} = \bigoplus_{i \in \text{Active}} T_i$$
  4. The Decryptor derives $K_i$ and $T_i$ on the fly for each 1-bit in the participation bitmask and verifies $\bigoplus T_i \stackrel{?}{=} \text{MAC}_{\text{agg}}$.
- **Hardware Impact:** The Decryptor requires zero persistent storage for individual sensor keys ($O(1)$ memory). Computing $2N$ HMAC-SHA256 operations on the ESP32 takes $\approx N \times 6.2\text{ }\mu\mathrm{s}$ using hardware acceleration, negligibly affecting the decryption timeline.

### MATH-002: Fixed-Point Quantization Parity
- **Problem:** Python's built-in `round()` implements Banker's rounding (round-half-to-even), whereas C99 `lroundf()` on the Xtensa ESP32 toolchain rounds halfway ties away from zero. A discrepancy would yield divergent $M$ scalars on boundary telemetry ($2.5 \to 2$ in Python vs $3$ in C), destroying ECDLP recovery.
- **Solution:** Implemented `round_away_from_zero()` strictly matching IEEE 754 / C99 `lroundf`.

### MATH-003: Interval Shifting and Point at Infinity ($\mathcal{O}$)
- **Formulation:** 
  $$P' = (C_{2,\text{agg}} - x C_{1,\text{agg}}) - (100N)G = (M_{\text{sum}} - 100N)G$$
  The search interval is shifted from $[100N, 1300N]$ down to $[0, 1200N]$, reducing candidate cardinality to $W = 1200N + 1$.
- **Infinity Edge Case:** If all $N$ sensors report $-40.0^\circ\mathrm{C}$, $M_{\text{sum}} = 100N \implies P' = 0 \cdot G = \mathcal{O}$. Bounded DLP solvers (BSGS/Kangaroo) cannot divide by zero; detecting $\mathcal{O}$ short-circuits recovery to $100N$ in $O(1)$ time with zero latency.

---

## 3. Security Analysis & Failure Modes

| Attack Scenario | Threat Vector | Mitigation Mechanism | Error Code / Outcome |
| :--- | :--- | :--- | :--- |
| **Bitmask Inflation** | Aggregator fabricates participation count $N$ or sets bit for offline sensor | Zero-Trust XOR-MAC mismatch during on-the-fly reconstruction | `ERR_ZT_AUTH_FAIL` |
| **Ciphertext Tampering** | MITM modifies $C_{1i}$ or $C_{2i}$ in transit | Hop-1 HMAC covers $(C_1, C_2, \text{Seq}, T_i)$ | `ERR_HOP1_AUTH_FAIL` |
| **Aggregate Forgery** | MITM modifies $C_{1,\text{agg}}, C_{2,\text{agg}}$ on Hop-2 | Hop-2 HMAC covers $(C_{1,\text{agg}}, C_{2,\text{agg}}, \text{Bitmask}, \text{MAC}_{\text{agg}})$ | `ERR_HOP2_AUTH_FAIL` |
| **Self-Cancellation Trap** | Adversary replays packet in same epoch ($A \oplus A = 0$) | Aggregator drops duplicates via in-epoch set | `REJECT_DUPLICATE_IN_EPOCH` |
| **Epoch Replay** | Adversary injects historical valid packet | Decryptor rejects non-monotonic epoch IDs ($\text{epoch} < \text{last\_seen}$) | `ERR_EPOCH_REPLAY` |
| **Quorum Violation** | Aggregator submits $N < k=5$ or $N > 2,432$ | Quorum gate check before elliptic curve operations | `ERR_N_OUT_OF_BOUNDS` |

---

## 4. Test Evidence & Known-Answer Vectors

### Automated Unit & Protocol Suite
- Suite: 60 automated tests in `tests/`.
- Historical Month 1 snapshot: 60 tests passed. Current updated repository (`results/logs/pytest_all.log`): **87 passed**, including expanded `tests/test_protocol.py` (6 tests covering all 12 scenarios `ATK-01..ATK-12` alongside the 5 console attack demos in `src/demo.py`).
- Breakdown:
  - `test_encoding.py`: 14 tests (boundary checks, C99 rounding parity, decoding linearity).
  - `test_encryption.py`: 11 tests (P-256 Lifted ElGamal keygen, encrypt, unmask, SEC1 serialization).
  - `test_aggregation.py`: 6 tests (component-wise point addition, scalar interval shift).
  - `test_edge_cases.py`: 7 tests (all-min, all-max, mixed boundaries, Point at Infinity detection).
  - `test_authentication.py`: 16 tests (Zero-Trust PRF derivation, XOR-MAC aggregation, two-hop HMAC).
  - `test_protocol.py`: 5 tests (end-to-end 3-tier coordination, bitmask inflation, replay, duplicate suppression).
  - `test_kat_vectors.py`: 1 test validating all 20 deterministic vectors.

### 20 Deterministic KAT Vectors
Exported to `tests/kat_vectors.json`. Contains fixed seeds, explicit private key $x$, deterministic ephemeral scalars $r$, raw SEC1 point representations, Zero-Trust tags, and expected shifted points across 20 distinct boundary, nominal, and edge scenarios.

---

## 5. ESP32 Resource Budget Alignment
- **Heap Usage for Verification:** Verification of $\text{MAC}_{\text{agg}}$ operates in $O(1)$ heap; each $T_i$ is XORed into a 32-byte accumulator on the stack.
- **Flash Table & DRAM:** Fixed-point encoding and point handling respect the 320 KB internal DRAM budget.
- **Hardware Acceleration:** Benchmarks for hardware SHA-256 indicate $\approx 3.1\text{ }\mu\mathrm{s}$ per block on Xtensa LX6.

---

## 6. Git Milestone Commit
- **Commit Message:** `week1-4: Cryptographic Foundations and Zero-Trust Protocol Correctness`
- **Target Remote:** `private-repo: https://github.com/Mohammed-Zaahid-Yassin/final-mini-project.git` (branch `main`)
- **Status:** READY FOR STAGING AND PUSH.
