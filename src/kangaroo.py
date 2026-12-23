"""
Bounded Pollard's Kangaroo algorithm with Distinguished Points (DP) for NIST P-256.
Implements bounded DP tables (R_max = 1024), deterministic jump selection,
and rigorous collision verification.
"""

import hashlib
import math
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional, Any
from fastecdsa.point import Point
from src.config import G, P256_CURVE, ERR_DLP_TIMEOUT
from src.elgamal import is_infinity


@dataclass
class DPRecord:
    """Represents a Distinguished Point stored in the memory-bounded trap table."""
    fingerprint: bytes  # 8-byte truncated SHA-256
    distance: int       # Cumulative walk distance
    walk_type: int      # 0 = Tame, 1 = Wild
    point: Point        # Full point for collision equality verification


def compute_dp_fingerprint(pt: Point) -> bytes:
    """Computes an 8-byte fingerprint from the affine X-coordinate."""
    if is_infinity(pt):
        return b"\x00" * 8
    x_bytes = pt.x.to_bytes(32, byteorder="big")
    return hashlib.sha256(x_bytes).digest()[:8]


def is_distinguished_point(pt: Point, d_bits: int) -> bool:
    """
    Checks if a point satisfies the Distinguished Point predicate.

    Predicate:
        LSB_d(Trunc_64(SHA256(X_affine))) == 0
    """
    if is_infinity(pt):
        return True
    if d_bits <= 0:
        return True

    fp = compute_dp_fingerprint(pt)
    # Convert first 4 bytes to integer to inspect lowest d bits
    fp_int = int.from_bytes(fp[:4], byteorder="little")
    mask = (1 << d_bits) - 1
    return (fp_int & mask) == 0


def build_jump_table(k_jumps: int = 20, w: int = 10000) -> Tuple[List[int], List[Point]]:
    """
    Constructs deterministic jump distances and corresponding curve points.

    Jump Distance Calibration:
        Mean jump size is set to approximately 0.5 * sqrt(W) / k.
        For fixed k=20, distances follow powers or geometric intervals scaled to search width.
    """
    # Scale base jump size to search width
    mean_jump = max(1, int(0.5 * math.sqrt(w)))
    distances: List[int] = []
    points: List[Point] = []

    for r in range(k_jumps):
        # Deterministic pseudo-random jump sizes clustered around mean_jump
        step = max(1, int(mean_jump * (4 / 3) ** (r - k_jumps // 2)))
        distances.append(step)
        points.append(step * G)

    return distances, points


def solve_kangaroo(
    target_point: Point,
    search_width: int,
    d_bits: int = 4,
    k_jumps: int = 20,
    max_steps: Optional[int] = None,
    max_dp_records: int = 1024,
) -> Tuple[Optional[int], Dict[str, Any]]:
    """
    Recovers discrete logarithm x in [0, search_width - 1] such that target_point == x * G.

    Procedure:
        1. Short-circuit if target is Point at Infinity (x = 0).
        2. Tame kangaroo starts at W // 2.
        3. Wild kangaroo starts at target_point.
        4. Both jump deterministically: jump_idx = X_affine % k_jumps.
        5. Trap table stores at most max_dp_records entries.
        6. When Wild collides with Tame:
           x_found = x_tame_start + d_tame - d_wild
        7. Returns (x_found, metrics_dict).
    """
    metrics: Dict[str, Any] = {
        "steps_tame": 0,
        "steps_wild": 0,
        "total_steps": 0,
        "dp_count": 0,
        "collisions_checked": 0,
        "timed_out": False,
    }

    # 1. Point at Infinity lower bound
    if is_infinity(target_point):
        return 0, metrics

    # 2. Determine step cap: S_max = 8 * ceil(sqrt(W)) loop iterations (2 steps/iter)
    sqrt_w = math.ceil(math.sqrt(search_width))
    step_cap = max_steps if max_steps is not None else 8 * sqrt_w

    # 3. Precompute jump table
    jump_distances, jump_points = build_jump_table(k_jumps, search_width)

    # 4. Initialize Tame walk
    x_tame_start = search_width // 2
    p_tame = x_tame_start * G
    d_tame = 0

    # Initialize Wild walk
    p_wild = target_point
    d_wild = 0

    # DP Table: key = 8-byte fingerprint, value = list of DPRecords
    dp_table: Dict[bytes, List[DPRecord]] = {}
    dp_count = 0

    # Interleaved walks: step tame then step wild
    for step in range(step_cap):
        metrics["total_steps"] += 1

        # --- Tame Step ---
        metrics["steps_tame"] += 1
        r_tame = p_tame.x % k_jumps
        p_tame = p_tame + jump_points[r_tame]
        d_tame += jump_distances[r_tame]

        if is_distinguished_point(p_tame, d_bits):
            fp_tame = compute_dp_fingerprint(p_tame)
            rec_tame = DPRecord(fingerprint=fp_tame, distance=d_tame, walk_type=0, point=p_tame)

            # Check if Wild already landed here
            if fp_tame in dp_table:
                for existing in dp_table[fp_tame]:
                    if existing.walk_type == 1:  # Wild match
                        metrics["collisions_checked"] += 1
                        if existing.point == p_tame:
                            x_cand = x_tame_start + d_tame - existing.distance
                            if 0 <= x_cand < search_width and (x_cand * G) == target_point:
                                metrics["dp_count"] = dp_count
                                return x_cand, metrics

            if dp_count < max_dp_records:
                dp_table.setdefault(fp_tame, []).append(rec_tame)
                dp_count += 1

        # --- Wild Step ---
        metrics["steps_wild"] += 1
        r_wild = p_wild.x % k_jumps
        p_wild = p_wild + jump_points[r_wild]
        d_wild += jump_distances[r_wild]

        if is_distinguished_point(p_wild, d_bits):
            fp_wild = compute_dp_fingerprint(p_wild)
            rec_wild = DPRecord(fingerprint=fp_wild, distance=d_wild, walk_type=1, point=p_wild)

            # Check if Tame already landed here
            if fp_wild in dp_table:
                for existing in dp_table[fp_wild]:
                    if existing.walk_type == 0:  # Tame match
                        metrics["collisions_checked"] += 1
                        if existing.point == p_wild:
                            x_cand = x_tame_start + existing.distance - d_wild
                            if 0 <= x_cand < search_width and (x_cand * G) == target_point:
                                metrics["dp_count"] = dp_count
                                return x_cand, metrics

            if dp_count < max_dp_records:
                dp_table.setdefault(fp_wild, []).append(rec_wild)
                dp_count += 1

    # Reached step cap without verified collision
    metrics["timed_out"] = True
    metrics["dp_count"] = dp_count
    return None, metrics
