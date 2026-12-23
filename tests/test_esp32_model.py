"""
Unit tests for the ESP32 Analytical Crossover Model (NOT measured on hardware).
Verifies Montgomery batch inversion, y-parity BSGS correctness, exact precomputed-stride
and Jacobian-batch operation counts for both paths, single config provenance rules,
and sensitivity matrix evaluation.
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
    PRECOMPUTED_BSGS_M,
    montgomery_batch_invert,
    build_sorted_decrypt_each_table,
    build_bsgs_yparity_table,
    run_optimized_decrypt_each,
    run_optimized_aggregate_bsgs,
)


def _make_epoch_fixture(n: int, temps):
    priv_x, pub_y = generate_keypair()
    master_key = bytes([0x21] * 32)
    dec_key = bytes([0x22] * 32)
    universe = list(range(1, n + 1))
    skeys = {sid: derive_sensor_key(master_key, sid) for sid in universe}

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
    m_pt = m * G
    cached_neg_stride = {n: Point(m_pt.x, (-m_pt.y) % P256_CURVE.p, curve=P256_CURVE)}
    bsgs_tab = {n: (m, build_bsgs_yparity_table(m))}
    return (
        priv_x, master_key, dec_key, universe, skeys,
        packets, agg_pkt, sorted_dec, cached_base, cached_neg_stride, bsgs_tab, m, truth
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


def test_operation_counts_n1_precomputed_single_giant_step():
    (priv_x, mk, dk, univ, skeys, pkts, agg_pkt, sorted_dec,
     cached_base, cached_neg, bsgs_tab, m, truth) = _make_epoch_fixture(1, [23.5])

    got_dec, cnt_dec = run_optimized_decrypt_each(pkts, priv_x, skeys, sorted_dec)
    got_agg, cnt_agg = run_optimized_aggregate_bsgs(
        agg_pkt, priv_x, 1, cached_base, bsgs_tab, mk, dk, univ,
        cached_neg_strides=cached_neg, table_entries_override=PRECOMPUTED_BSGS_M,
    )

    assert got_dec == truth
    assert got_agg == truth
    # Decrypt-Each at N=1: 1 scalar_mult, 1 point_add, 1 mod_inv
    assert cnt_dec.scalar_mults == 1
    assert cnt_dec.point_adds == 1
    assert cnt_dec.inversions == 1
    # Aggregate+BSGS (precomputed M=208,333, 1 giant step, NO y_parity in bsgs_table.bin):
    # 1 unmask (x*C1_agg) + 1 verification (cand*G) = 2 scalar_mults, 2 point_adds, 1 mod_inv
    assert cnt_agg.scalar_mults == 2
    assert cnt_agg.point_adds == 2
    assert cnt_agg.inversions == 1


def test_operation_counts_n6_both_precomputed_and_dynamic_jacobian_batch():
    (priv_x, mk, dk, univ, skeys, pkts, agg_pkt, sorted_dec,
     cached_base, cached_neg, bsgs_tab, m, truth) = _make_epoch_fixture(
        6, [-40.0, 0.0, 23.5, 23.6, 55.2, 80.0]
    )

    got_dec, cnt_dec = run_optimized_decrypt_each(pkts, priv_x, skeys, sorted_dec)
    got_agg_pre, cnt_agg_pre = run_optimized_aggregate_bsgs(
        agg_pkt, priv_x, 6, cached_base, bsgs_tab, mk, dk, univ,
        cached_neg_strides=cached_neg, table_entries_override=PRECOMPUTED_BSGS_M,
    )
    got_agg_dyn, cnt_agg_dyn = run_optimized_aggregate_bsgs(
        agg_pkt, priv_x, 6, cached_base, bsgs_tab, mk, dk, univ,
        cached_neg_strides=cached_neg, table_entries_override=None,
    )

    assert got_dec == truth
    assert got_agg_pre == truth
    assert got_agg_dyn == truth

    # Decrypt-Each: N scalar_mults, N point_adds, 1 batch inversion
    assert cnt_dec.scalar_mults == 6
    assert cnt_dec.point_adds == 6
    assert cnt_dec.inversions == 1

    # Precomputed M=208,333 (1 giant step, NO y_parity): 1 unmask + 1 verify = 2 scalar_mults, 2 point_adds, 1 inversion
    assert cnt_agg_pre.scalar_mults == 2
    assert cnt_agg_pre.point_adds == 2
    assert cnt_agg_pre.inversions == 1

    # Dynamic m = ceil(sqrt(W)) (precomputed m*G, Jacobian batch, NO y_parity):
    # 1 unmask + 1 or 2 verify scalar_mults, 2 + (max_i - 1) point_adds, 1 batch inversion
    expected_max_i = math.ceil((1200 * 6 + 1) / m)
    assert cnt_agg_dyn.scalar_mults in (2, 3)
    assert cnt_agg_dyn.point_adds == 2 + (expected_max_i - 1)
    assert cnt_agg_dyn.inversions == 1
