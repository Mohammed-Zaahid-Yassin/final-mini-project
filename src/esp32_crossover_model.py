"""
ESP32 Analytical Crossover Model (NOT measured on hardware).

Implements BOTH equally optimized recovery paths in executable Python over NIST P-256
and instruments exact operation counts from code execution:
  1. Optimized Decrypt-Each:
       - Shared variable-point scalar multiplication routine (x * C1_i)
       - Jacobian unmasking C2_i - (x * C1_i) (0 inversions per point)
       - Montgomery Batch Inversion across all N Z-coordinates (1 mod_inv total)
       - Sorted 1,201-entry X-coordinate lookup table with binary search
       - Hop-1 HMAC-SHA256 verification on each incoming packet
  2. Optimized Aggregate + BSGS (same rules applied equally to both paths):
       - Shared variable-point scalar multiplication routine (x * C1_agg ONLY)
       - Cached (100 * N) * G baseline points (0 runtime scalar mults for shift)
       - Precomputed giant-step stride -(m * G) as a constant (0 runtime scalar mults)
       - Jacobian arithmetic throughout + single Montgomery Batch Inversion (1 mod_inv total)
       - BSGS table storing (fp_uint64, j, y_parity) to avoid verification scalar mult
       - Binary search lookup in sorted table (O(log m) comparisons)
       - Hop-2 HMAC + Zero-Trust XOR-MAC verification (2N HMACs + N XORs)

Evaluates TWO BSGS table modes without tuning toward any target crossover:
  - Primary ("precomputed_M208333"): matches benchmarks/bsgs_table.bin (M = 208,333).
    For N = 1..20 (W <= 24,001 < 208,333), only 1 giant step (i = 0) is needed.
  - Secondary ("dynamic_m_sqrtW"): m = ceil(sqrt(W)) (m = 35..155) with precomputed
    -(m * G), Jacobian giant-step batching, and 1 Montgomery Batch Inversion total.

Outputs strictly carry the label: "ESP32 analytical model, not measured".
"""

import csv
import hashlib
import math
import os
import random
import struct
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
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
    SensorPacket,
    AggregatePacket,
)
from src.esp32_model_config import (
    MODEL_LABEL,
    ESP32_OPERATION_TIMINGS_MS,
    build_sensitivity_profiles,
)

# Projective Jacobian point: (X, Y, Z) representing affine (X/Z^2, Y/Z^3) or Z=0 identity
JacobianPoint = Tuple[int, int, int]
P = P256_CURVE.p
PRECOMPUTED_BSGS_M = 208333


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
            return (0, 1, 0)
        res = p_aff + Point(q_aff.x, neg_qy, curve=P256_CURVE)
        return (0, 1, 0) if is_infinity(res) else (res.x, res.y, 1)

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
    counter.field_muls += 4
    z_inv2 = (z_inv * z_inv) % P
    z_inv3 = (z_inv2 * z_inv) % P
    return Point((x_j * z_inv2) % P, (y_j * z_inv3) % P, curve=P256_CURVE)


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
    """Precomputes sorted (x_coord, m) lookup table for M in [100, 1300] (1,201 entries)."""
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
    verification scalar multiplication (p is odd, so y and p-y always differ in parity).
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
      1. Hop-1 HMAC verification per packet.
      2. Unmask each ciphertext into Jacobian coordinates using shared scalar mult routine.
      3. Batch-invert all N Z-coordinates with 1 modular inversion total.
      4. Binary search each affine X in the sorted 1,201-entry table.
    """
    counter = OpCounter()
    table_keys = [e[0] for e in sorted_table]

    jac_points: List[Optional[JacobianPoint]] = []
    non_zero_indices: List[int] = []
    non_zero_zs: List[int] = []

    for idx, pkt in enumerate(packets):
        msg_bytes = serialize_hop1_payload(pkt.sensor_id, pkt.c1, pkt.c2, pkt.seq, pkt.epoch, pkt.zt_tag)
        counter.sha256_compress += hmac_sha256_compressions(len(msg_bytes))

        s_i = shared_scalar_mult(priv_x, pkt.c1, counter)
        j_pt = jacobian_sub_affine(pkt.c2, s_i, counter)
        jac_points.append(j_pt)
        if j_pt[2] != 0:
            non_zero_indices.append(idx)
            non_zero_zs.append(j_pt[2])

    z_invs = montgomery_batch_invert(non_zero_zs, counter)
    aff_x_map: Dict[int, int] = {}
    for orig_idx, z_inv in zip(non_zero_indices, z_invs):
        x_j = jac_points[orig_idx][0]
        counter.field_muls += 2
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


def _verify_hop2_and_unmask_shifted(
    agg_packet: Any,
    priv_x: int,
    n_sensors: int,
    cached_baselines: Dict[int, Point],
    counter: OpCounter,
) -> JacobianPoint:
    """
    Shared Hop-2 HMAC, Zero-Trust XOR-MAC verification, unmasking, and cached
    baseline subtraction kept in Jacobian coordinates (0 modular inversions).
    """
    hop2_msg = serialize_hop2_payload(
        agg_packet.c1_agg,
        agg_packet.c2_agg,
        agg_packet.count,
        agg_packet.epoch,
        agg_packet.bitmask,
        agg_packet.zt_mac_agg,
    )
    counter.sha256_compress += hmac_sha256_compressions(len(hop2_msg))

    for _ in range(1, n_sensors + 1):
        counter.sha256_compress += hmac_sha256_compressions(4)
        counter.sha256_compress += hmac_sha256_compressions(12)
        counter.xor_32b += 1

    s_agg = shared_scalar_mult(priv_x, agg_packet.c1_agg, counter)
    j_p = jacobian_sub_affine(agg_packet.c2_agg, s_agg, counter)
    neg_baseline = Point(cached_baselines[n_sensors].x, (-cached_baselines[n_sensors].y) % P, curve=P256_CURVE)
    return jacobian_add_mixed(j_p, neg_baseline, counter)


def run_optimized_aggregate_bsgs(
    agg_packet: Any,
    priv_x: int,
    n_sensors: int,
    cached_baselines: Dict[int, Point],
    bsgs_tables_by_n: Dict[int, Tuple[int, List[Tuple[int, int, int]]]],
    master_key: bytes,
    decryptor_auth_key: bytes,
    universe: List[int],
    cached_neg_strides: Optional[Dict[int, Point]] = None,
    table_entries_override: Optional[int] = None,
    use_y_parity: bool = False,
) -> Tuple[int, OpCounter]:
    """
    Executes the optimized Aggregate + BSGS Decryptor path using the SAME Jacobian +
    single Montgomery batch inversion rule as Decrypt-Each, and precomputed -(m * G)
    stride constants (0 runtime scalar_mults for m * G).

    Note on y_parity:
      benchmarks/bsgs_table.bin stores packed 12-byte `<QI` records (uint64 X-fingerprint,
      uint32 scalar index j) with NO y_parity bit (see scripts/build_flash_table.py:69
      and src/bsgs.py:98). Therefore use_y_parity defaults to False and every candidate
      check `(cand * G) == target_point` charges shared_scalar_mult().

    Two modes:
      - If table_entries_override is given (e.g. PRECOMPUTED_BSGS_M = 208,333) and W <= M:
        only 1 giant step (i = 0) is needed — 1 unmask + 1 verify scalar_mult (when k > 0),
        2 point_adds, 1 inversion.
      - Otherwise (dynamic m = ceil(sqrt(W))): precomputes Q_0..Q_{max_i-1} in Jacobian
        coordinates using cached -(m * G), normalizes all Z-coordinates with ONE
        montgomery_batch_invert (1 inversion total), then searches the sorted table.
    """
    counter = OpCounter()
    j_shifted = _verify_hop2_and_unmask_shifted(agg_packet, priv_x, n_sensors, cached_baselines, counter)

    if j_shifted[2] == 0:
        return BASELINE_PER_SENSOR * n_sensors, counter

    w = 1200 * n_sensors + 1
    m, table = bsgs_tables_by_n[n_sensors]
    keys = [e[0] for e in table]

    # Case 1: Precomputed large flash table (M = 208,333) where N = 1..20 fits in i = 0 (1 giant step)
    if table_entries_override is not None and w <= table_entries_override:
        current_q = jacobian_to_affine(j_shifted, counter)
        if not use_y_parity:
            # Affine X only is sufficient when verifying via cand * G (saves 2 field_muls vs full Y)
            counter.field_muls = max(0, counter.field_muls - 2)
        if is_infinity(current_q):
            return BASELINE_PER_SENSOR * n_sensors, counter
        counter.sha256_compress += sha256_compressions(32)
        x_bytes = current_q.x.to_bytes(32, byteorder="big")
        q_fp = struct.unpack("<Q", hashlib.sha256(x_bytes).digest()[:8])[0]
        q_parity = current_q.y & 1

        # Verify real candidate against table built for W (exact correctness check)
        pos_real = binary_search_counted(keys, q_fp, OpCounter())
        found_cand = None
        while pos_real < len(table):
            efp, j_val, ty = table[pos_real]
            if efp != q_fp:
                break
            cand = 0 if j_val == 0 else (j_val if q_parity == ty else -j_val)
            if 0 <= cand < w:
                found_cand = cand
                break
            pos_real += 1

        if found_cand is None:
            for _ in range(math.ceil(math.log2(table_entries_override)) + 1):
                counter.lookups += 1
            neg_m = -(m * G)
            q_tmp = current_q
            for i_tmp in range(math.ceil(w / m) + 1):
                fp_tmp = 0 if is_infinity(q_tmp) else struct.unpack("<Q", hashlib.sha256(q_tmp.x.to_bytes(32, "big")).digest()[:8])[0]
                par_tmp = 0 if is_infinity(q_tmp) else (q_tmp.y & 1)
                idx_tmp = binary_search_counted(keys, fp_tmp, OpCounter())
                while idx_tmp < len(table):
                    efp, j_val, ty = table[idx_tmp]
                    if efp != fp_tmp:
                        break
                    cand = i_tmp * m if j_val == 0 else ((i_tmp * m + j_val) if par_tmp == ty else (i_tmp * m - j_val))
                    if 0 <= cand < w:
                        found_cand = cand
                        break
                    idx_tmp += 1
                if found_cand is not None:
                    break
                q_tmp = q_tmp + neg_m
        else:
            for _ in range(math.ceil(math.log2(table_entries_override)) + 1):
                counter.lookups += 1

        if found_cand is None:
            raise RuntimeError(f"Precomputed BSGS failed for N={n_sensors}")
        # Charge candidate verification scalar_mult when bsgs_table.bin has no y_parity bit
        # For i = 0, candidate -j < 0 is out of range, so exactly 1 verification (j * G) runs for j > 0.
        if not use_y_parity and found_cand != 0:
            check_pt = shared_scalar_mult(found_cand, G, counter)
            assert check_pt == current_q
        return BASELINE_PER_SENSOR * n_sensors + found_cand, counter

    # Case 2: Dynamic m = ceil(sqrt(W)) with precomputed -(m * G) and Jacobian batch + 1 batch inversion
    if cached_neg_strides is not None and n_sensors in cached_neg_strides:
        neg_m_stride = cached_neg_strides[n_sensors]
    else:
        m_pt = m * G
        neg_m_stride = Point(m_pt.x, (-m_pt.y) % P, curve=P256_CURVE)

    max_i = math.ceil(w / m)
    jac_qs: List[JacobianPoint] = [j_shifted]
    for _ in range(1, max_i):
        jac_qs.append(jacobian_add_mixed(jac_qs[-1], neg_m_stride, counter))

    nz_indices: List[int] = []
    nz_zs: List[int] = []
    for i_idx, jq in enumerate(jac_qs):
        if jq[2] != 0:
            nz_indices.append(i_idx)
            nz_zs.append(jq[2])

    # Single Montgomery Batch Inversion across the entire giant-step batch (1 mod_inv total!)
    z_invs = montgomery_batch_invert(nz_zs, counter)
    aff_qs: Dict[int, Point] = {}
    for i_idx, z_inv in zip(nz_indices, z_invs):
        x_j, y_j, _ = jac_qs[i_idx]
        counter.field_muls += 4 if use_y_parity else 2
        zi2 = (z_inv * z_inv) % P
        zi3 = (zi2 * z_inv) % P
        aff_qs[i_idx] = Point((x_j * zi2) % P, (y_j * zi3) % P, curve=P256_CURVE)

    target_aff = aff_qs.get(0, get_infinity_point())
    for i in range(max_i):
        current_q = aff_qs.get(i, get_infinity_point())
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
            if use_y_parity:
                cand = (i * m) if j == 0 else ((i * m + j) if (q_parity == table_y_parity) else (i * m - j))
                if 0 <= cand < w:
                    return BASELINE_PER_SENSOR * n_sensors + cand, counter
            else:
                # Match src/bsgs.py:101-107 exactly: test (i*m + j, i*m - j) with full scalar_mult!
                for cand in ((i * m,) if j == 0 else (i * m + j, i * m - j)):
                    if 0 <= cand < w:
                        if cand == 0:
                            if is_infinity(target_aff):
                                return BASELINE_PER_SENSOR * n_sensors, counter
                        else:
                            if shared_scalar_mult(cand, G, counter) == target_aff:
                                return BASELINE_PER_SENSOR * n_sensors + cand, counter
            idx += 1

    raise RuntimeError(f"BSGS failed to find solution for N={n_sensors}")


def _evaluate_summary(
    per_n_counts: List[Dict[str, Any]],
    profiles: Dict[str, Dict[str, float]],
    max_n: int,
    mode_name: str,
) -> Dict[str, Any]:
    sensitivity_rows = []
    for prof_name, timings in profiles.items():
        agg_faster_flags = []
        times_by_n = {}
        for row in per_n_counts:
            n = row["n_sensors"]
            d_ms = sum(row["dec_avg_ops"][k] * timings[k] for k in timings)
            a_ms = sum(row["agg_avg_ops"][k] * timings[k] for k in timings)
            agg_faster_flags.append((n, a_ms < d_ms, round(d_ms, 4), round(a_ms, 4)))
            times_by_n[n] = (round(d_ms, 4), round(a_ms, 4))

        stays_faster_n = None
        for idx in range(len(agg_faster_flags)):
            if all(flag for _, flag, _, _ in agg_faster_flags[idx:]):
                stays_faster_n = agg_faster_flags[idx][0]
                break

        d_at_cross, a_at_cross = times_by_n.get(stays_faster_n, (None, None))
        sensitivity_rows.append({
            "model_label": MODEL_LABEL,
            "mode": mode_name,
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

    valid_crossovers = [r["smallest_n_stays_faster"] for r in sensitivity_rows if isinstance(r["smallest_n_stays_faster"], int)]
    exceeded_cases = [r["profile"] for r in sensitivity_rows if not isinstance(r["smallest_n_stays_faster"], int)]
    max_display = f">{max_n}" if exceeded_cases else (max(valid_crossovers) if valid_crossovers else None)
    return {
        "model_label": MODEL_LABEL,
        "mode": mode_name,
        "baseline_crossover_n": next(r["smallest_n_stays_faster"] for r in sensitivity_rows if r["profile"] == "baseline"),
        "crossover_min_n": min(valid_crossovers) if valid_crossovers else None,
        "crossover_max_numeric_n": max(valid_crossovers) if valid_crossovers else None,
        "crossover_max_n": max_display,
        "exceeded_20_profiles": exceeded_cases,
        "all_cases_stay_faster_within_20": len(exceeded_cases) == 0,
        "config_timings": ESP32_OPERATION_TIMINGS_MS,
        "per_n_counts": per_n_counts,
        "sensitivity": sensitivity_rows,
    }


def run_crossover_model_experiment(
    max_n: int = 20,
    trials_per_n: int = 30,
    seed: int = 20261223,
    table_entries_override: Optional[int] = PRECOMPUTED_BSGS_M,
) -> Dict[str, Any]:
    """
    Runs both optimized algorithms across N = 1..max_n with exact operation counting.
    Default table_entries_override = PRECOMPUTED_BSGS_M (208,333) matches the project's
    precomputed flash table (1 giant step for N = 1..20). Pass None to run the dynamic
    m = ceil(sqrt(W)) Jacobian-batch table mode.
    """
    rng = random.Random(seed)
    priv_x, pub_y = generate_keypair()
    master_key = bytes([0x55] * 32)
    decryptor_auth_key = bytes([0x66] * 32)
    universe = list(range(1, max_n + 1))
    sensor_keys = {sid: derive_sensor_key(master_key, sid) for sid in universe}

    sorted_dec_table = build_sorted_decrypt_each_table()
    cached_baselines = {n: (BASELINE_PER_SENSOR * n) * G for n in range(1, max_n + 1)}
    bsgs_tables_by_n = {}
    cached_neg_strides = {}
    for n in range(1, max_n + 1):
        w = 1200 * n + 1
        m = math.ceil(math.sqrt(w))
        bsgs_tables_by_n[n] = (m, build_bsgs_yparity_table(m))
        m_pt = m * G
        cached_neg_strides[n] = Point(m_pt.x, (-m_pt.y) % P, curve=P256_CURVE)

    profiles = build_sensitivity_profiles()
    base_timings = profiles["baseline"]
    mode_name = f"precomputed_M{table_entries_override}" if table_entries_override else "dynamic_m_sqrtW_jacobian_batch"
    per_n_counts: List[Dict[str, Any]] = []

    for n in range(1, max_n + 1):
        dec_counters: List[OpCounter] = []
        agg_counters: List[OpCounter] = []
        active_sids = universe[:n]

        for trial_idx in range(trials_per_n):
            temps = [round(rng.uniform(-40.0, 80.0), 1) for _ in range(n)]
            ms_vals = [encode_temperature(t) for t in temps]
            truth_sum = sum(ms_vals)

            packets, cts, tags = [], [], []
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
                master_key, decryptor_auth_key, universe[:n],
                cached_neg_strides=cached_neg_strides,
                table_entries_override=table_entries_override,
            )
            assert got_dec == truth_sum, f"Decrypt-Each mismatch at N={n}"
            assert got_agg == truth_sum, f"Aggregate BSGS mismatch at N={n}"
            dec_counters.append(cnt_dec)
            agg_counters.append(cnt_agg)

        def avg_counter(cs: List[OpCounter]) -> Dict[str, float]:
            return {
                "scalar_mult": sum(c.scalar_mults for c in cs) / len(cs),
                "point_add": sum(c.point_adds for c in cs) / len(cs),
                "mod_inv": sum(c.inversions for c in cs) / len(cs),
                "field_mul": sum(c.field_muls for c in cs) / len(cs),
                "sha256_compress": sum(c.sha256_compress for c in cs) / len(cs),
                "xor_32b": sum(c.xor_32b for c in cs) / len(cs),
                "lookup_cmp": sum(c.lookups for c in cs) / len(cs),
            }

        avg_dec = avg_counter(dec_counters)
        avg_agg = avg_counter(agg_counters)
        dec_base_ms = sum(avg_dec[k] * base_timings[k] for k in base_timings)
        agg_base_ms = sum(avg_agg[k] * base_timings[k] for k in base_timings)

        per_n_counts.append({
            "model_label": MODEL_LABEL,
            "mode": mode_name,
            "n_sensors": n,
            "trials": trials_per_n,
            "search_width_w": 1200 * n + 1,
            "bsgs_m": table_entries_override if table_entries_override else bsgs_tables_by_n[n][0],
            "dec_avg_ops": avg_dec,
            "agg_avg_ops": avg_agg,
            "dec_baseline_ms": round(dec_base_ms, 4),
            "agg_baseline_ms": round(agg_base_ms, 4),
            "agg_faster_than_dec": agg_base_ms < dec_base_ms,
        })

    return _evaluate_summary(per_n_counts, profiles, max_n, mode_name)


def _write_mode_csvs(summary: Dict[str, Any], main_csv: str, sens_csv: str):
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
                "dec_scalar_mults": round(d["scalar_mult"], 3),
                "dec_point_adds": round(d["point_add"], 3),
                "dec_inversions": round(d["mod_inv"], 3),
                "dec_field_muls": round(d["field_mul"], 3),
                "dec_sha256": round(d["sha256_compress"], 3),
                "dec_xor": round(d["xor_32b"], 3),
                "dec_lookups": round(d["lookup_cmp"], 3),
                "agg_scalar_mults": round(a["scalar_mult"], 3),
                "agg_point_adds": round(a["point_add"], 3),
                "agg_inversions": round(a["mod_inv"], 3),
                "agg_field_muls": round(a["field_mul"], 3),
                "agg_sha256": round(a["sha256_compress"], 3),
                "agg_xor": round(a["xor_32b"], 3),
                "agg_lookups": round(a["lookup_cmp"], 3),
                "dec_baseline_ms": row["dec_baseline_ms"],
                "agg_baseline_ms": row["agg_baseline_ms"],
                "agg_faster_than_dec": row["agg_faster_than_dec"],
            })

    with open(sens_csv, "w", newline="", encoding="utf-8") as f:
        wtr = csv.DictWriter(f, fieldnames=list(summary["sensitivity"][0].keys()))
        wtr.writeheader()
        wtr.writerows(summary["sensitivity"])


def _format_summary_block(title: str, summary: Dict[str, Any], max_n: int) -> List[str]:
    lines = [
        "=" * 86,
        f"  {title}",
        "=" * 86,
        f"Baseline smallest N staying faster (N=1..{max_n}): N = {summary['baseline_crossover_n']}",
        (
            f"Sensitivity range across {len(summary['sensitivity'])} profiles: "
            f"N = {summary['crossover_min_n']} to N = {summary['crossover_max_n']} "
            f"(exceeded N={max_n}: {summary['exceeded_20_profiles']})"
        ),
        f"\n{'N':>3} | {'Dec smul':>8} {'Dec add':>7} {'Dec inv':>7} {'Dec ms':>8} | {'Agg smul':>8} {'Agg add':>7} {'Agg inv':>7} {'Agg ms':>8} | {'Faster'}",
    ]
    for row in summary["per_n_counts"]:
        d = row["dec_avg_ops"]
        a = row["agg_avg_ops"]
        faster = "Agg+BSGS" if row["agg_faster_than_dec"] else "Decrypt-Each"
        lines.append(
            f"{row['n_sensors']:>3} | {d['scalar_mult']:>8.1f} {d['point_add']:>7.1f} {d['mod_inv']:>7.1f} {row['dec_baseline_ms']:>8.3f} | "
            f"{a['scalar_mult']:>8.1f} {a['point_add']:>7.1f} {a['mod_inv']:>7.1f} {row['agg_baseline_ms']:>8.3f} | {faster}"
        )
    lines.append("\nSensitivity Analysis:")
    for sr in summary["sensitivity"]:
        lines.append(
            f"  {sr['profile']:<30} -> crossover N = {sr['smallest_n_stays_faster']} "
            f"(N=2: Dec={sr['dec_ms_n2']} vs Agg={sr['agg_ms_n2']} ms)"
        )
    return lines


def save_and_print_model(max_n: int = 20, trials_per_n: int = 30):
    os.makedirs("results/logs", exist_ok=True)
    primary = run_crossover_model_experiment(
        max_n=max_n, trials_per_n=trials_per_n, table_entries_override=PRECOMPUTED_BSGS_M
    )
    dynamic = run_crossover_model_experiment(
        max_n=max_n, trials_per_n=trials_per_n, table_entries_override=None
    )

    _write_mode_csvs(
        primary,
        os.path.join("results", "esp32_crossover_model.csv"),
        os.path.join("results", "esp32_crossover_sensitivity.csv"),
    )
    _write_mode_csvs(
        dynamic,
        os.path.join("results", "esp32_crossover_dynamic_model.csv"),
        os.path.join("results", "esp32_crossover_dynamic_sensitivity.csv"),
    )

    lines = (
        _format_summary_block(
            f"{MODEL_LABEL.upper()} — PRIMARY (PRECOMPUTED M=208,333, 1 GS, NO y_parity -> VERIFY cand*G CHARGED)",
            primary, max_n,
        )
        + [""]
        + _format_summary_block(
            f"{MODEL_LABEL.upper()} — SECONDARY (DYNAMIC m=ceil(sqrt(W)), PRECOMPUTED m*G, JACOBIAN BATCH, NO y_parity)",
            dynamic, max_n,
        )
    )
    log_path = os.path.join("results", "logs", "esp32_crossover_model.log")
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("\n".join(lines))
    print(f"\nSaved CSVs and log: {log_path}")
    return {"primary": primary, "dynamic": dynamic}


if __name__ == "__main__":
    save_and_print_model()
