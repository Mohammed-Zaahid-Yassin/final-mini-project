"""
Unit tests for the ESP32 Analytical Crossover Model (NOT measured on hardware).
Verifies Montgomery batch inversion, y-parity BSGS correctness, operation counting,
single config provenance rules, and sensitivity matrix evaluation.
"""

import math
import pytest
from fastecdsa.point import Point
from src.config import G, P256_CURVE, BASELINE_PER_SENSOR
from src.encoding import encode_temperature
from src.elgamal import generate_keypair, encrypt
from src.aggregation import aggregate_ciphertexts
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    compute_hop1_mac,
    compute_hop2_mac,
    build_bitmask,
    xor_tags,
    SensorPacket,
    AggregatePacket,
)
from src.esp32_model_config import (
    MODEL_LABEL,
    ESP32_OPERATION_TIMINGS_MS,
    build_sensitivity_profiles,
)
from src.esp32_crossover_model import (
    OpCounter,
    montgomery_batch_invert,
    build_sorted_decrypt_each_table,
    build_bsgs_yparity_table,
    run_optimized_decrypt_each,
    run_optimized_aggregate_bsgs,
)


def test_config_every_timing_has_source_or_assumed_marker():
    assert MODEL_LABEL == "ESP32 analytical model, not measured"
    required_keys = {
        "scalar_mult", "point_add", "mod_inv", "field_mul",
        "sha256_compress", "xor_32b", "lookup_cmp",
    }
    assert set(ESP32_OPERATION_TIMINGS_MS.keys()) == required_keys
    for k, entry in ESP32_OPERATION_TIMINGS_MS.items():
        assert entry["time_ms"] > 0
        assert entry["source"], f"Missing source for {k}"
        assert "ASSUMED" in entry["source"] or entry["status"] == "ASSUMED"


def test_sensitivity_profiles_cover_half_double_and_worst_case():
    profiles = build_sensitivity_profiles()
    assert "baseline" in profiles
    assert "worst_overhead_vs_best_smul" in profiles
    for k in ESP32_OPERATION_TIMINGS_MS:
        assert f"{k}@0.5x" in profiles
        assert f"{k}@2.0x" in profiles
        assert profiles[f"{k}@0.5x"][k] == pytest.approx(0.5 * profiles["baseline"][k])
        assert profiles[f"{k}@2.0x"][k] == pytest.approx(2.0 * profiles["baseline"][k])
    worst = profiles["worst_overhead_vs_best_smul"]
    assert worst["scalar_mult"] == pytest.approx(0.5 * profiles["baseline"]["scalar_mult"])
    assert worst["point_add"] == pytest.approx(2.0 * profiles["baseline"]["point_add"])
    assert worst["mod_inv"] == pytest.approx(2.0 * profiles["baseline"]["mod_inv"])


def test_montgomery_batch_inversion_uses_single_mod_inv():
    counter = OpCounter()
    p = P256_CURVE.p
    zs = [123456789, 987654321, 55555555555, 7777777777777]
    invs = montgomery_batch_invert(zs, counter)
    assert counter.inversions == 1
    assert counter.field_muls == 3 * (len(zs) - 1)
    for z, inv in zip(zs, invs):
        assert (z * inv) % p == 1


def test_optimized_decrypt_each_and_aggregate_yparity_match_exact_sum():
    priv_x, pub_y = generate_keypair()
    master_key = bytes([0x21] * 32)
    dec_key = bytes([0x22] * 32)
    n = 6
    universe = list(range(1, n + 1))
    skeys = {sid: derive_sensor_key(master_key, sid) for sid in universe}

    temps = [-40.0, 0.0, 23.5, 23.6, 55.2, 80.0]
    m_vals = [encode_temperature(t) for t in temps]
    truth = sum(m_vals)

    packets, cts, tags = [], [], []
    epoch = 7
    for sid, mv in zip(universe, m_vals):
        ct = encrypt(mv, pub_y)
        cts.append(ct)
        tag = compute_zt_tag(skeys[sid], sid, epoch)
        tags.append(tag)
        h1 = compute_hop1_mac(skeys[sid], sid, ct.c1, ct.c2, 1, epoch, tag)
        packets.append(SensorPacket(sid, ct.c1, ct.c2, 1, epoch, tag, h1))

    agg_ct = aggregate_ciphertexts(cts)
    zt_agg = xor_tags(tags)
    bm = build_bitmask(universe, universe)
    h2 = compute_hop2_mac(dec_key, agg_ct.c1, agg_ct.c2, n, epoch, bm, zt_agg)
    agg_pkt = AggregatePacket(agg_ct.c1, agg_ct.c2, n, epoch, bm, zt_agg, h2)

    sorted_dec = build_sorted_decrypt_each_table()
    cached_base = {n: (BASELINE_PER_SENSOR * n) * G}
    w = 1200 * n + 1
    m = math.ceil(math.sqrt(w))
    bsgs_tab = {n: (m, build_bsgs_yparity_table(m))}

    got_dec, cnt_dec = run_optimized_decrypt_each(packets, priv_x, skeys, sorted_dec)
    got_agg, cnt_agg = run_optimized_aggregate_bsgs(
        agg_pkt, priv_x, n, cached_base, bsgs_tab, master_key, dec_key, universe
    )

    assert got_dec == truth
    assert got_agg == truth
    assert cnt_dec.scalar_mults == n
    assert cnt_dec.inversions == 1  # Batch inversion across all 6 ciphertexts
    assert cnt_agg.scalar_mults == 2  # x*C1_agg + m*G; baseline cached, y-parity avoids cand*G
