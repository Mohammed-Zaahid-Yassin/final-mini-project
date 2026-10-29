# ESP32 Resource Budget and Memory Allocation Limits

This document establishes the hardware resource boundaries, partition allocations, and static/dynamic memory limits for the ESP32 Decryptor and Sensor nodes.

---

## 1. Hardware Specification
- **SoC:** Espressif ESP32 (Xtensa Dual-Core 32-bit LX6, 240 MHz)
- **Physical SRAM:** 520 KB
  - ROM / IRAM Reserved: ~128 KB
  - Usable Internal DRAM (Heap + Static): ~320 KB
  - External PSRAM: Not assumed (system must operate strictly within internal SRAM)
- **SPI Flash:** 4 MB (Quad SPI, 40/80 MHz)
- **Radio:** 2.4 GHz 802.11b/g/n Wi-Fi + BLE 4.2

---

## 2. Flash Partition Layout (`partitions.csv`)

| Name | Type | SubType | Offset | Size | Flags | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `nvs` | data | nvs | `0x009000` | `0x006000` (24 KB) | | Non-Volatile Storage (Wi-Fi credentials, config) |
| `phy_init` | data | phy | `0x00f000` | `0x001000` (4 KB) | | Radio calibration parameters |
| `factory` | app | factory | `0x010000` | `0x100000` (1 MB) | | Application firmware (ESP-IDF, Mbed TLS, MQTT) |
| `bsgs_data` | data | undefined | `0x110000` | `0x280000` (2.5 MB) | readonly | Precomputed sorted BSGS table (208,333 entries @ 12B) |
| `storage` | data | spiffs | `0x390000` | `0x060000` (384 KB) | | Local logs and scratch storage |
| **Total** | | | | **4.0 MB** | | |

---

## 3. Decryptor Node SRAM & Heap Budget

Total Usable DRAM: **~320 KB**

| Subsystem | Allocation Type | Limit | Rationale |
| :--- | :--- | :--- | :--- |
| **FreeRTOS Kernel & Core-0 Tasks** | Static / System | 32 KB | Dual-core scheduling, timer daemon, idle tasks |
| **Wi-Fi & TCP/IP (LwIP) Stack** | Static / Dynamic | 64 KB | Network buffers, packet queues, sockets |
| **MQTT Client (PubSubClient)** | Dynamic | 8 KB | Static packet buffer (512 bytes) + connection state |
| **Crypto Task Stack (Core-1)** | Dedicated Stack | 16 KB | Execution stack for scalar mult and Kangaroo walks |
| **Mbed TLS Working Memory** | Dynamic Heap | 32 KB | MPI contexts, P-256 group structures, SHA contexts |
| **Kangaroo DP Table (`dp_record_t`)** | Static Heap | 16 KB | Exactly 1,024 entries @ 16 bytes each |
| **Decrypt-Each RAM Lookup Table** | Static Const RAM | 14 KB | Exactly 1,201 entries @ 12 bytes each |
| **Safety Margin / Free Internal Heap** | Dynamic Headroom | ~138 KB | Preserved to guarantee no dynamic allocation failures |

---

## 4. Analytical Capacity Ceilings

### 4.1 Compute Ceiling ($N_{\text{compute}}$)
- Decrypt-Each: $T_{\text{individual}} \approx N \times 14.4\text{ ms}$.
- Bounded ECDLP (BSGS / Kangaroo): $T_{\text{agg}} \approx N(2 \cdot T_{\text{HMAC}} + T_{\text{XOR}}) + T_{\text{DLP}}(1200N + 1)$.
- Evaluated against 1 s, 60 s, and 1 h latency budgets.

### 4.2 Memory Ceiling ($N_{\text{memory}}$)
- Dedicated Flash Partition: 2.5 MB ($2,621,440$ bytes).
- At 12 bytes per entry (8-byte fingerprint + 4-byte index):
  $$m = \lfloor 2,500,000 / 12 \rfloor = 208,333\text{ entries}$$
  $$W_{\text{max}} = m^2 \approx 4.34 \times 10^{10} \implies N_{\text{memory}} = \left\lfloor \frac{W_{\text{max}} - 1}{1200} \right\rfloor \approx 3.61 \times 10^7\text{ sensors}$$

### 4.3 Network Buffer Ceiling ($N_{\text{network}}$)
- Decryptor MQTT Buffer: 512 bytes (`PubSubClient::setBufferSize(512)`).
- Payload structure:
  - Aggregate Ciphertext ($C_{1,\text{agg}}, C_{2,\text{agg}}$ uncompressed SEC1): 130 bytes
  - Zero-Trust Aggregate Tag ($\text{MAC}_{\text{agg}}$): 32 bytes
  - Epoch (8 bytes) + Count $N$ (4 bytes) + Metadata framing (20 bytes): 32 bytes
  - Fixed Overhead: $B_{\text{fixed}} = 194$ bytes.
- Bitmask capacity:
  $$194 + \lceil N_{\text{universe}} / 8 \rceil \le 512 \implies \lceil N_{\text{universe}} / 8 \rceil \le 318\text{ bytes} \implies N_{\text{network}} = \mathbf{2,544\text{ sensors}}$$

---

## 5. System Invariants
1. Dynamic allocations during cryptographic search are strictly prohibited.
2. The Task Watchdog Timer (`TWDT`) must be serviced every 1,024 steps to prevent CPU starvation.
3. Every search operation is bound by a deterministic step cap $S_{\text{max}} = 4\sqrt{W}$.

