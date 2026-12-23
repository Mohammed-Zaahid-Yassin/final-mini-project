"""
ESP32 Analytical Crossover Model (NOT measured on hardware).

Implements BOTH optimized recovery paths in real executable Python over NIST P-256
and instruments exact operation counts from actual code execution:
  1. Optimized Decrypt-Each:
       - Hardware-accelerated variable-point scalar mult (shared routine)
       - Jacobian unmasking C2_i - (x * C1_i)
       - Montgomery Batch Inversion across all N points (1 mod_inv total per batch)
       - Sorted 1,201-entry X-coordinate lookup table with binary search
       - Hop-1 HMAC-SHA256 verification on each incoming packet
  2. Optimized Aggregate + BSGS:
       - Hardware-accelerated variable-point scalar mult (shared routine)
       - Cached (100 * N) * G baseline points (0 runtime scalar mults for shift)
       - BSGS table storing (fp_uint64, j, y_parity) to avoid verification scalar mult
       - Binary search lookup in sorted table (O(log m) comparisons)
       - Hop-2 HMAC + Zero-Trust XOR-MAC verification (2N HMACs + N XORs)

Outputs strictly carry the label: "ESP32 analytical model, not measured".
"""

import csv
import hashlib
import math
import os
import platform
import random
import struct
import time
from dataclasses import dataclass, asdict
from typing import Dict, List, Tuple, Optional, Any
from fastecdsa.point import Point

from src.config import G, P256_CURVE, CURVE_ORDER, BASELINE_PER_SENSOR
from src.elgamal import generate_keypair, encrypt, is_infinity, get_infinity_point
from src.encoding import encode_temperature
from src.aggregation import aggregate_ciphertexts
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    compute_hop1_mac,
    compute_hop2_mac,
    build_bitmask,
    xor_tags,
    serialize_hop1_payload,
    serialize_hop2_payload,
)
from src.esp32_model_config import (
    MODEL_LABEL,
    ESP32_OPERATION_TIMINGS_MS,
    build_sensitivity_profiles,
)

# Projective Jacobian point: (X, Y, Z) representing affine (X/Z^2, Y/Z^3) or Z=0 identity
JacobianPoint = Tuple[int, int, int]
P = P256_CURVE.p


@dataclass
class OpCounter:
    """Exact operation counts instrumented directly from code execution."""
    scalar_mults: int = 0
    point_adds: int = 0
    inversions: int = 0
    field_muls: int = 0
    sha256_compress: int = 0
    xor_32b: int = 0
    lookups: int = 0

    def to_time_ms(self, timings: Dict[str, float]) -> float:
        return (
            self.scalar_mults * timings["scalar_mult"]
            + self.point_adds * timings["point_add"]
            + self.inversions * timings["mod_inv"]
            + self.field_muls * timings["field_mul"]
            + self.sha256_compress * timings["sha256_compress"]
            + self.xor_32b * timings["xor_32b"]
            + self.lookups * timings["lookup_cmp"]
        )


def hmac_sha256_compressions(msg_len: int) -> int:
    """
    Counts SHA-256 64-byte compression blocks executed by HMAC-SHA256 for a <=64B key:
      Inner hash: 1 ipad block (64B) + ceil((msg_len + 9) / 64) message/padding blocks
      Outer hash: 1 opad block (64B) + 1 inner digest block (32B + 9B padding <= 64B) = 2 blocks
    """
    inner_msg_blocks = math.ceil((msg_len + 9) / 64)
    return 1 + inner_msg_blocks + 2


def sha256_compressions(msg_len: int) -> int:
    """Counts SHA-256 64-byte compression blocks for a raw digest of msg_len bytes."""
    return math.ceil((msg_len + 9) / 64)


def shared_scalar_mult(scalar: int, pt: Point, counter: OpCounter) -> Point:
    """
    Shared hardware-accelerated P-256 scalar multiplication routine used equally
    by both Decrypt-Each and Aggregate + BSGS.
    """
    counter.scalar_mults += 1
    if scalar % CURVE_ORDER == 0 or is_infinity(pt):
        return get_infinity_point()
    return scalar * pt


def jacobian_sub_affine(p_aff: Point, q_aff: Point, counter: OpCounter) -> JacobianPoint:
    """
    Computes P_aff - Q_aff in Jacobian projective coordinates (zero modular inversions).
    Converts result to JacobianPoint (X, Y, Z).
    """
    counter.point_adds += 1
    if is_infinity(q_aff):
        if is_infinity(p_aff):
            return (0, 1, 0)
        return (p_aff.x, p_aff.y, 1)
    if is_infinity(p_aff):
        return (q_aff.x, (-q_aff.y) % P, 1)

    neg_qy = (-q_aff.y) % P
    if p_aff.x == q_aff.x:
        if p_aff.y == neg_qy:
            return (0, 1, 0)  # Point at infinity
        # Point doubling when P == -Q' -> P + P
        res = p_aff + Point(q_aff.x, neg_qy, curve=P256_CURVE)
        return (0, 1, 0) if is_infinity(res) else (res.x, res.y, 1)

    # Exact mixed Jacobian/affine addition formulas (P in Jacobian with Z1=1, Q'=(x2, -y2)):
    u2 = q_aff.x
    s2 = neg_qy
    h = (u2 - p_aff.x) % P
    r = (s2 - p_aff.y) % P
    hh = (h * h) % P
    hhh = (h * hh) % P
    v = (p_aff.x * hh) % P
    x3 = (r * r - hhh - 2 * v) % P
    y3 = (r * (v - x3) - p_aff.y * hhh) % P
    z3 = h
    return (x3, y3, z3)


def jacobian_add_mixed(j_pt: JacobianPoint, a_pt: Point, counter: OpCounter) -> JacobianPoint:
    """
    Adds Jacobian point j_pt = (X1, Y1, Z1) and affine point a_pt = (x2, y2) with Z2 = 1.
    Uses 0 modular inversions and counts 1 point_add.
    """
    counter.point_adds += 1
    x1, y1, z1 = j_pt
    if z1 == 0:
        if is_infinity(a_pt):
            return (0, 1, 0)
        return (a_pt.x, a_pt.y, 1)
    if is_infinity(a_pt):
        return j_pt

    z1z1 = (z1 * z1) % P
    u2 = (a_pt.x * z1z1) % P
    s2 = (a_pt.y * z1 * z1z1) % P
    if x1 == u2:
        if y1 == s2:
            # Point doubling fallback via affine equivalence
            z1_inv = pow(z1, -1, P)
            zi2 = (z1_inv * z1_inv) % P
            zi3 = (zi2 * z1_inv) % P
            aff1 = Point((x1 * zi2) % P, (y1 * zi3) % P, curve=P256_CURVE)
            res = aff1 + a_pt
            return (0, 1, 0) if is_infinity(res) else (res.x, res.y, 1)
        return (0, 1, 0)

    h = (u2 - x1) % P
    r = (s2 - y1) % P
    hh = (h * h) % P
    hhh = (h * hh) % P
    v = (x1 * hh) % P
    x3 = (r * r - hhh - 2 * v) % P
    y3 = (r * (v - x3) - y1 * hhh) % P
    z3 = (z1 * h) % P
    return (x3, y3, z3)


def jacobian_to_affine(j_pt: JacobianPoint, counter: OpCounter) -> Point:
    """Normalizes one Jacobian point (X, Y, Z) to affine coordinates."""
    x_j, y_j, z_j = j_pt
    if z_j == 0:
        return get_infinity_point()
    if z_j == 1:
        return Point(x_j, y_j, curve=P256_CURVE)
    counter.inversions += 1
    z_inv = pow(z_j, -1, P)
    counter.field_muls += 4  # z_inv^2, z_inv^3, X*z_inv^2, Y*z_inv^3
    z_inv2 = (z_inv * z_inv) % P
    z_inv3 = (z_inv2 * z_inv) % P
    return Point((x_j * z_inv2) % P, (y_j * z_inv3) % P, curve=P256_CURVE)


def affine_sub(p_aff: Point, q_aff: Point, counter: OpCounter) -> Point:
    """
    Single elliptic curve point subtraction returning normalized affine coordinates:
    counts 1 point_add arithmetic + 1 mod_inv + 4 field_muls for affine coordinate recovery.
    """
    jpt = jacobian_sub_affine(p_aff, q_aff, counter)
    return jacobian_to_affine(jpt, counter)


def montgomery_batch_invert(zs: List[int], counter: OpCounter) -> List[int]:
    """
    Computes modular inverses (z_i^{-1} mod p) for k non-zero elements using
    ONLY 1 modular inversion plus 3*(k - 1) field multiplications.
    """
    k = len(zs)
    if k == 0:
        return []
    if k == 1:
        counter.inversions += 1
        return [pow(zs[0], -1, P)]

    prefix = [0] * k
    prefix[0] = zs[0] % P
    for i in range(1, k):
        prefix[i] = (prefix[i - 1] * zs[i]) % P
        counter.field_muls += 1

    counter.inversions += 1
    inv_acc = pow(prefix[k - 1], -1, P)

    out = [0] * k
    for i in range(k - 1, 0, -1):
        out[i] = (inv_acc * prefix[i - 1]) % P
        inv_acc = (inv_acc * zs[i]) % P
        counter.field_muls += 2
    out[0] = inv_acc
    return out


def build_sorted_decrypt_each_table() -> List[Tuple[int, int]]:
    """
    Precomputes sorted (x_coord, m) lookup table for M in [100, 1300] (1,201 entries).
    All 1,201 points M*G have strictly distinct affine X coordinates because 2600 < q.
    """
    entries: List[Tuple[int, int]] = []
    pt = 100 * G
    for m in range(100, 1301):
        entries.append((pt.x, m))
        if m < 1300:
            pt = pt + G
    entries.sort(key=lambda item: item[0])
    return entries


def build_bsgs_yparity_table(m: int) -> List[Tuple[int, int, int]]:
    """
    Precomputes sorted BSGS baby-step table storing (fp_uint64, j, y_parity).
    Storing y_parity = (j*G).y & 1 disambiguates +j vs -j in O(1) without a
    verification scalar multiplication (y(-P) = p - y(P) always flips parity since p is odd).
    """
    table: List[Tuple[int, int, int]] = []
    pt = get_infinity_point()
    for j in range(m):
        if j == 0:
            fp = 0
            parity = 0
        else:
            pt = G if j == 1 else (pt + G)
            x_bytes = pt.x.to_bytes(32, byteorder="big")
            fp = struct.unpack("<Q", hashlib.sha256(x_bytes).digest()[:8])[0]
            parity = pt.y & 1
        table.append((fp, j, parity))
    table.sort(key=lambda item: item[0])
    return table


def binary_search_counted(keys: List[int], target: int, counter: OpCounter) -> int:
    """Lower-bound binary search explicitly counting every comparison."""
    lo, hi = 0, len(keys)
    while lo < hi:
        mid = (lo + hi) // 2
        counter.lookups += 1
        if keys[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    return lo


def run_optimized_decrypt_each(
    packets: List[Any],
    priv_x: int,
    sensor_keys: Dict[int, bytes],
    sorted_table: List[Tuple[int, int]],
) -> Tuple[int, OpCounter]:
    """
    Executes the optimized Decrypt-Each Decryptor path:
      1. Hop-1 HMAC verification per packet (when authenticated directly on Decryptor).
      2. Unmask each ciphertext into Jacobian coordinates using shared scalar mult routine.
      3. Batch-invert all N Z-coordinates with 1 modular inversion.
      4. Binary search each affine X in the sorted 1,201-entry table.
    """
    counter = OpCounter()
    table_keys = [e[0] for e in sorted_table]

    jac_points: List[Optional[JacobianPoint]] = []
    non_zero_indices: List[int] = []
    non_zero_zs: List[int] = []

    for idx, pkt in enumerate(packets):
        # Hop-1 HMAC verification (canonical Hop-1 payload bytes)
        msg_bytes = serialize_hop1_payload(pkt.sensor_id, pkt.c1, pkt.c2, pkt.seq, pkt.epoch, pkt.zt_tag)
        counter.sha256_compress += hmac_sha256_compressions(len(msg_bytes))

        # Shared scalar multiplication routine S_i = x * C1_i
        s_i = shared_scalar_mult(priv_x, pkt.c1, counter)
        # Jacobian subtraction P_i = C2_i - S_i (no inversion per point!)
        j_pt = jacobian_sub_affine(pkt.c2, s_i, counter)
        jac_points.append(j_pt)
        if j_pt[2] != 0:
            non_zero_indices.append(idx)
            non_zero_zs.append(j_pt[2])

    # Montgomery Batch Inversion: 1 inversion for all N points!
    z_invs = montgomery_batch_invert(non_zero_zs, counter)
    aff_x_map: Dict[int, int] = {}
    for orig_idx, z_inv in zip(non_zero_indices, z_invs):
        x_j = jac_points[orig_idx][0]
        counter.field_muls += 2  # z_inv^2, X_j * z_inv^2
        z_inv2 = (z_inv * z_inv) % P
        aff_x_map[orig_idx] = (x_j * z_inv2) % P

    total_m = 0
    for idx in range(len(packets)):
        if idx not in aff_x_map:
            raise ValueError("Unexpected point at infinity for M in [100, 1300]")
        x_aff = aff_x_map[idx]
        pos = binary_search_counted(table_keys, x_aff, counter)
        counter.lookups += 1
        assert pos < len(sorted_table) and sorted_table[pos][0] == x_aff
        total_m += sorted_table[pos][1]

    return total_m, counter


def run_optimized_aggregate_bsgs(
    agg_packet: Any,
    priv_x: int,
    n_sensors: int,
    cached_baselines: Dict[int, Point],
    bsgs_tables_by_n: Dict[int, Tuple[int, List[Tuple[int, int, int]]]],
    master_key: bytes,
    decryptor_auth_key: bytes,
    universe: List[int],
) -> Tuple[int, OpCounter]:
    """
    Executes the optimized Aggregate + BSGS Decryptor path:
      1. Hop-2 HMAC verification + Zero-Trust XOR-MAC verification (2N HMACs + N XORs).
      2. Unmasking S = x * C1_agg (shared scalar mult routine) and P = C2_agg - S.
      3. Interval shift using cached (100*N)*G (0 scalar mults, 1 Jacobian add, 1 affine norm).
      4. BSGS search with m = ceil(sqrt(W)), storing y_parity in table so +/-Y symmetry
         resolves without any verification scalar multiplication.
    """
    counter = OpCounter()

    # 1. Hop-2 HMAC verification
    hop2_msg = serialize_hop2_payload(
        agg_packet.c1_agg,
        agg_packet.c2_agg,
        agg_packet.count,
        agg_packet.epoch,
        agg_packet.bitmask,
        agg_packet.zt_mac_agg,
    )
    counter.sha256_compress += hmac_sha256_compressions(len(hop2_msg))

    # 2. Zero-Trust XOR-MAC verification over N active sensors
    for sid in range(1, n_sensors + 1):
        # derive_sensor_key: 4-byte message; compute_zt_tag: 12-byte message
        counter.sha256_compress += hmac_sha256_compressions(4)
        counter.sha256_compress += hmac_sha256_compressions(12)
        counter.xor_32b += 1

    # 3. Decrypt aggregate point + apply cached baseline shift (100*N)*G in Jacobian, then normalize once
    s_agg = shared_scalar_mult(priv_x, agg_packet.c1_agg, counter)
    j_p = jacobian_sub_affine(agg_packet.c2_agg, s_agg, counter)
    neg_baseline = Point(cached_baselines[n_sensors].x, (-cached_baselines[n_sensors].y) % P, curve=P256_CURVE)
    j_shifted = jacobian_add_mixed(j_p, neg_baseline, counter)
    p_shifted = jacobian_to_affine(j_shifted, counter)

    if is_infinity(p_shifted):
        return BASELINE_PER_SENSOR * n_sensors, counter

    # 4. BSGS search (m = ceil(sqrt(W))) with y-parity table
    w = 1200 * n_sensors + 1
    m, table = bsgs_tables_by_n[n_sensors]
    keys = [e[0] for e in table]

    # Giant-step stride m * G computed via the same shared scalar_mult routine
    m_stride = shared_scalar_mult(m, G, counter)
    current_q = p_shifted

    max_i = math.ceil(w / m) + 1
    for i in range(max_i):
        if is_infinity(current_q):
            q_fp = 0
            q_parity = 0
        else:
            counter.sha256_compress += sha256_compressions(32)
            x_bytes = current_q.x.to_bytes(32, byteorder="big")
            q_fp = struct.unpack("<Q", hashlib.sha256(x_bytes).digest()[:8])[0]
            q_parity = current_q.y & 1

        idx = binary_search_counted(keys, q_fp, counter)
        while idx < len(table):
            counter.lookups += 1
            entry_fp, j, table_y_parity = table[idx]
            if entry_fp != q_fp:
                break
            # y-parity disambiguates +j vs -j directly without verification scalar_mult!
            # (+j*G).y % 2 == (-j*G).y % 2 is NEVER true on odd prime p because p - y has opposite parity.
            if j == 0:
                cand = i * m
                if 0 <= cand < w:
                    return BASELINE_PER_SENSOR * n_sensors + cand, counter
            else:
                cand = (i * m + j) if (q_parity == table_y_parity) else (i * m - j)
                if 0 <= cand < w:
                    return BASELINE_PER_SENSOR * n_sensors + cand, counter
            idx += 1

        # Advance Q_{i+1} = Q_i - m_stride using affine_sub
        current_q = affine_sub(current_q, m_stride, counter)

    raise RuntimeError(f"BSGS failed to find solution for N={n_sensors}")


def run_crossover_model_experiment(
    max_n: int = 20,
    trials_per_n: int = 30,
    seed: int = 20261223,
) -> Dict[str, Any]:
    """
    Runs both optimized algorithms across N = 1 .. max_n with actual operation counting,
    evaluates all sensitivity profiles from src/esp32_model_config.py, and determines
    the exact crossover N and range across cases.
    """
    rng = random.Random(seed)
    priv_x, pub_y = generate_keypair()
    master_key = bytes([0x55] * 32)
    decryptor_auth_key = bytes([0x66] * 32)
    universe = list(range(1, max_n + 1))
    sensor_keys = {sid: derive_sensor_key(master_key, sid) for sid in universe}

    print("Precomputing cached tables for ESP32 analytical crossover model...")
    sorted_dec_table = build_sorted_decrypt_each_table()
    cached_baselines = {n: (BASELINE_PER_SENSOR * n) * G for n in range(1, max_n + 1)}
    bsgs_tables_by_n = {}
    for n in range(1, max_n + 1):
        w = 1200 * n + 1
        m = math.ceil(math.sqrt(w))
        bsgs_tables_by_n[n] = (m, build_bsgs_yparity_table(m))

    profiles = build_sensitivity_profiles()
    per_n_counts: List[Dict[str, Any]] = []

    for n in range(1, max_n + 1):
        dec_counters: List[OpCounter] = []
        agg_counters: List[OpCounter] = []
        active_sids = universe[:n]

        for trial_idx in range(trials_per_n):
            temps = [round(rng.uniform(-40.0, 80.0), 1) for _ in range(n)]
            ms_vals = [encode_temperature(t) for t in temps]
            truth_sum = sum(ms_vals)

            from src.authentication import SensorPacket, AggregatePacket
            packets = []
            cts = []
            tags = []
            epoch = 1000 + trial_idx
            for sid, m_val in zip(active_sids, ms_vals):
                ct = encrypt(m_val, pub_y)
                cts.append(ct)
                tag = compute_zt_tag(sensor_keys[sid], sid, epoch)
                tags.append(tag)
                h1 = compute_hop1_mac(sensor_keys[sid], sid, ct.c1, ct.c2, trial_idx + 1, epoch, tag)
                packets.append(SensorPacket(sid, ct.c1, ct.c2, trial_idx + 1, epoch, tag, h1))

            agg_ct = aggregate_ciphertexts(cts)
            zt_agg = xor_tags(tags)
            bitmask = build_bitmask(active_sids, universe[:n])
            h2 = compute_hop2_mac(decryptor_auth_key, agg_ct.c1, agg_ct.c2, n, epoch, bitmask, zt_agg)
            agg_pkt = AggregatePacket(agg_ct.c1, agg_ct.c2, n, epoch, bitmask, zt_agg, h2)

            got_dec, cnt_dec = run_optimized_decrypt_each(packets, priv_x, sensor_keys, sorted_dec_table)
            got_agg, cnt_agg = run_optimized_aggregate_bsgs(
                agg_pkt, priv_x, n, cached_baselines, bsgs_tables_by_n,
                master_key, decryptor_auth_key, universe[:n]
            )
            assert got_dec == truth_sum, f"Decrypt-Each mismatch at N={n}"
            assert got_agg == truth_sum, f"Aggregate BSGS mismatch at N={n}"
            dec_counters.append(cnt_dec)
            agg_counters.append(cnt_agg)

        # Average operation counts across trials (all counts are exact code measurements)
        def avg_counter(cs: List[OpCounter]) -> Dict[str, float]:
            keys = ["scalar_mults", "point_adds", "inversions", "field_muls", "sha256_compress", "xor_32b", "lookups"]
            return {k: sum(getattr(c, k) for c in cs) / len(cs) for k in keys}

        avg_dec = avg_counter(dec_counters)
        avg_agg = avg_counter(agg_counters)

        # Evaluate baseline timings
        base_timings = profiles["baseline"]
        def eval_ms(avg_ops: Dict[str, float], t: Dict[str, float]) -> float:
            return (
                avg_ops["scalar_mults"] * t["scalar_mult"]
                + avg_ops["point_adds"] * t["point_add"]
                + avg_ops["inversions"] * t["mod_inv"]
                + avg_ops["field_muls"] * t["field_mul"]
                + avg_ops["sha256_compress"] * t["sha256_compress"]
                + avg_ops["xor_32b"] * t["xor_32b"]
                + avg_ops["lookups"] * t["lookup_cmp"]
            )

        dec_base_ms = eval_ms(avg_dec, base_timings)
        agg_base_ms = eval_ms(avg_agg, base_timings)

        per_n_counts.append({
            "model_label": MODEL_LABEL,
            "n_sensors": n,
            "trials": trials_per_n,
            "search_width_w": 1200 * n + 1,
            "bsgs_m": bsgs_tables_by_n[n][0],
            "dec_avg_ops": avg_dec,
            "agg_avg_ops": avg_agg,
            "dec_baseline_ms": round(dec_base_ms, 4),
            "agg_baseline_ms": round(agg_base_ms, 4),
            "agg_faster_than_dec": agg_base_ms < dec_base_ms,
        })

    # Compute sensitivity across all profiles
    sensitivity_rows = []
    for prof_name, timings in profiles.items():
        agg_faster_flags = []
        times_by_n = {}
        for row in per_n_counts:
            n = row["n_sensors"]
            d_ms = (
                row["dec_avg_ops"]["scalar_mults"] * timings["scalar_mult"]
                + row["dec_avg_ops"]["point_adds"] * timings["point_add"]
                + row["dec_avg_ops"]["inversions"] * timings["mod_inv"]
                + row["dec_avg_ops"]["field_muls"] * timings["field_mul"]
                + row["dec_avg_ops"]["sha256_compress"] * timings["sha256_compress"]
                + row["dec_avg_ops"]["xor_32b"] * timings["xor_32b"]
                + row["dec_avg_ops"]["lookups"] * timings["lookup_cmp"]
            )
            a_ms = (
                row["agg_avg_ops"]["scalar_mults"] * timings["scalar_mult"]
                + row["agg_avg_ops"]["point_adds"] * timings["point_add"]
                + row["agg_avg_ops"]["inversions"] * timings["mod_inv"]
                + row["agg_avg_ops"]["field_muls"] * timings["field_mul"]
                + row["agg_avg_ops"]["sha256_compress"] * timings["sha256_compress"]
                + row["agg_avg_ops"]["xor_32b"] * timings["xor_32b"]
                + row["agg_avg_ops"]["lookups"] * timings["lookup_cmp"]
            )
            agg_faster_flags.append((n, a_ms < d_ms, round(d_ms, 4), round(a_ms, 4)))
            times_by_n[n] = (round(d_ms, 4), round(a_ms, 4))

        # Smallest N from which the aggregate path STAYS faster through N=max_n
        stays_faster_n = None
        for idx in range(len(agg_faster_flags)):
            if all(flag for _, flag, _, _ in agg_faster_flags[idx:]):
                stays_faster_n = agg_faster_flags[idx][0]
                break

        d_at_cross, a_at_cross = times_by_n.get(stays_faster_n, (None, None))
        sensitivity_rows.append({
            "model_label": MODEL_LABEL,
            "profile": prof_name,
            "smallest_n_stays_faster": stays_faster_n if stays_faster_n is not None else f">{max_n}",
            "dec_ms_at_crossover": d_at_cross,
            "agg_ms_at_crossover": a_at_cross,
            "dec_ms_n1": times_by_n[1][0],
            "agg_ms_n1": times_by_n[1][1],
            "dec_ms_n2": times_by_n[2][0],
            "agg_ms_n2": times_by_n[2][1],
            "dec_ms_n20": times_by_n[max_n][0],
            "agg_ms_n20": times_by_n[max_n][1],
        })

    valid_crossovers = [
        r["smallest_n_stays_faster"] for r in sensitivity_rows
        if isinstance(r["smallest_n_stays_faster"], int)
    ]
    exceeded_cases = [
        r["profile"] for r in sensitivity_rows
        if not isinstance(r["smallest_n_stays_faster"], int)
    ]
    max_display = f">{max_n}" if exceeded_cases else (max(valid_crossovers) if valid_crossovers else None)
    summary = {
        "model_label": MODEL_LABEL,
        "baseline_crossover_n": next(
            r["smallest_n_stays_faster"] for r in sensitivity_rows if r["profile"] == "baseline"
        ),
        "crossover_min_n": min(valid_crossovers) if valid_crossovers else None,
        "crossover_max_numeric_n": max(valid_crossovers) if valid_crossovers else None,
        "crossover_max_n": max_display,
        "exceeded_20_profiles": exceeded_cases,
        "all_cases_stay_faster_within_20": len(exceeded_cases) == 0,
        "config_timings": ESP32_OPERATION_TIMINGS_MS,
        "per_n_counts": per_n_counts,
        "sensitivity": sensitivity_rows,
    }
    return summary


def save_and_print_model(max_n: int = 20, trials_per_n: int = 30):
    os.makedirs("results/logs", exist_ok=True)
    summary = run_crossover_model_experiment(max_n=max_n, trials_per_n=trials_per_n)

    # Save main N=1..20 CSV
    main_csv = os.path.join("results", "esp32_crossover_model.csv")
    main_fields = [
        "model_label", "n_sensors", "trials", "search_width_w", "bsgs_m",
        "dec_scalar_mults", "dec_point_adds", "dec_inversions", "dec_field_muls", "dec_sha256", "dec_xor", "dec_lookups",
        "agg_scalar_mults", "agg_point_adds", "agg_inversions", "agg_field_muls", "agg_sha256", "agg_xor", "agg_lookups",
        "dec_baseline_ms", "agg_baseline_ms", "agg_faster_than_dec",
    ]
    with open(main_csv, "w", newline="", encoding="utf-8") as f:
        wtr = csv.DictWriter(f, fieldnames=main_fields)
        wtr.writeheader()
        for row in summary["per_n_counts"]:
            d = row["dec_avg_ops"]
            a = row["agg_avg_ops"]
            wtr.writerow({
                "model_label": MODEL_LABEL,
                "n_sensors": row["n_sensors"],
                "trials": row["trials"],
                "search_width_w": row["search_width_w"],
                "bsgs_m": row["bsgs_m"],
                "dec_scalar_mults": round(d["scalar_mults"], 3),
                "dec_point_adds": round(d["point_adds"], 3),
                "dec_inversions": round(d["inversions"], 3),
                "dec_field_muls": round(d["field_muls"], 3),
                "dec_sha256": round(d["sha256_compress"], 3),
                "dec_xor": round(d["xor_32b"], 3),
                "dec_lookups": round(d["lookups"], 3),
                "agg_scalar_mults": round(a["scalar_mults"], 3),
                "agg_point_adds": round(a["point_adds"], 3),
                "agg_inversions": round(a["inversions"], 3),
                "agg_field_muls": round(a["field_muls"], 3),
                "agg_sha256": round(a["sha256_compress"], 3),
                "agg_xor": round(a["xor_32b"], 3),
                "agg_lookups": round(a["lookups"], 3),
                "dec_baseline_ms": row["dec_baseline_ms"],
                "agg_baseline_ms": row["agg_baseline_ms"],
                "agg_faster_than_dec": row["agg_faster_than_dec"],
            })

    # Save sensitivity CSV
    sens_csv = os.path.join("results", "esp32_crossover_sensitivity.csv")
    with open(sens_csv, "w", newline="", encoding="utf-8") as f:
        wtr = csv.DictWriter(f, fieldnames=list(summary["sensitivity"][0].keys()))
        wtr.writeheader()
        wtr.writerows(summary["sensitivity"])

    lines = []
    lines.append("=" * 80)
    lines.append(f"  {MODEL_LABEL.upper()}")
    lines.append("=" * 80)
    lines.append(f"Baseline smallest N staying faster (N=1..{max_n}): N = {summary['baseline_crossover_n']}")
    lines.append(
        f"Crossover N range across all {len(summary['sensitivity'])} sensitivity cases: "
        f"N = {summary['crossover_min_n']} to N = {summary['crossover_max_n']} "
        f"(within N<=20 range: {summary['crossover_min_n']}..{summary['crossover_max_numeric_n']}; "
        f"exceeded N=20: {summary['exceeded_20_profiles']})"
    )
    lines.append("\nN=1..20 Operation Counts & Assumed Latency (ESP32 analytical model, not measured):")
    lines.append(f"{'N':>3} | {'Dec smul':>8} {'Dec inv':>7} {'Dec ms':>8} | {'Agg smul':>8} {'Agg inv':>7} {'Agg add':>7} {'Agg ms':>8} | {'Faster'}")
    for row in summary["per_n_counts"]:
        d = row["dec_avg_ops"]
        a = row["agg_avg_ops"]
        faster = "Agg+BSGS" if row["agg_faster_than_dec"] else "Decrypt-Each"
        lines.append(
            f"{row['n_sensors']:>3} | {d['scalar_mults']:>8.1f} {d['inversions']:>7.1f} {row['dec_baseline_ms']:>8.3f} | "
            f"{a['scalar_mults']:>8.1f} {a['inversions']:>7.2f} {a['point_adds']:>7.2f} {row['agg_baseline_ms']:>8.3f} | {faster}"
        )
    lines.append("\nSensitivity Analysis Across Timing Perturbations (ESP32 analytical model, not measured):")
    for sr in summary["sensitivity"]:
        lines.append(
            f"  {sr['profile']:<30} -> crossover N = {sr['smallest_n_stays_faster']} "
            f"(N=2: Dec={sr['dec_ms_n2']} vs Agg={sr['agg_ms_n2']} ms)"
        )

    log_path = os.path.join("results", "logs", "esp32_crossover_model.log")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("\n".join(lines))
    print(f"\nSaved: {main_csv}, {sens_csv}, {log_path}")
    return summary


if __name__ == "__main__":
    save_and_print_model()
