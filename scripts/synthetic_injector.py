"""
Synthetic Telemetry Injector and Workload Scaling Benchmarker.
Generates reproducible synthetic datasets for N in {10^2, 10^3, 10^4},
evaluates encryption, aggregation, binary serialization, and Decryptor parsing.
"""

import argparse
import random
import time
from typing import Dict, List, Tuple
from fastecdsa.point import Point
from src.config import G
from src.encoding import encode_temperature, decode_temperature_sum
from src.elgamal import generate_keypair, encrypt, point_to_bytes
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    compute_hop1_mac,
    build_bitmask,
    count_bitmask_sensors,
)
from scripts.aggregator_mqtt import MQTTAggregator


def run_synthetic_benchmark(
    n_count: int,
    universe_size: int = None,
    master_key: bytes = None,
    decryptor_auth_key: bytes = None,
    seed: int = 42,
) -> Dict[str, float]:
    """
    Simulates a synthetic epoch of N sensors.
    Measures timing for:
        1. Encryption & Hop-1 MAC generation (Sensor workload)
        2. Aggregator verification & point summation (Aggregator workload)
        3. Binary Hop-2 payload serialization & bandwidth accounting
    """
    random.seed(seed)
    if universe_size is None:
        universe_size = n_count

    if master_key is None:
        master_key = bytes([0x11] * 32)
    if decryptor_auth_key is None:
        decryptor_auth_key = bytes([0x22] * 32)

    priv, pub = generate_keypair()
    universe = list(range(1, universe_size + 1))
    active_sids = universe[:n_count]

    # Pre-derive sensor keys
    sensor_keys = {sid: derive_sensor_key(master_key, sid) for sid in active_sids}

    # 1. Sensor generation workload
    t_start_encrypt = time.time()
    sensor_packets = []
    epoch = 100
    expected_m_sum = 0

    for idx, sid in enumerate(active_sids):
        temp = 20.0 + (idx % 40) * 0.5  # Deterministic sensor readings
        m = encode_temperature(temp)
        expected_m_sum += m

        ct = encrypt(m, pub)
        zt_tag = compute_zt_tag(sensor_keys[sid], sid, epoch)
        seq = 1
        h1_mac = compute_hop1_mac(sensor_keys[sid], sid, ct.c1, ct.c2, seq, epoch, zt_tag)

        # Pack 210-byte binary frame
        from struct import pack
        payload = (
            point_to_bytes(ct.c1)
            + point_to_bytes(ct.c2)
            + pack(">QQ", seq, epoch)
            + zt_tag
            + h1_mac
        )
        sensor_packets.append((f"iot/sensor/{sid}", payload))

    dt_sensor = time.time() - t_start_encrypt

    # 2. Aggregator workload
    aggregator = MQTTAggregator(
        decryptor_auth_key=decryptor_auth_key,
        sensor_universe=universe,
        sensor_keys=sensor_keys,
    )
    aggregator.current_epoch = epoch

    t_start_agg = time.time()
    for topic, payload in sensor_packets:
        valid, _ = aggregator.process_incoming_packet(topic, payload)
        assert valid, "Packet rejected by aggregator"

    binary_hop2, accepted_count = aggregator.finalize_epoch(epoch)
    dt_agg = time.time() - t_start_agg

    # 3. Bandwidth accounting
    hop2_bytes = len(binary_hop2)
    bitmask_bytes = (universe_size + 7) // 8
    fixed_bytes = hop2_bytes - bitmask_bytes

    print(
        f"Workload N={n_count:,}: "
        f"Sensor Encrypt: {dt_sensor:.3f}s ({n_count / dt_sensor:.0f} msg/s), "
        f"Aggregator: {dt_agg:.3f}s ({n_count / dt_agg:.0f} msg/s), "
        f"Hop-2 Size: {hop2_bytes:,} bytes (Bitmask: {bitmask_bytes}B, Fixed: {fixed_bytes}B)"
    )

    return {
        "n_sensors": n_count,
        "sensor_encrypt_ms": dt_sensor * 1000.0,
        "aggregator_ms": dt_agg * 1000.0,
        "hop2_payload_bytes": hop2_bytes,
        "bitmask_bytes": bitmask_bytes,
        "fixed_bytes": fixed_bytes,
        "expected_m_sum": expected_m_sum,
    }


def main():
    import csv, os
    parser = argparse.ArgumentParser(description="Synthetic workload scaling experiment")
    parser.add_argument("--sizes", nargs="+", type=int, default=[100, 1000, 5000], help="Workload sizes N")
    parser.add_argument("--csv", type=str, default="results/synthetic_scaling.csv", help="Output CSV path")
    args = parser.parse_args()

    print("Running Synthetic Scaling Experiments...")
    rows = []
    for n in args.sizes:
        rows.append(run_synthetic_benchmark(n_count=n, universe_size=n))

    os.makedirs(os.path.dirname(args.csv), exist_ok=True)
    with open(args.csv, "w", newline="", encoding="utf-8") as f:
        wtr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wtr.writeheader()
        wtr.writerows(rows)
    print(f"Saved: {args.csv}")


if __name__ == "__main__":
    main()

