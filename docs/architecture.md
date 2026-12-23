# System Architecture: Privacy-Preserving IoT Telemetry Aggregation

## 1. Architectural Overview

This research project benchmarks bounded discrete logarithm recovery for privacy-preserving IoT sensor aggregation. In large-scale IoT deployments (e.g., smart agriculture, smart cities, environmental monitoring), battery-constrained microcontrollers like the ESP32 periodically transmit telemetry to an edge aggregator.

The system is organized into a three-tier logical hierarchy:

```
[ Tier 1: Sensor Nodes ]  ===( Hop-1: Authenticated Ciphertext )===>  [ Tier 2: Untrusted Aggregator ]
                                                                                   ||
                                                                          ( Hop-2: Authenticated
                                                                            Aggregate Packet )
                                                                                   ||
                                                                                   v
                                                                      [ Tier 3: Trusted Decryptor ]
```

![Diagram A: Overall Architecture](figures/diagram_a_architecture.png)

## 1.1 Data Flow

The end-to-end data flow starts at the sensor, crosses the untrusted MQTT aggregator, and ends at the trusted decryptor. Authentication checks occur before aggregation, and aggregate authentication occurs again before recovery.

```mermaid
flowchart TD
    A["Temperature sensor T"] --> B{"Reading within [-40°C, 80°C]?"}
    B -->|No| X["Reject reading"]
    B -->|Yes| C["Fixed-point encode<br/>M = round((T + 50) × 10)"]
    C --> D["ElGamal encrypt<br/>C1 = rG, C2 = MG + rY"]
    D --> E["Create and publish Hop-1 packet<br/>C1, C2, Seq, Epoch, ZT tag, MAC"]
    E --> F{"Aggregator verifies<br/>identity, epoch, sequence, MAC"}
    F -->|Invalid| I["Drop packet"]
    F -->|Valid| G["Homomorphic aggregate<br/>C1agg = ΣC1i, C2agg = ΣC2i"]
    F -->|Valid| H["Build metadata<br/>N, bitmask, XOR ZT-MAC"]
    G --> J["Authenticate and publish Hop-2 packet"]
    H --> J
    J --> K{"Decryptor verifies<br/>Hop-2 MAC, epoch, quorum, bitmask"}
    K -->|Invalid| L["Reject aggregate"]
    K -->|Valid| M["Unmask<br/>P = C2agg - xC1agg = MsumG"]
    M --> N["Shift baseline<br/>Pshifted = P - 100NG"]
    N --> O{"Pshifted = infinity?"}
    O -->|Yes| P["Msum = 100N<br/>Average = -40°C"]
    O -->|No| Q["Recover bounded discrete log<br/>BSGS or Pollard Kangaroo"]
    Q --> R["Compute aggregate average temperature"]

    classDef sensor fill:#e1f5fe,stroke:#0288d1,stroke-width:2px;
    classDef aggregator fill:#fff3e0,stroke:#f57c00,stroke-width:2px;
    classDef decryptor fill:#e8f5e9,stroke:#388e3c,stroke-width:2px;
    classDef reject fill:#ffebee,stroke:#c62828,stroke-width:2px;
    class A,B,C,D,E sensor;
    class F,G,H,I,J aggregator;
    class K,L,M,N,O,P,Q,R decryptor;
    class X,I,L reject;
```

The editable Mermaid source is available in [diagram_e_data_flow.mmd](figures/diagram_e_data_flow.mmd).

---

## 2. Component Specifications

### 2.1 Tier 1: Simulated Sensor Nodes (Python Reference)

Each simulated sensor node represents a telemetry endpoint generating readings in software (temperature preset $T \in [-40.0^\circ\text{C}, 80.0^\circ\text{C}]$, or configurable wider domains via `src/domain_mapping.py`).

- **Fixed-Point Encoding:** Converts decimal temperature into a positive integer scalar:
  $$M = \text{round\_away\_from\_zero}((T + 50.0) \times 10.0) \in [100, 1300]$$
- **Lifted ElGamal Encryption:** Samples fresh ephemeral scalar $r \in [1, q-1]$ using OS CSPRNG (`secrets`) and computes:
  $$C_1 = r \cdot G, \quad C_2 = M \cdot G + r \cdot Y$$
- **Layer 1 Zero-Trust Participation Tag:**
  $$T_i = \text{HMAC-SHA256}(K_i, \text{pack}_{>I}(\text{sid}_i) \parallel \text{pack}_{>Q}(\text{Epoch}))$$
- **Layer 2 Hop-1 Message Authentication:** Signs the canonical payload with sensor key $K_i$ using HMAC-SHA256:
  $$\text{MAC}_1 = \text{HMAC-SHA256}(K_i, \text{Domain}_1 \parallel \text{pack}_{>I}(\text{sid}_i) \parallel C_1 \parallel C_2 \parallel \text{pack}_{>Q}(\text{Seq}) \parallel \text{pack}_{>Q}(\text{Epoch}) \parallel T_i)$$
- **State Maintained:** Strictly monotonic sequence counter $\text{Seq}_i$.

### 2.2 Tier 2: Untrusted Aggregator (Edge Gateway / Broker)

The aggregator acts as an intermediate broker (`scripts/aggregator_mqtt.py` / `src/protocol.py`) that collects telemetry across a network epoch.

- **Trust Posture:** Untrusted with respect to data confidentiality. The aggregator possesses neither the decryption private key $x$ nor individual sensor readings $M_i$.
- **Hop-1 Verification:** Validates incoming sensor packets:
  1. Sensor identity enrollment verification.
  2. Epoch freshness check ($\text{Epoch} == \text{CurrentEpoch}$).
  3. Replay protection ($\text{Seq} > \text{last\_seq}[\text{sensor\_id}]$) and per-epoch duplicate rejection (mitigating XOR cancellation $A \oplus A = 0$).
  4. Constant-time HMAC comparison using `hmac.compare_digest()`.
- **Homomorphic Ciphertext Aggregation:** Performs elliptic curve point addition blindly:
  $$C_{1, \text{agg}} = \sum_{i=1}^N C_{1, i}, \quad C_{2, \text{agg}} = \sum_{i=1}^N C_{2, i}$$
- **Metadata Generation:**
  - Active count $N$ of participating sensors.
  - Participation Bitmask: Bytearray of length $\lceil U / 8 \rceil$ indicating active sensors in universe $U$.
  - Aggregate XOR Participation Tag: $\text{MAC}_{\text{agg}} = \bigoplus_{i \in \text{Active}} T_i$ (32 bytes).
- **Hop-2 Message Authentication:** Authenticates aggregate payload for the Decryptor:
  $$\text{MAC}_2 = \text{HMAC-SHA256}(K_{\text{decryptor}}, \text{Domain}_2 \parallel C_{1, \text{agg}} \parallel C_{2, \text{agg}} \parallel N \parallel \text{Epoch} \parallel \text{len}(\text{Bitmask}) \parallel \text{Bitmask} \parallel \text{MAC}_{\text{agg}})$$

### 2.3 Tier 3: Trusted Decryptor (Central Sink / Institution)

The decryptor represents the authorized recipient possessing the master private key $x$ and master symmetric key $K_{\text{master}}$.

- **Hop-2 Verification & Metadata Audit:**
  1. Constant-time Hop-2 HMAC check with $K_{\text{decryptor}}$.
  2. Epoch monotonicity ($\text{Epoch} \ge \text{last\_seen\_epoch}$).
  3. Bitmask consistency: $\text{HammingWeight}(\text{Bitmask}) == N$.
  4. Quorum validation: $N_{\min} \le N \le N_{\max}$ ($k=5$, $N_{\max}=2,432$ for a 512-byte payload budget excluding MQTT overhead).
  5. Zero-Trust XOR-MAC reconstruction ($\bigoplus T_i \stackrel{?}{=} \text{MAC}_{\text{agg}}$). **Security Note:** Because $T_i$ covers only `sensor_id` and `epoch`, passing XOR-MAC verification helps detect un-submitted claimed sensor identities if the aggregator lacks $K_i$, **but does not cover ciphertexts and does not prove aggregate arithmetic correctness**.
- **Decryption Unmasking:** Computes the decrypted elliptic curve point:
  $$P = C_{2, \text{agg}} - x \cdot C_{1, \text{agg}} = \left(\sum_{i=1}^N M_i\right) \cdot G$$
- **Interval Shifting (Baseline Correction):** Narrowing the discrete log search interval by subtracting the minimum baseline $(100 \cdot N) \cdot G$:
  $$P_{\text{shifted}} = P - (100 \cdot N) \cdot G = \left(M_{\text{sum}} - 100 \cdot N\right) \cdot G = k \cdot G$$
- **Edge-Case Detection:** If $P_{\text{shifted}} == \mathcal{O}$ (Point at Infinity), immediately short-circuits recovery to $M_{\text{sum}} = 100 \cdot N$, yielding $T_{\text{avg}} = -40.0^\circ\text{C}$ with zero search steps.
- **Bounded ECDLP Plaintext Recovery:** Recovers $k \in [0, 1200N]$ via BSGS (`src/bsgs.py`, mmap'd `benchmarks/bsgs_table.bin`) or Pollard's Kangaroo (`src/kangaroo.py`, default cap $8\lceil\sqrt{W}\rceil$).

---

## 3. Binary Protocol Packet Formats (`scripts/aggregator_mqtt.py`)

### 3.1 Binary Hop-1 Sensor Packet (Fixed 210 Bytes)

| Field | Size | Encoding / Type | Description |
|---|---|---|---|
| $C_1$ | 65 bytes | SEC1 uncompressed | Ephemeral blinding point $r \cdot G$ |
| $C_2$ | 65 bytes | SEC1 uncompressed | Masked message point $M \cdot G + r \cdot Y$ |
| Sequence Number | 8 bytes | uint64 big-endian | Monotonically increasing per-sensor counter |
| Epoch Identifier | 8 bytes | uint64 big-endian | Time window index |
| Zero-Trust Tag ($T_i$) | 32 bytes | Binary | $\text{HMAC-SHA256}(K_i, \text{sid}_i \parallel \text{Epoch})$ |
| Hop-1 MAC | 32 bytes | Binary | $\text{HMAC-SHA256}(K_i, \text{Domain}_1 \parallel \text{sid}_i \parallel C_1 \parallel C_2 \parallel \text{Seq} \parallel \text{Epoch} \parallel T_i)$ |

**Total binary Hop-1 frame = 210 bytes** (constant regardless of plaintext bit-width). Note: Sensor ID is extracted from MQTT topic `iot/sensor/<id>`.

### 3.2 Binary Hop-2 Aggregate Packet ($208 + \lceil U / 8 \rceil$ Bytes)

| Field | Size | Encoding / Type | Description |
|---|---|---|---|
| $C_{1, \text{agg}}$ | 65 bytes | SEC1 uncompressed | Homomorphically aggregated $C_1$ points |
| $C_{2, \text{agg}}$ | 65 bytes | SEC1 uncompressed | Homomorphically aggregated $C_2$ points |
| Epoch Identifier | 8 bytes | uint64 big-endian | Time window index |
| Sensor Count $N$ | 4 bytes | uint32 big-endian | Count of accepted contributing sensors |
| Bitmask Length | 2 bytes | uint16 big-endian | Byte length $B = \lceil U / 8 \rceil$ of bitmask |
| Participation Bitmask | $B$ bytes | Binary bitfield | Active sensor flags ($i$-th bit = 1 if sensor $i$ reported) |
| Zero-Trust XOR-MAC ($\text{MAC}_{\text{agg}}$) | 32 bytes | Binary | $\bigoplus_{i \in \text{Active}} T_i$ |
| Hop-2 MAC | 32 bytes | Binary | HMAC-SHA256 authentication tag over the entire frame |

**Total binary Hop-2 frame = $208 + \lceil U / 8 \rceil$ bytes.** At a 512-byte payload budget (excluding MQTT topic strings and MQTT fixed/variable headers), $\lceil U/8 \rceil \le 304$ allows at most **2,432 sensor identities** (pure frame-size arithmetic, not a network test).

---

## 4. Security Domain Separation

```
[ Sensor 1 (Key K_1) ] ---> \
[ Sensor 2 (Key K_2) ] --->  |--> [ Aggregator ] ===( Key K_decryptor )===> [ Decryptor (Private Key x) ]
[ Sensor 3 (Key K_3) ] ---> /
```

1. **Independent Sensor Keys:** Each sensor possesses a distinct symmetric key $K_i$. Compromising Sensor 1 does not compromise Sensor 2 or allow forging telemetry under Sensor 2's identity.
2. **Aggregator Domain Separation:** The aggregator signs Hop-2 with $K_{\text{decryptor}}$. Sensor keys cannot authenticate Hop-2 aggregates, and the decryptor key cannot verify Hop-1 packets.
3. **Master Key Isolation:** Only the Decryptor holds the elliptic curve scalar private key $x$. Neither the Aggregator nor the Sensor nodes have access to $x$.
