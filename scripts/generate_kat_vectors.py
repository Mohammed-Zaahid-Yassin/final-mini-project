"""
Generates 20 deterministic Known-Answer Test (KAT) vectors for C/ESP32 validation.
Uses fixed seeds, fixed private key, and explicit ephemeral scalars r for reproducible testing.
"""

import json
import os
from fastecdsa.point import Point
from src.config import G, CURVE_ORDER
from src.encoding import encode_temperature, decode_temperature_sum
from src.elgamal import encrypt, point_to_bytes
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    xor_tags,
    build_bitmask,
    compute_hop1_mac,
    compute_hop2_mac,
)
from src.aggregation import aggregate_ciphertexts, decrypt_aggregate_point, apply_interval_shift


def generate_kat_vectors(output_path: str = "tests/kat_vectors.json"):
    # Fixed deterministic master keys for KATs
    master_key = bytes([0xAA] * 32)
    decryptor_auth_key = bytes([0xBB] * 32)
    # Fixed private key x
    priv_key = 0x1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF
    pub_key = priv_key * G

    vectors = []

    # 20 distinct scenarios:
    # 0: Single sensor min boundary (-40.0°C)
    # 1: Single sensor max boundary (80.0°C)
    # 2: Single sensor room temp (25.0°C)
    # 3-6: 5-sensor clusters with various temperatures
    # 7-10: 8-sensor clusters
    # 11-14: 10-sensor clusters
    # 15: All-min 10-sensor (Point at Infinity edge case)
    # 16: All-max 10-sensor
    # 17-19: Mixed boundary & precision tests

    test_configs = [
        {"desc": "Single sensor -40.0C min bound", "temps": [-40.0], "epoch": 1},
        {"desc": "Single sensor +80.0C max bound", "temps": [80.0], "epoch": 1},
        {"desc": "Single sensor 25.0C nominal", "temps": [25.0], "epoch": 2},
        {"desc": "5 sensors uniform 20.0C", "temps": [20.0] * 5, "epoch": 3},
        {"desc": "5 sensors stepping 10C to 50C", "temps": [10.0, 20.0, 30.0, 40.0, 50.0], "epoch": 4},
        {"desc": "5 sensors sub-zero range", "temps": [-30.0, -20.0, -10.0, -5.0, -1.0], "epoch": 5},
        {"desc": "5 sensors mixed boundaries", "temps": [-40.0, 80.0, -40.0, 80.0, 20.0], "epoch": 6},
        {"desc": "8 sensors nominal indoor telemetry", "temps": [21.1, 21.3, 21.8, 22.0, 22.4, 22.9, 23.1, 23.5], "epoch": 7},
        {"desc": "8 sensors wide span", "temps": [-20.0, -10.0, 0.0, 10.0, 20.0, 30.0, 40.0, 50.0], "epoch": 8},
        {"desc": "8 sensors high temperature cluster", "temps": [60.0, 65.0, 70.0, 72.0, 75.0, 78.0, 79.0, 80.0], "epoch": 9},
        {"desc": "8 sensors half-degree increments", "temps": [18.5, 19.5, 20.5, 21.5, 22.5, 23.5, 24.5, 25.5], "epoch": 10},
        {"desc": "10 sensors diverse distribution", "temps": [-15.0, -5.0, 0.0, 5.0, 15.0, 25.0, 35.0, 45.0, 55.0, 65.0], "epoch": 11},
        {"desc": "10 sensors freezer telemetry", "temps": [-35.0, -32.0, -30.0, -28.0, -25.0, -22.0, -20.0, -18.0, -15.0, -10.0], "epoch": 12},
        {"desc": "10 sensors heatwave telemetry", "temps": [40.0, 42.0, 44.0, 46.0, 48.0, 50.0, 52.0, 54.0, 56.0, 58.0], "epoch": 13},
        {"desc": "10 sensors precision rounding (.05 steps)", "temps": [20.05, 20.15, 20.25, 20.35, 20.45, 20.55, 20.65, 20.75, 20.85, 20.95], "epoch": 14},
        {"desc": "10 sensors ALL -40.0C Point at Infinity", "temps": [-40.0] * 10, "epoch": 15},
        {"desc": "10 sensors ALL +80.0C maximum bound", "temps": [80.0] * 10, "epoch": 16},
        {"desc": "6 sensors alternating bounds", "temps": [-40.0, 80.0, -40.0, 80.0, -40.0, 80.0], "epoch": 17},
        {"desc": "7 sensors fractional precision", "temps": [12.3, 23.4, 34.5, 45.6, 56.7, 67.8, 78.9], "epoch": 18},
        {"desc": "9 sensors zero-crossing distribution", "temps": [-4.0, -3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0], "epoch": 19},
    ]

    universe = list(range(1, 17))  # Sensors 1 to 16

    for test_id, cfg in enumerate(test_configs):
        temps = cfg["temps"]
        epoch = cfg["epoch"]
        n_sensors = len(temps)
        reporting_sids = universe[:n_sensors]

        sensor_records = []
        cts = []
        zt_tags = []

        for idx, (sid, temp) in enumerate(zip(reporting_sids, temps)):
            # Deterministic pseudo-ephemeral scalar r = (test_id + 1) * 1000 + idx + 1
            r_fixed = ((test_id + 1) * 10007 + (idx + 1) * 997) % (CURVE_ORDER - 1) + 1
            m_encoded = encode_temperature(temp)
            ct = encrypt(m_encoded, pub_key, ephemeral_r=r_fixed)
            cts.append(ct)

            ki = derive_sensor_key(master_key, sid)
            ti = compute_zt_tag(ki, sid, epoch)
            zt_tags.append(ti)

            seq = 1
            hop1_mac = compute_hop1_mac(ki, sid, ct.c1, ct.c2, seq, epoch, ti)

            sensor_records.append({
                "sensor_id": sid,
                "temperature": temp,
                "m_encoded": m_encoded,
                "ephemeral_r": hex(r_fixed),
                "c1_hex": point_to_bytes(ct.c1).hex(),
                "c2_hex": point_to_bytes(ct.c2).hex(),
                "sensor_key_hex": ki.hex(),
                "zt_tag_hex": ti.hex(),
                "seq": seq,
                "hop1_mac_hex": hop1_mac.hex(),
            })

        # Aggregation
        agg_ct = aggregate_ciphertexts(cts)
        zt_mac_agg = xor_tags(zt_tags)
        bitmask = build_bitmask(reporting_sids, universe)
        hop2_mac = compute_hop2_mac(decryptor_auth_key, agg_ct.c1, agg_ct.c2, n_sensors, epoch, bitmask, zt_mac_agg)

        # Decrypt & shift
        p_dec = decrypt_aggregate_point(agg_ct, priv_key)
        p_shifted = apply_interval_shift(p_dec, n_sensors)
        m_sum = sum(rec["m_encoded"] for rec in sensor_records)
        expected_k = m_sum - (100 * n_sensors)

        is_inf = (expected_k == 0)
        p_shifted_hex = "INFINITY" if is_inf else point_to_bytes(p_shifted).hex()

        vectors.append({
            "test_id": test_id + 1,
            "description": cfg["desc"],
            "epoch": epoch,
            "n_sensors": n_sensors,
            "expected_m_sum": m_sum,
            "expected_shifted_k": expected_k,
            "expected_avg_temp": round(decode_temperature_sum(m_sum, n_sensors) / n_sensors, 2),
            "is_infinity": is_inf,
            "c1_agg_hex": point_to_bytes(agg_ct.c1).hex(),
            "c2_agg_hex": point_to_bytes(agg_ct.c2).hex(),
            "bitmask_hex": bitmask.hex(),
            "zt_mac_agg_hex": zt_mac_agg.hex(),
            "hop2_mac_hex": hop2_mac.hex(),
            "p_shifted_hex": p_shifted_hex,
            "sensors": sensor_records,
        })

    payload = {
        "metadata": {
            "title": "Known-Answer Test Vectors for P-256 Lifted ElGamal & Zero-Trust XOR-MAC",
            "total_vectors": len(vectors),
            "curve": "secp256r1",
            "master_key_hex": master_key.hex(),
            "decryptor_auth_key_hex": decryptor_auth_key.hex(),
            "private_key_hex": hex(priv_key),
            "public_key_hex": point_to_bytes(pub_key).hex(),
        },
        "vectors": vectors,
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print(f"Generated {len(vectors)} deterministic KAT vectors at {output_path}")


if __name__ == "__main__":
    generate_kat_vectors()
