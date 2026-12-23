"""
Automated unit and differential tests for BSGS and Pollard's Kangaroo.
Verifies discrete logarithm recovery against known scalars and brute force.
"""

import pytest
from src.config import G
from src.bsgs import solve_bsgs, build_baby_step_table
from src.kangaroo import solve_kangaroo


class TestBSGSAndKangarooAlgorithms:
    """Tests bounded discrete logarithm recovery algorithms."""

    @pytest.mark.parametrize("target_scalar, search_width", [
        (0, 100),       # Point at Infinity / lower bound
        (1, 100),       # Base step
        (42, 1000),     # Small nominal
        (735, 1201),    # Single sensor room temperature
        (1200, 1201),   # Single sensor upper bound
        (3332, 6001),   # 5-sensor aggregate sum
    ])
    def test_bsgs_scalar_recovery(self, target_scalar, search_width):
        target_point = target_scalar * G
        recovered = solve_bsgs(target_point, search_width)
        assert recovered == target_scalar, f"BSGS failed to recover {target_scalar}"

    @pytest.mark.parametrize("target_scalar, search_width", [
        (0, 100),       # Point at Infinity
        (15, 500),
        (250, 1201),
        (735, 2000),
        (1500, 4000),
    ])
    def test_kangaroo_scalar_recovery(self, target_scalar, search_width):
        target_point = target_scalar * G
        recovered, metrics = solve_kangaroo(target_point, search_width, d_bits=2)
        assert recovered == target_scalar, f"Kangaroo failed to recover {target_scalar}"
        assert metrics["dp_count"] <= 1024, "DP table occupancy exceeded 1024 limit"
        assert metrics["timed_out"] is False

    def test_differential_agreement_bsgs_vs_kangaroo(self):
        # Differential verification: Both algorithms must agree identically
        w = 3000
        scalars = [0, 5, 100, 735, 1200, 2400]
        for s in scalars:
            pt = s * G
            bsgs_sol = solve_bsgs(pt, w)
            kang_sol, _ = solve_kangaroo(pt, w, d_bits=2)
            assert bsgs_sol == s
            assert kang_sol == s
            assert bsgs_sol == kang_sol

    def test_bsgs_target_outside_interval_returns_none(self):
        # Target x = 2000 is outside W = 1000
        target = 2000 * G
        assert solve_bsgs(target, search_width=1000) is None

    def test_kangaroo_default_step_cap_is_8_sqrt_w(self):
        # Force timeout on an impossible point outside search_width (or verify cap by monkeypatching)
        # Verify default step cap == 8 * ceil(sqrt(W)) using a scalar outside [0, W-1]
        import math
        w = 400
        impossible_target = 999 * G
        recovered, metrics = solve_kangaroo(impossible_target, search_width=w, d_bits=1)
        assert recovered is None
        assert metrics["timed_out"] is True
        assert metrics["total_steps"] == 8 * math.ceil(math.sqrt(w))

    def test_bsgs_table_bin_sort_order_and_mmap_lookup(self):
        import os
        from src.bsgs import verify_packed_table_sort_order, solve_bsgs_mmap
        bin_path = "benchmarks/bsgs_table.bin"
        if not os.path.exists(bin_path):
            pytest.skip("benchmarks/bsgs_table.bin not present")
        le_sorted, byte_sorted, count = verify_packed_table_sort_order(bin_path)
        assert count == 208333
        assert le_sorted is True
        assert byte_sorted is False  # Stored little-endian uint64 (<Q), not big-endian byte order

        # Test lookup inside first block (i = 0) and across multiple strides (cand > 208333, +/-Y)
        for k, w in [(0, 1201), (735, 1201), (208332, 300000), (208333, 300000), (416600, 500000), (416700, 500000)]:
            assert solve_bsgs_mmap(k * G, w, bin_path, count) == k
