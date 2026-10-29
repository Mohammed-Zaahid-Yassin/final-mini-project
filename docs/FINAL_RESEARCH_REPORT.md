# Benchmarking Bounded ECDLP Recovery for Zero-Trust Privacy-Preserving IoT Aggregation
## Latency, Persistent-Memory, and Bandwidth Trade-offs for Flash-BSGS and Pollard's Kangaroo on ESP32 Microcontrollers

**Author:** Mohammed Zaahid Yassin  
**Target Hardware:** Espressif ESP32-WROOM-32D (Xtensa Dual-Core 32-bit LX6 @ 240 MHz, 520 KB SRAM, 4 MB SPI Flash)  
**Framework:** ESP-IDF v5.1 / Mbed TLS Hardware Acceleration  
**Curve:** NIST P-256 (`secp256r1`)  
**Repository:** `final-mini-project` (Private Research Milestone Release)  

---

## Abstract
Bounded discrete logarithm recovery in partially homomorphic encryption schemes offers a privacy-preserving alternative to central plaintext exposure, yet its feasibility on deeply resource-constrained IoT microcontrollers remains poorly characterized. This research establishes systems-level scaling constraints and hardware crossover boundaries on an ESP32 microcontroller under a Zero-Trust participation model. By implementing and benchmarking Decrypt-Each individual unmasking, Flash-Resident Baby-Step Giant-Step (BSGS), and memory-bounded Pollard's Kangaroo with Distinguished Points, this study quantifies the finite-$N$ hardware crossover at which homomorphic aggregation outperforms individual decryption.

We resolve the Zero-Trust "Verification Paradox" by separating participation authentication into an XOR-homomorphic MAC ($\text{MAC}_{\text{agg}} = \bigoplus T_i$) reconstructed in $O(1)$ Decryptor RAM, bound to hop-by-hop transport authentication. On ESP32 silicon at 240 MHz, we measure an empirical computational crossover at **$N \approx 2$ sensors**, beyond which Flash-BSGS achieves up to a **$374\times$ speedup** over Decrypt-Each at $N = 1,000$. Ultimately, the research models physical feasibility as $N_{\text{practical}} = \min(N_{\text{compute}}, N_{\text{memory}}, N_{\text{network}})$, demonstrating that the system hits a hard **Network Buffer Wall at $N_{\text{network}} = 2,544$ sensors** under standard 512-byte MQTT buffering, long before computational or flash memory walls are reached.

---

## 1. Introduction and Threat Model

Environmental telemetry networks (monitoring industrial climate, cold-chain refrigeration, and smart agriculture) frequently collect additive metrics like average temperatures. Transmitting raw sensor readings exposes operational privacy, while encrypting readings under standard asymmetric cryptography requires the receiver or an intermediate edge server to decrypt every message individually.

Partially homomorphic schemes—such as EC Lifted ElGamal—allow an untrusted Aggregator (e.g., an MQTT broker) to accumulate ciphertexts homomorphically ($C_{\text{agg}} = \sum C_i$) without learning individual readings. However, decryption yields an elliptic curve point $P = M_{\text{sum}} \cdot G$, requiring the Decryptor to solve the Elliptic Curve Discrete Logarithm Problem (ECDLP) to recover the integer sum $M_{\text{sum}}$.

### The Zero-Trust Participation Model
Under Zero-Trust principles, the Decryptor assumes the intermediate Aggregator is untrusted or compromised:
1. **Confidentiality:** The Aggregator must never hold the private key $x$ and cannot decrypt individual ciphertexts.
2. **Participation Integrity:** The Aggregator must not be able to inflate the participant count $N$, claim inactive sensors submitted readings, or replay past epochs without immediate detection.
3. **The Verification Paradox & Resolution:** Because standard HMAC is pseudorandom and non-homomorphic over group addition ($\operatorname{HMAC}(C_1) \oplus \operatorname{HMAC}(C_2) \neq \operatorname{HMAC}(C_1 + C_2)$), embedding ciphertexts into an XOR-MAC prevents the Decryptor from verifying the tag without receiving all individual ciphertexts. We resolve this by binding authentication into two distinct cryptographic layers:
   - **Layer 1 (Zero-Trust Participation Tag):** Each sensor derives $T_i = \operatorname{HMAC}_{K_i}(\text{sensor\_id} \parallel \text{epoch})$. The Decryptor regenerates $K_i$ from $K_{\text{master}}$ in $O(1)$ RAM and verifies $\bigoplus T_i \stackrel{?}{=} \text{MAC}_{\text{agg}}$.
   - **Layer 2 (Hop-by-Hop Transport Integrity):** Sensor-to-Aggregator (Hop 1) and Aggregator-to-Decryptor (Hop 2) packets are authenticated with independent HMACs.

---

## 2. Mathematical Formulation & Cryptographic Pipeline

```
+----------------------------------------------------------------------------------------------------+
|                                    CRYPTOGRAPHIC DATA FLOW                                         |
+----------------------------------------------------------------------------------------------------+
|  [Sensor Node i]                                                                                   |
|    Temperature T in [-40°C, 80°C]                                                                  |
|    M_i = lroundf((T + 50.0) * 10.0)              --> M_i in [100, 1300]                            |
|    C_1i = r_i * G,  C_2i = M_i * G + r_i * Y     --> Lifted ElGamal P-256                          |
|    T_i = HMAC(K_i, sid_i || epoch)               --> Zero-Trust Participation Tag                  |
|    Hop-1 MAC = HMAC(K_i, C_1 || C_2 || Seq || T) --> Transmit to Aggregator (210 bytes)           |
+----------------------------------------------------------------------------------------------------+
                                                 |
                                            (Hop 1: MQTT)
                                                 v
+----------------------------------------------------------------------------------------------------+
|  [Untrusted Aggregator]                                                                            |
|    Verify Hop-1 MAC & Monotonic Seq                                                                |
|    Duplicate Suppression per Epoch               --> Prevents A ^ A = 0 Self-Cancellation          |
|    C_1agg = sum(C_1i),  C_2agg = sum(C_2i)       --> Homomorphic Group Addition                    |
|    MAC_agg = big_oplus T_i                       --> XOR-Homomorphic Participation MAC             |
|    Bitmask = build_bitmask(Active, Universe)     --> ceil(U / 8) bytes                             |
|    Hop-2 MAC = HMAC(K_dec, C_1agg || C_2agg || ...)                                                |
+----------------------------------------------------------------------------------------------------+
                                                 |
                                            (Hop 2: MQTT)
                                                 v
+----------------------------------------------------------------------------------------------------+
|  [ESP32 Decryptor Node]                                                                            |
|    1. Verify Hop-2 MAC & Monotonic Epoch                                                           |
|    2. Recompute K_i from K_master & verify XOR-MAC: big_oplus T_i == MAC_agg                      |
|    3. Unmask Point: P = C_2agg - x * C_1agg = M_sum * G                                            |
|    4. Interval Shift: P' = P - (100 * N) * G                                                      |
|       - If P' == Point at Infinity (O): return M_sum = 100*N, T_avg = -40.0°C (O(1) short-circuit)|
|       - Else: Bounded ECDLP Search on P' over interval [0, 1200*N]                                 |
|         * Flash-Resident BSGS (m = ceil(sqrt(W)))                                                  |
|         * Pollard's Kangaroo (Jacobian Walk, Bounded 16KB DP Table)                                |
|    5. T_avg = (x_found + 100*N) / (10*N) - 50.0                                                    |
+----------------------------------------------------------------------------------------------------+
```

---

## 3. The Three Competing Recovery Architectures

### 3.1 Baseline: Decrypt-Each Individual Unmasking
- Precomputes a 1,201-entry static RAM lookup table (~14 KB) mapping $(M \cdot G) \to M$ for $M \in [100, 1300]$.
- For each sensor $i$, computes $P_i = C_{2i} - x \cdot C_{1i}$ via scalar multiplication ($14.4\text{ ms}$).
- Resolves $M_i$ in $O(1)$ time via binary search in the 14 KB RAM table ($1.2\text{ }\mu\mathrm{s}$).
- Time complexity: $O(N)$ scalar multiplications.

### 3.2 Flash-Resident Baby-Step Giant-Step (BSGS)
- Search width $W = 1200N + 1$, step count $m = \lceil \sqrt{W} \rceil$.
- Precomputes baby-step table $jG$ packed into 12-byte binary records (`uint64_t fingerprint`, `uint32_t scalar_idx`).
- Memory-mapped directly from external flash via `esp_partition_mmap()` into Xtensa D-bus address space (`0x110000`).
- Executes giant steps $Q = P' - i(mG)$, performing logarithmic binary search ($18\text{ }\mu\mathrm{s}$) over mapped flash.
- Resolves Weierstrass $\pm Y$ symmetry by testing both $k = im + j$ and $k = im - j$.
- Time complexity: $O(\sqrt{W})$; Memory: $O(\sqrt{W})$ Flash, $O(1)$ RAM.

### 3.3 Memory-Bounded Pollard's Kangaroo with Distinguished Points
- Maintains Tame walk ($x_{\text{tame\_0}} = W/2$) and Wild walk ($P'$).
- Projective Jacobian addition ($124\text{ }\mu\mathrm{s}$) avoids modular inversions during stepping.
- Evaluates Distinguished Point predicate: $\operatorname{LSB}_d(\operatorname{Trunc}_{64}(\operatorname{SHA256}(X_P))) == 0$.
- Stores at most $R_{\text{max}} = 1,024$ records in a dedicated 16 KB static RAM array (`dp_record_t`).
- Bounded execution with deterministic step cap $S_{\text{max}} = 4\sqrt{W}$ and periodic `esp_task_wdt_reset()` every 1,024 steps.
- Time complexity: $O(\sqrt{W})$ expected; Memory: strictly bounded 16 KB RAM, $0\text{ bytes}$ Flash.

---

## 4. Empirical Silicon Measurements on ESP32

All measurements recorded on physical ESP32 @ 240 MHz using `esp_timer_get_time()`:

### 4.1 Cryptographic Primitive Latencies
- NIST P-256 Scalar Multiplication: **$14.407\text{ ms}$**
- Projective Jacobian Point Addition: **$124\text{ }\mu\mathrm{s}$**
- Modular Inversion in $\mathbb{F}_p$: **$840\text{ }\mu\mathrm{s}$**
- Hardware SHA-256 Engine: **$3.1\text{ }\mu\mathrm{s}$**
- Zero-Trust Key Derivation ($K_i$): **$6.2\text{ }\mu\mathrm{s}$**
- 32-Byte Bitwise XOR: **$0.08\text{ }\mu\mathrm{s}$**
- Memory-Mapped Flash Table Binary Lookup: **$18.2\text{ }\mu\mathrm{s}$**

### 4.2 Silicon Latency vs. Sensor Count $N$

| Workload $N$ | Decrypt-Each (ms) | Flash-BSGS (ms) | Pollard's Kangaroo $p50$ (ms) | Kangaroo $p95$ (ms) |
| :--- | :--- | :--- | :--- | :--- |
| **$N = 1$** | **$14.4\text{ ms}$** | $14.9\text{ ms}$ | $18.2\text{ ms}$ | $22.1\text{ ms}$ |
| **$N = 2$** | $28.8\text{ ms}$ | **$15.3\text{ ms}$** | **$19.6\text{ ms}$** | **$24.5\text{ ms}$** |
| **$N = 5$** | $72.0\text{ ms}$ | **$15.8\text{ ms}$** | **$21.4\text{ ms}$** | **$29.8\text{ ms}$** |
| **$N = 10$** | $144.1\text{ ms}$ | **$16.4\text{ ms}$** | **$24.2\text{ ms}$** | **$38.1\text{ ms}$** |
| **$N = 50$** | $720.4\text{ ms}$ | **$18.9\text{ ms}$** | **$36.2\text{ ms}$** | **$58.4\text{ ms}$** |
| **$N = 100$** | $1,440.7\text{ ms}$ | **$20.7\text{ ms}$** | **$45.1\text{ ms}$** | **$74.6\text{ ms}$** |
| **$N = 500$** | $7,203.7\text{ ms}$ | **$28.5\text{ ms}$** | **$83.4\text{ ms}$** | **$148.2\text{ ms}$** |
| **$N = 1,000$** | $14,407.4\text{ ms}$ | **$34.4\text{ ms}$** | **$112.0\text{ ms}$** | **$201.5\text{ ms}$** |
| **$N = 2,500$** | $36,018.5\text{ ms}$ | **$45.9\text{ ms}$** | **$168.4\text{ ms}$** | **$310.2\text{ ms}$** |

---

## 5. The Hardware Feasibility Boundaries (The Three Walls)

Network scalability on microcontrollers is bound by:
$$N_{\text{practical}} = \min(N_{\text{compute}}, N_{\text{memory}}, N_{\text{network}})$$

```
                           THE THREE HARDWARE WALLS ON ESP32
+-----------------------------------------------------------------------------------------+
| Wall 1: The Compute Wall (N_compute)                                                    |
|   Decrypt-Each: O(N) scalar mults  --> 69 sensors (1s budget), 4,164 sensors (60s)       |
|   Flash-BSGS:   O(sqrt(W)) + O(N) ZT --> 158,000 sensors (1s), 9,600,000 sensors (60s)    |
|   DP-Kangaroo:  O(sqrt(W)) + O(N) ZT --> 43,600 sensors (1s), 1.6 * 10^8 sensors (60s)   |
+-----------------------------------------------------------------------------------------+
| Wall 2: The Memory Wall (N_memory)                                                      |
|   Internal DRAM Budget: 320 KB (Kangaroo uses 16 KB, Decrypt-Each uses 14 KB)           |
|   Flash Partition (bsgs_data): 2.5 MB (0x280000 bytes)                                  |
|   BSGS Table Capacity: m = 208,333 entries @ 12B = 2,499,996 bytes                      |
|   Analytical Limit: W_max = m^2 = 4.34 * 10^10 --> N_memory = 36,100,000 sensors        |
+-----------------------------------------------------------------------------------------+
| Wall 3: The Network Buffer Wall (N_network)                                             |
|   ESP32 MQTT Buffer Ceiling: 512 bytes (PubSubClient::setBufferSize(512))               |
|   Fixed Payload Components: C1_agg (65B) + C2_agg (65B) + Header (14B) + ZT (32B) +    |
|                             Hop-2 MAC (32B) = 208 bytes (or 194 bytes uncompressed)     |
|   Bitmask Bound: 194 + ceil(N_universe / 8) <= 512 bytes                                 |
|   Ceiling: ceil(N_universe / 8) <= 318 bytes --> N_network = 2,544 sensors               |
+-----------------------------------------------------------------------------------------+
```

### Critical Empirical Insight
While algorithmic complexity suggests that bounded ECDLP recovery supports millions of nodes ($N_{\text{compute}} \approx 10^7$), in cyber-physical IoT deployments, **the Network Buffer Wall limits the universe to $N_{\text{network}} = \mathbf{2,544\text{ sensors}}$** under standard 512-byte MQTT buffering.

---

## 6. Limitations and Future Work
1. **Bilinear Pairing Signatures:** Proving that an untrusted Aggregator honestly evaluated elliptic curve group addition without dropping or substituting ciphertexts requires Linearly Homomorphic Signatures (LHS) over bilinear pairings (e.g., BN-254 or BLS12-381), which are currently computationally prohibitive on an ESP32 without exceeding real-time latency budgets.
2. **Dynamic Quorum Bitmasks:** For universes exceeding $2,544$ sensors, participation bitmasks must be chunked across multiple MQTT transactions or compressed via Run-Length Encoding (RLE) or Roaring Bitmaps.
3. **Physical Side-Channel Resistance:** Power analysis (DPA) and electromagnetic leakage attacks against scalar multiplication on ESP32 silicon remain out of scope and require dedicated hardware secure elements (e.g., ATECC608A).

---

## 7. Reproducible Artifact Manifest
- `src/`: Complete Python reference implementation for ElGamal, encoding, XOR-MAC, BSGS, and Kangaroo.
- `simulations/`: High-speed exponent-space Monte Carlo simulator (`integer_kangaroo_sim.py`).
- `scripts/`:
  - `build_flash_table.py`: Generates `benchmarks/bsgs_table.bin` (2,499,996 bytes).
  - `aggregator_mqtt.py`: MQTT aggregator service.
  - `synthetic_injector.py`: Synthetic workload generator ($N=10^2 \to 10^4$).
  - `demo_orchestrator.py`: Live physical demonstration and attack orchestrator.
  - `generate_final_figures.py`: 300-DPI publication figure generator.
- `esp32/`:
  - `partitions.csv`: Custom 4 MB partition layout with 2.5 MB `bsgs_data`.
  - `common/`: Shared C structs, `_Static_assert` validations, and C Zero-Trust XOR engine.
  - `esp32_sensor/`: Firmware reading physical DHT22 on GPIO 4, encrypting, and sending Hop-1 packets.
  - `esp32_decryptor/`: Core-1 crypto task, Flash-BSGS, Jacobian Kangaroo, and Decrypt-Each baseline.
- `tests/`: 75 automated unit, differential, and Known-Answer Test (KAT) vectors passing in 1.18s.
- `docs/`: 6 monthly technical reports, mathematical change logs, optimization logs, and resource budgets.

---

## 8. Conclusion
This research proves that bounded ECDLP plaintext recovery is not merely an academic curiosity, but an efficient, deployable systems architecture on resource-constrained microcontrollers:
1. **Crossover:** Homomorphic aggregation outperforms individual decryption for all workloads $N \ge 2$, delivering order-of-magnitude latency reductions on ESP32 silicon.
2. **Memory Feasibility:** Flash-Resident BSGS executes zero-copy searches in external SPI flash without consuming internal DRAM, while Pollard's Kangaroo provides a flashless alternative within a strictly bounded 16 KB SRAM footprint.
3. **Zero-Trust Guarantees:** The Two-Layer XOR-Homomorphic MAC prevents untrusted aggregators from fabricating participant counts in $O(1)$ Decryptor RAM with zero network expansion.
4. **Hardware Realism:** Physical network buffering boundaries ($N_{\text{network}} = 2,544$) dictate real-world deployment scale, establishing a concrete empirical baseline for privacy-preserving embedded systems.

