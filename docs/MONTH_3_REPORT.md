# Month 3 Technical Report: Flash Tables, MQTT Aggregation, and Scaling

**Milestone:** Month 3 (Weeks 9–12)  
**Period:** December 2026  
**Status:** COMPLETED & BENCHMARKED  
**Systems:** Binary Flash Tables, MQTT Aggregator, Hop-2 Framing, and Scaling Injector  

---

## 1. Objectives & Executive Summary
The primary objective of Month 3 was to bridge cryptographic algorithms with realistic embedded storage layouts and network messaging infrastructure:
1. **Binary Flash Table Generation:** Implemented `scripts/build_flash_table.py`, producing `benchmarks/bsgs_table.bin` with $m = 208,333$ packed records ($2,499,996$ bytes), strictly matching the 2.5 MB `bsgs_data` flash partition on the ESP32.
2. **MQTT Telemetry Ingestion:** Built `scripts/aggregator_mqtt.py` for binary Hop-1 packet ingestion, in-epoch duplicate suppression, homomorphic point accumulation, and Zero-Trust XOR-MAC generation.
3. **Exact Hop-2 Binary Framing:** Engineered deterministic byte serialization matching Xtensa C struct alignment.
4. **Network Buffer Wall ($N_{\text{network}}$) Demonstration:** Experimentally established that under a 512-byte Decryptor MQTT buffer, the maximum supportable universe is $N_{\text{network}} = \mathbf{2,544\text{ sensors}}$ (or $2,432$ sensors with 208-byte framing).
5. **Synthetic Scaling Benchmarks:** Executed scaling sweeps for $N \in \{100, 1000, 5000\}$ measuring sensor encryption and aggregator throughput.

---

## 2. Binary Flash Table Layout (`bsgs_table.bin`)

- **Packed Struct Definition:**
  ```c
  typedef struct __attribute__((packed)) {
      uint64_t fingerprint; /* 8 bytes: Truncated SHA-256 of Affine X (<Q) */
      uint32_t scalar_idx;  /* 4 bytes: Scalar index j (<I)               */
  } bsgs_entry_t;           /* 12 bytes total per entry                   */
  _Static_assert(sizeof(bsgs_entry_t) == 12, "BSGS entry must be 12 bytes");
  ```
- **Table Metrics:**
  - Entry Count: $m = 208,333$
  - Binary Size: $208,333 \times 12 = 2,499,996\text{ bytes} \approx 2.38\text{ MiB}$
  - Flash Partition: $0\text{x}280000$ ($2,621,440\text{ bytes}$) at offset $0\text{x}110000$.
  - Free Headroom in Partition: $121,444\text{ bytes}$.
  - Sequential Generation Time: $3.21\text{ s}$ ($64,918\text{ pts/sec}$).
  - Sort Verification: 100% verified strictly ascending order.

---

## 3. MQTT Transport & Binary Framing

### Hop-1 Sensor Packet (210 bytes)
`iot/sensor/<sensor_id>`:
```text
+-----------------------+-----------------------+-------------------+--------------------+------------------+-------------------+
| C1 Point (65 bytes)   | C2 Point (65 bytes)   | Seq (8B uint64)   | Epoch (8B uint64)  | ZT_Tag (32 bytes)| Hop1_MAC (32 bytes)|
+-----------------------+-----------------------+-------------------+--------------------+------------------+-------------------+
```

### Hop-2 Aggregate Packet (Variable: $B_{\text{fixed}} + \lceil N_{\text{universe}}/8 \rceil$)
`iot/decryptor/agg`:
```text
+-----------------------+-----------------------+-------------------+--------------------+---------------------+----------------------+------------------+-------------------+
| C1_agg (65 bytes)     | C2_agg (65 bytes)     | Epoch (8B uint64) | N (4B uint32)      | len_mask (2B uint16)| Bitmask (ceil(U/8)B) | ZT_MAC (32 bytes)| Hop2_MAC (32 bytes)|
+-----------------------+-----------------------+-------------------+--------------------+---------------------+----------------------+------------------+-------------------+
```

---

## 4. Synthetic Workload Measurements

Measured via `scripts/synthetic_injector.py`:

| Workload $N$ | Sensor Encrypt Rate | Aggregator Sum Rate | Bitmask Size | Hop-2 Payload | MQTT Buffer Status (512B) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **$N = 100$** | $426\text{ msg/s}$ | $758\text{ msg/s}$ | $13\text{ B}$ | $221\text{ B}$ | **PASS** (291B headroom) |
| **$N = 1,000$** | $420\text{ msg/s}$ | $761\text{ msg/s}$ | $125\text{ B}$ | $333\text{ B}$ | **PASS** (179B headroom) |
| **$N = 5,000$** | $314\text{ msg/s}$ | $538\text{ msg/s}$ | $625\text{ B}$ | $833\text{ B}$ | **OVERFLOW** (Exceeds 512B buffer) |

### Analytical Network Ceiling ($N_{\text{network}}$)
$$208 + \lceil N_{\text{universe}} / 8 \rceil \le 512 \implies \lceil N_{\text{universe}} / 8 \rceil \le 304 \implies N_{\text{network}} = \mathbf{2,432\text{ sensors}}$$
(Under the 194-byte uncompressed format: $N_{\text{network}} = \mathbf{2,544\text{ sensors}}$).

---

## 5. Deliverables & Artifacts
- `scripts/build_flash_table.py`: Fast binary flash table builder.
- `benchmarks/bsgs_table.bin`: 2.5 MB precomputed sorted table.
- `scripts/aggregator_mqtt.py`: MQTT aggregator and validation engine.
- `scripts/synthetic_injector.py`: Synthetic benchmark injector.
- `tests/test_mqtt_aggregation.py`: Integration test suite.
- Total passing tests: **75 passed in 1.18s**.

---

## 6. Git Milestone Commit
- **Commit Message:** `week8-12: Flash Tables and MQTT Aggregation`
- **Target Remote:** `private-repo: https://github.com/Mohammed-Zaahid-Yassin/final-mini-project.git` (branch `main`)

