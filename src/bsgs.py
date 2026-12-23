"""
Bounded Baby-Step Giant-Step (BSGS) algorithm for NIST P-256.
Implements flash-resident compatible sorted table generation, 64-bit truncated
SHA-256 X-coordinate fingerprints, and rigorous Weierstrass +-Y symmetry resolution.
"""

import bisect
import hashlib
import math
import mmap
import struct
from typing import List, Tuple, Optional
from fastecdsa.point import Point
from src.config import G, P256_CURVE
from src.elgamal import is_infinity, point_to_bytes, get_infinity_point


def compute_x_fingerprint_uint64(pt: Point) -> int:
    """
    Computes the little-endian 64-bit unsigned integer fingerprint of affine X,
    matching the `<Q` packed binary ordering in benchmarks/bsgs_table.bin
    (produced by scripts/build_flash_table.py).
    """
    return struct.unpack("<Q", compute_x_fingerprint(pt))[0]


def verify_packed_table_sort_order(table_path: str) -> Tuple[bool, bool, int]:
    """
    Inspects a packed 12-byte (<QI) BSGS table binary file and reports:
        (sorted_by_le_uint64, sorted_by_raw_bytes, entry_count)
    """
    with open(table_path, "rb") as f:
        data = f.read()
    count = len(data) // 12
    le_ok = True
    be_ok = True
    prev_q = -1
    prev_b = b""
    for i in range(count):
        off = 12 * i
        q_val = struct.unpack_from("<Q", data, off)[0]
        raw_b = data[off:off + 8]
        if q_val < prev_q:
            le_ok = False
        if raw_b < prev_b:
            be_ok = False
        prev_q = q_val
        prev_b = raw_b
    return le_ok, be_ok, count


def binary_search_packed_table(tab_buffer, entries_count: int, target_fp_u64: int) -> int:
    """
    Lower-bound binary search over a 12-byte (<QI) table sorted ascending by
    little-endian uint64 fingerprint. Matches scripts/build_flash_table.py sort order.
    """
    low = 0
    high = entries_count
    while low < high:
        mid = (low + high) // 2
        mid_fp = struct.unpack_from("<Q", tab_buffer, 12 * mid)[0]
        if mid_fp < target_fp_u64:
            low = mid + 1
        else:
            high = mid
    return low


def solve_bsgs_mmap(
    target_point: Point,
    search_width: int,
    table_path: str = "benchmarks/bsgs_table.bin",
    entries_count: int = 208333,
) -> Optional[int]:
    """
    Solves bounded ECDLP target_point == x * G for x in [0, search_width - 1]
    using a precomputed packed (<QI) baby-step file sorted by little-endian uint64.
    Verifies both Weierstrass +-Y candidates via full point multiplication.
    """
    if is_infinity(target_point):
        return 0
    if search_width <= 0:
        return None

    m = entries_count
    m_stride = m * G
    negative_stride = Point(m_stride.x, (-m_stride.y) % P256_CURVE.p, curve=P256_CURVE)
    max_giant_steps = math.ceil(search_width / m) + 1

    with open(table_path, "rb") as f:
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            current_q = target_point
            for i in range(max_giant_steps):
                q_fp_u64 = compute_x_fingerprint_uint64(current_q)
                idx = binary_search_packed_table(mm, entries_count, q_fp_u64)
                while idx < entries_count:
                    entry_fp, j = struct.unpack_from("<QI", mm, 12 * idx)
                    if entry_fp != q_fp_u64:
                        break
                    for cand in (i * m + j, i * m - j):
                        if 0 <= cand < search_width:
                            if cand == 0:
                                if is_infinity(target_point):
                                    return 0
                            elif (cand * G) == target_point:
                                return cand
                    idx += 1

                if is_infinity(current_q):
                    current_q = negative_stride
                else:
                    current_q = current_q + negative_stride
        finally:
            mm.close()

    return None


def compute_x_fingerprint(pt: Point) -> bytes:
    """
    Derives an 8-byte (64-bit) fingerprint from the affine X-coordinate of a curve point.

    Algorithm:
        1. Extract affine X coordinate.
        2. Serialize as 32-byte big-endian integer.
        3. Compute SHA-256 hash.
        4. Truncate to first 8 bytes (64 bits).

    Collision Probability:
        For a table of m = 208,333 entries, the birthday collision probability across 64 bits is:
        P_collision approx m^2 / (2 * 2^64) approx (4.34 * 10^10) / (3.68 * 10^19) approx 1.17 * 10^-9.
        Any potential fingerprint collision is backstopped by full elliptic curve point verification.
    """
    if is_infinity(pt):
        return b"\x00" * 8
    x_bytes = pt.x.to_bytes(32, byteorder="big")
    return hashlib.sha256(x_bytes).digest()[:8]


def build_baby_step_table(m: int, curve=P256_CURVE) -> List[Tuple[bytes, int]]:
    """
    Constructs and sorts the baby-step table for j in [0, m - 1].

    Entries:
        List of (fingerprint: 8 bytes, j: int), sorted lexicographically by fingerprint
        to enable O(log m) binary search in RAM or mapped Flash.

    Complexity:
        Time: O(m) point additions + O(m log m) sorting.
        Space: 12 bytes per record in packed binary representation.
    """
    table: List[Tuple[bytes, int]] = []
    current_pt = get_infinity_point()

    # Pre-allocate / generate sequentially using point addition
    for j in range(m):
        if j == 0:
            current_pt = get_infinity_point()
            fp = compute_x_fingerprint(current_pt)
        elif j == 1:
            current_pt = G
            fp = compute_x_fingerprint(current_pt)
        else:
            current_pt = current_pt + G
            fp = compute_x_fingerprint(current_pt)

        table.append((fp, j))

    # Sort in-place by fingerprint for binary search
    table.sort(key=lambda item: item[0])
    return table


def solve_bsgs(
    target_point: Point,
    search_width: int,
    baby_step_table: Optional[List[Tuple[bytes, int]]] = None,
    m_steps: Optional[int] = None,
) -> Optional[int]:
    """
    Recovers the discrete logarithm x such that target_point == x * G for x in [0, search_width - 1].

    Mathematical Formulation:
        Let m = ceil(sqrt(W)).
        Any x in [0, W - 1] can be represented as: x = i * m + j (or i * m - j)
        where i, j in [0, m].
        Target equation: P = (i * m +- j) * G
        Rearranging: P - i * (m * G) = +- (j * G)

    Handling Weierstrass +-Y Symmetry:
        Because x(P) == x(-P) on short-Weierstrass curves, searching only by X-fingerprint
        yields candidate matches for both +jG and -jG.
        Candidates k = i*m + j and k = i*m - j are tested against the full curve point P.

    Returns:
        The recovered integer scalar x in [0, search_width - 1], or None if not found.
    """
    # 1. Check for Point at Infinity (x = 0)
    if is_infinity(target_point):
        return 0

    m = m_steps if m_steps is not None else math.ceil(math.sqrt(search_width))
    if m < 1:
        m = 1

    # 2. Build or reuse baby-step table
    table = baby_step_table if baby_step_table is not None else build_baby_step_table(m)

    # Fast extraction of keys for bisect
    table_keys = [entry[0] for entry in table]

    # 3. Precompute Giant-Step Stride: M_stride = m * G
    m_stride = m * G

    # 4. Giant-Step Search loop
    # Q_i = target_point - i * M_stride
    current_q = target_point
    negative_stride = Point(m_stride.x, (-m_stride.y) % P256_CURVE.p, curve=P256_CURVE)
    max_giant_steps = max(m + 1, math.ceil(search_width / m) + 1)

    for i in range(max_giant_steps):
        q_fp = compute_x_fingerprint(current_q)

        # Binary search for q_fp in table
        idx = bisect.bisect_left(table_keys, q_fp)
        # Check all adjacent matches with identical 8-byte fingerprint
        while idx < len(table) and table[idx][0] == q_fp:
            j = table[idx][1]

            # Candidate 1: x = i * m + j
            cand1 = i * m + j
            if 0 <= cand1 < search_width:
                if (cand1 * G) == target_point:
                    return cand1

            # Candidate 2: x = i * m - j (Weierstrass -Y symmetry)
            cand2 = i * m - j
            if 0 <= cand2 < search_width:
                if (cand2 * G) == target_point:
                    return cand2

            idx += 1

        # Advance giant step: Q_{i+1} = Q_i - M_stride
        if is_infinity(current_q):
            current_q = negative_stride
        else:
            current_q = current_q + negative_stride

    return None
