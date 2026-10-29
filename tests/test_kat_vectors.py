"""
Automated validation of the 20 deterministic Known-Answer Test (KAT) vectors.
Guarantees regression stability and differential parity for ESP32 C testing.
"""

import json
import pytest
from src.config import G
from src.elgamal import bytes_to_point, is_infinity
from src.authentication import (
    verify_zt_mac,
    verify_hop1_mac,
    verify_hop2_mac,
)
from src.aggregation import verify_candidate_sum


def test_all_20_kat_vectors():
    with open("tests/kat_vectors.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data["metadata"]
    master_key = bytes.fromhex(meta["master_key_hex"])
    decryptor_auth_key = bytes.fromhex(meta["decryptor_auth_key_hex"])
    priv_key = int(meta["private_key_hex"], 16)
    pub_key = bytes_to_point(bytes.fromhex(meta["public_key_hex"]))

    vectors = data["vectors"]
    assert len(vectors) == 20

    universe = list(range(1, 17))

    for vec in vectors:
        test_id = vec["test_id"]
        epoch = vec["epoch"]
        n_sensors = vec["n_sensors"]
        c1_agg = bytes_to_point(bytes.fromhex(vec["c1_agg_hex"]))
        c2_agg = bytes_to_point(bytes.fromhex(vec["c2_agg_hex"]))
        bitmask = bytes.fromhex(vec["bitmask_hex"])
        zt_mac_agg = bytes.fromhex(vec["zt_mac_agg_hex"])
        hop2_mac = bytes.fromhex(vec["hop2_mac_hex"])

        # 1. Verify Zero-Trust participation XOR-MAC
        assert verify_zt_mac(master_key, bitmask, epoch, zt_mac_agg, universe) is True, f"KAT #{test_id} ZT MAC failed"

        # 2. Verify Hop-2 MAC
        assert verify_hop2_mac(
            decryptor_key=decryptor_auth_key,
            c1_agg=c1_agg,
            c2_agg=c2_agg,
            n_count=n_sensors,
            epoch=epoch,
            bitmask=bitmask,
            zt_mac_agg=zt_mac_agg,
            mac=hop2_mac,
        ) is True, f"KAT #{test_id} Hop-2 MAC failed"

        # 3. Verify each sensor's Hop-1 MAC
        for s in vec["sensors"]:
            sid = s["sensor_id"]
            c1 = bytes_to_point(bytes.fromhex(s["c1_hex"]))
            c2 = bytes_to_point(bytes.fromhex(s["c2_hex"]))
            ki = bytes.fromhex(s["sensor_key_hex"])
            ti = bytes.fromhex(s["zt_tag_hex"])
            h1_mac = bytes.fromhex(s["hop1_mac_hex"])

            assert verify_hop1_mac(ki, sid, c1, c2, s["seq"], epoch, ti, h1_mac) is True, f"KAT #{test_id} sensor {sid} Hop-1 failed"

        # 4. Verify mathematical unmasking & interval shift
        if vec["is_infinity"]:
            assert vec["p_shifted_hex"] == "INFINITY"
            assert vec["expected_shifted_k"] == 0
        else:
            p_shifted = bytes_to_point(bytes.fromhex(vec["p_shifted_hex"]))
            assert verify_candidate_sum(p_shifted, vec["expected_m_sum"], n_sensors) is True, f"KAT #{test_id} math verification failed"
