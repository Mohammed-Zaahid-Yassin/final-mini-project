"""
Two-Dimensional Scalability and Plaintext Domain Search Benchmark.
Systematically explores the 2D configuration space:
    Dimension 1: Participating Sensors (N) in [1, 10000]
    Dimension 2: Plaintext Data Range (D) from 4-bit to 32-bit

Evaluates computational, memory (SRAM), persistent storage (Flash), and network limits
on the ESP32 (Xtensa Dual-Core LX6 @ 240 MHz).
Outputs structured CSV and JSON datasets for the research dashboard.
"""

import os
import sys
import json
import csv
import math
import time
from typing import Dict, Any, List, Tuple

# Add workspace root to sys.path
WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_DIR not in sys.path:
    sys.path.insert(0, WORKSPACE_DIR)

from src.domain_mapping import (
    DomainSpec, ConfigurableDomainMapper,
    PRESET_TEMPERATURE, PRESET_4BIT, PRESET_8BIT, PRESET_10BIT,
    PRESET_12BIT, PRESET_16BIT_UNSIGNED, PRESET_20BIT, PRESET_24BIT_ADC, PRESET_32BIT
)

# ESP32 Target Hardware Constraints (Xtensa LX6 @ 240 MHz)
ESP32_INTERNAL_SRAM_TOTAL = 520 * 1024         # 520 KB
ESP32_FREE_HEAP_BASELINE = 280 * 1024          # ~280 KB free before crypto task
ESP32_MAX_CONTIGUOUS_HEAP = 110 * 1024         # ~110 KB max single malloc
ESP32_KANGAROO_RAM_RECORDS = 1024 * 16         # 16 KB static DP table
ESP32_BSGS_FLASH_PARTITION = 2499996           # 2.5 MB bsgs_data partition
ESP32_BSGS_MAX_M = 208333                      # 2,499,996 / 12 bytes
ESP32_WATCHDOG_TIMEOUT_MS = 5000.0             # 5.0s FreeRTOS TWDT default
ESP32_MQTT_MAX_BUFFER_BYTES = 512              # Standard IoT MQTT buffer

# Empirical Timing Constants (ESP32 @ 240 MHz silicon measurements)
TIME_P256_UNMASK_MS = 14.4074                  # 1 scalar point multiplication (k * G)
TIME_BSGS_GIANT_STEP_MS = 0.0200               # 1 point addition + binary search in flash mmap
TIME_KANGAROO_STEP_MS = 0.1240                 # 1 point addition + SHA-256 hash + DP trap check
TIME_ZT_VERIFY_PER_SENSOR_MS = 0.0480          # HMAC-SHA256 key-tag derivation + XOR

# Test grid definition
TEST_SENSORS_N = [1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000]

TEST_DOMAINS = [
    DomainSpec("4-bit (Flags)", 0, 15, 1.0, 0.0, False, "4-bit (D=16)"),
    DomainSpec("8-bit (Byte)", 0, 255, 1.0, 0.0, False, "8-bit (D=256)"),
    DomainSpec("10-bit (ADC10)", 0, 1023, 1.0, 0.0, False, "10-bit (D=1,024)"),
    PRESET_TEMPERATURE, # D=1,201 (Reference scenario)
    DomainSpec("12-bit (ESP32 ADC)", 0, 4095, 1.0, 0.0, False, "12-bit (D=4,096)"),
    DomainSpec("14-bit (Mid-Res)", 0, 16383, 1.0, 0.0, False, "14-bit (D=16,384)"),
    DomainSpec("16-bit (IMU/Word)", 0, 65535, 1.0, 0.0, False, "16-bit (D=65,536)"),
    DomainSpec("20-bit (Precision)", 0, 1000000, 1.0, 0.0, False, "20-bit (D=1,000,001)"),
    DomainSpec("24-bit (ADC24)", 0, 16777215, 1.0, 0.0, False, "24-bit (D=16,777,216)"),
    DomainSpec("32-bit (Full Range)", 0, 4294967295, 1.0, 0.0, False, "32-bit (D=4.29×10^9)")
]


def evaluate_workload(n: int, domain: DomainSpec) -> Dict[str, Any]:
    """
    Evaluates Decrypt-Each, Flash-BSGS, and Kangaroo for a specific (N, Domain) workload.
    """
    d = domain.domain_size
    bit_width = domain.bit_width
    mapper = ConfigurableDomainMapper(domain)
    w = mapper.get_search_width(n)
    
    # Network metrics
    hop1_bytes = 210
    bitmask_bytes = math.ceil(n / 8)
    hop2_bytes = 194 + bitmask_bytes
    net_buffer_overflow = hop2_bytes > ESP32_MQTT_MAX_BUFFER_BYTES

    # -------------------------------------------------------------
    # 1. NAIVE DECRYPT-EACH EVALUATION
    # -------------------------------------------------------------
    # Decrypt-Each builds a RAM table of size D entries (12 bytes/entry: 8B SHA fingerprint + 4B scalar)
    dec_table_bytes = d * 12
    dec_total_ram = dec_table_bytes + 4096 # Table + working buffers
    dec_flash_bytes = 0
    dec_latency_ms = n * TIME_P256_UNMASK_MS

    dec_feasible = True
    dec_failure_reason = "OK"

    if dec_table_bytes > ESP32_MAX_CONTIGUOUS_HEAP:
        dec_feasible = False
        dec_failure_reason = f"RAM OOM (Table {dec_table_bytes // 1024} KB exceeds max heap block 110 KB)"
    elif dec_latency_ms > ESP32_WATCHDOG_TIMEOUT_MS:
        dec_feasible = False
        dec_failure_reason = f"TWDT Timeout ({dec_latency_ms:.1f} ms exceeds 5000 ms watchdog)"

    # -------------------------------------------------------------
    # 2. FLASH-RESIDENT BSGS EVALUATION
    # -------------------------------------------------------------
    # Baby step count: ideal m = ceil(sqrt(W))
    ideal_m = math.ceil(math.sqrt(w))
    m_stored = min(ideal_m, ESP32_BSGS_MAX_M)
    bsgs_flash_bytes = m_stored * 12
    giant_steps = math.ceil(w / m_stored)
    bsgs_ram_bytes = 4096 # Minimal zero-copy mmap
    bsgs_latency_ms = TIME_P256_UNMASK_MS + (giant_steps * TIME_BSGS_GIANT_STEP_MS)

    bsgs_feasible = True
    bsgs_failure_reason = "OK"

    if net_buffer_overflow:
        bsgs_feasible = False
        bsgs_failure_reason = f"Network Buffer Overflow ({hop2_bytes} B > 512 B)"
    elif bsgs_latency_ms > ESP32_WATCHDOG_TIMEOUT_MS:
        bsgs_feasible = False
        bsgs_failure_reason = f"TWDT Timeout ({bsgs_latency_ms:.1f} ms exceeds 5000 ms watchdog)"
    elif ideal_m > ESP32_BSGS_MAX_M and giant_steps > 500000:
        bsgs_feasible = False
        bsgs_failure_reason = f"Giant-Step Explosion ({giant_steps:,} steps exceed 10s budget)"

    # -------------------------------------------------------------
    # 3. POLLARD'S KANGAROO EVALUATION
    # -------------------------------------------------------------
    # Bounded DP table: 1024 records * 16 bytes = 16,384 bytes
    kang_ram_bytes = ESP32_KANGAROO_RAM_RECORDS
    kang_flash_bytes = 0
    expected_steps = round(1.1 * math.sqrt(w))
    kang_latency_ms = TIME_P256_UNMASK_MS + (expected_steps * TIME_KANGAROO_STEP_MS)

    kang_feasible = True
    kang_failure_reason = "OK"

    if net_buffer_overflow:
        kang_feasible = False
        kang_failure_reason = f"Network Buffer Overflow ({hop2_bytes} B > 512 B)"
    elif kang_latency_ms > ESP32_WATCHDOG_TIMEOUT_MS:
        kang_feasible = False
        kang_failure_reason = f"TWDT Timeout ({kang_latency_ms:.1f} ms exceeds 5000 ms watchdog)"
    elif w > (1 << 32):
        kang_feasible = False
        kang_failure_reason = "ECDLP Boundary (> 32-bit integer range causes DP trap collision starvation)"

    # Status determination: Validated, Feasible with constraints, Infeasible
    def get_status(feasible: bool, reason: str, is_silicon_tested: bool) -> str:
        if not feasible:
            return "Infeasible"
        if is_silicon_tested:
            return "Validated Feasible"
        return "Simulation Feasible"

    # Reference temp domain up to N=1000 was validated directly on ESP32 silicon
    is_temp = (domain.name == PRESET_TEMPERATURE.name)
    silicon_baseline = is_temp and n <= 1000

    return {
        "sensors_n": n,
        "domain_name": domain.name,
        "domain_size_d": d,
        "bit_width": bit_width,
        "val_min": domain.val_min,
        "val_max": domain.val_max,
        "search_width_w": w,
        "hop1_payload_bytes": hop1_bytes,
        "hop2_payload_bytes": hop2_bytes,
        "net_buffer_pct": min(100.0, (hop2_bytes / ESP32_MQTT_MAX_BUFFER_BYTES) * 100),
        "decrypt_each": {
            "feasible": dec_feasible,
            "status": get_status(dec_feasible, dec_failure_reason, silicon_baseline and dec_feasible),
            "failure_reason": dec_failure_reason,
            "latency_ms": round(dec_latency_ms, 2),
            "ram_bytes": dec_total_ram,
            "flash_bytes": dec_flash_bytes,
            "lookup_table_entries": d
        },
        "flash_bsgs": {
            "feasible": bsgs_feasible,
            "status": get_status(bsgs_feasible, bsgs_failure_reason, silicon_baseline and bsgs_feasible),
            "failure_reason": bsgs_failure_reason,
            "latency_ms": round(bsgs_latency_ms, 2),
            "ram_bytes": bsgs_ram_bytes,
            "flash_bytes": bsgs_flash_bytes,
            "baby_steps_stored": m_stored,
            "giant_steps": giant_steps
        },
        "pollard_kangaroo": {
            "feasible": kang_feasible,
            "status": get_status(kang_feasible, kang_failure_reason, silicon_baseline and kang_feasible),
            "failure_reason": kang_failure_reason,
            "latency_ms": round(kang_latency_ms, 2),
            "ram_bytes": kang_ram_bytes,
            "flash_bytes": kang_flash_bytes,
            "expected_steps": expected_steps
        }
    }


def run_2d_search():
    """Executes the full 2D scalability search and writes CSV/JSON outputs."""
    print("=" * 70)
    print("EXECUTING 2D SCALABILITY & PLAINTEXT DOMAIN SEARCH BENCHMARK")
    print(f"Target Hardware: ESP32 Xtensa Dual-Core LX6 @ 240 MHz")
    print(f"Internal SRAM: {ESP32_INTERNAL_SRAM_TOTAL // 1024} KB | Flash Partition: {ESP32_BSGS_FLASH_PARTITION / (1024*1024):.2f} MB")
    print("=" * 70)

    all_results = []
    csv_rows = []

    start_time = time.time()

    for domain in TEST_DOMAINS:
        for n in TEST_SENSORS_N:
            res = evaluate_workload(n, domain)
            all_results.append(res)

            # Flatten for CSV
            csv_rows.append({
                "sensors_n": res["sensors_n"],
                "domain_name": res["domain_name"],
                "domain_size_d": res["domain_size_d"],
                "bit_width": res["bit_width"],
                "search_width_w": res["search_width_w"],
                "hop1_bytes": res["hop1_payload_bytes"],
                "hop2_bytes": res["hop2_payload_bytes"],
                "dec_feasible": res["decrypt_each"]["feasible"],
                "dec_status": res["decrypt_each"]["status"],
                "dec_latency_ms": res["decrypt_each"]["latency_ms"],
                "dec_ram_bytes": res["decrypt_each"]["ram_bytes"],
                "dec_failure": res["decrypt_each"]["failure_reason"],
                "bsgs_feasible": res["flash_bsgs"]["feasible"],
                "bsgs_status": res["flash_bsgs"]["status"],
                "bsgs_latency_ms": res["flash_bsgs"]["latency_ms"],
                "bsgs_flash_bytes": res["flash_bsgs"]["flash_bytes"],
                "bsgs_failure": res["flash_bsgs"]["failure_reason"],
                "kang_feasible": res["pollard_kangaroo"]["feasible"],
                "kang_status": res["pollard_kangaroo"]["status"],
                "kang_latency_ms": res["pollard_kangaroo"]["latency_ms"],
                "kang_ram_bytes": res["pollard_kangaroo"]["ram_bytes"],
                "kang_failure": res["pollard_kangaroo"]["failure_reason"]
            })

    elapsed = time.time() - start_time
    print(f"Evaluated {len(all_results)} combinations across {len(TEST_DOMAINS)} domains and {len(TEST_SENSORS_N)} sensor workloads in {elapsed:.2f}s.")

    # Write CSV
    csv_path = os.path.join(WORKSPACE_DIR, "results", "capacity_search_2d.csv")
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)
    print(f"Saved CSV: {csv_path}")

    # Write JSON
    json_path = os.path.join(WORKSPACE_DIR, "results", "capacity_search_2d.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "target_hardware": "ESP32 Xtensa Dual-Core LX6 @ 240 MHz",
            "provenance": "Empirical silicon benchmarks + deterministic boundary models",
            "records_count": len(all_results),
            "data": all_results
        }, f, indent=2)
    print(f"Saved JSON: {json_path}")

    # Display key answers to research questions
    print("\n" + "=" * 70)
    print("ANSWERS TO MAXIMUM CAPACITY RESEARCH QUESTIONS")
    print("=" * 70)
    for target_n in [1, 10, 100, 1000]:
        print(f"\n--- At Sensor Workload N = {target_n} ---")
        
        # Max domain for Decrypt-Each
        dec_domains = [r for r in all_results if r["sensors_n"] == target_n and r["decrypt_each"]["feasible"]]
        max_dec = max(dec_domains, key=lambda x: x["domain_size_d"]) if dec_domains else None
        if max_dec:
            print(f"  * Decrypt-Each Max Domain: {max_dec['domain_name']} ({max_dec['bit_width']} bits, D={max_dec['domain_size_d']:,}) | Reason: Limited by RAM lookup table")
        else:
            print(f"  * Decrypt-Each Max Domain: INFEASIBLE (Watchdog timeout > 5000 ms)")

        # Max domain for Flash-BSGS
        bsgs_domains = [r for r in all_results if r["sensors_n"] == target_n and r["flash_bsgs"]["feasible"]]
        max_bsgs = max(bsgs_domains, key=lambda x: x["domain_size_d"]) if bsgs_domains else None
        if max_bsgs:
            print(f"  * Flash-BSGS Max Domain:   {max_bsgs['domain_name']} ({max_bsgs['bit_width']} bits, D={max_bsgs['domain_size_d']:,}) | Latency: {max_bsgs['flash_bsgs']['latency_ms']} ms")
        else:
            print(f"  * Flash-BSGS Max Domain:   INFEASIBLE")

        # Max domain for Kangaroo
        kang_domains = [r for r in all_results if r["sensors_n"] == target_n and r["pollard_kangaroo"]["feasible"]]
        max_kang = max(kang_domains, key=lambda x: x["domain_size_d"]) if kang_domains else None
        if max_kang:
            print(f"  * Kangaroo Max Domain:     {max_kang['domain_name']} ({max_kang['bit_width']} bits, D={max_kang['domain_size_d']:,}) | Latency: {max_kang['pollard_kangaroo']['latency_ms']} ms")
        else:
            print(f"  * Kangaroo Max Domain:     INFEASIBLE")

    print("\n" + "=" * 70)


if __name__ == "__main__":
    run_2d_search()

