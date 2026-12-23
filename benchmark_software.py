"""
Software-only benchmark of the Decryptor (Decrypt-Each vs BSGS vs Pollard's Kangaroo).
Uses the precomputed 208,333-entry table in benchmarks/bsgs_table.bin (<Q sorted)
and src/kangaroo.py default step cap (8 * ceil(sqrt(W)) loop iterations).

Run from repository root:
    python benchmark_software.py
"""
import sys
import os
import time
import math
import mmap
import struct
import random
import statistics
import csv
import platform
import subprocess

sys.path.insert(0, ".")
from src.config import G
from src.elgamal import generate_keypair, encrypt, decrypt_point, is_infinity
from src.encoding import encode_temperature
from src.aggregation import aggregate_ciphertexts, decrypt_aggregate_point, apply_interval_shift
from src.bsgs import compute_x_fingerprint
from src.kangaroo import solve_kangaroo

M = 208333
random.seed(7)
f = open("benchmarks/bsgs_table.bin", "rb")
tab = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
assert len(tab) == 12 * M
MG = M * G
NEG = MG * (-1 + 115792089210356248762697446949407573529996955224135760342422259061068512044369)


def bsgs(P, W):
    if is_infinity(P):
        return 0
    Q = P
    for i in range(W // M + 2):
        fp = struct.unpack("<Q", compute_x_fingerprint(Q))[0]
        lo, hi = 0, M
        while lo < hi:
            mid = (lo + hi) // 2
            if struct.unpack_from("<Q", tab, 12 * mid)[0] < fp:
                lo = mid + 1
            else:
                hi = mid
        if lo < M and struct.unpack_from("<Q", tab, 12 * lo)[0] == fp:
            j = struct.unpack("<I", tab[12 * lo + 8:12 * lo + 12])[0]
            for c in (i * M + j, i * M - j):
                if 0 <= c < W and c * G == P:
                    return c
        Q = Q + NEG
    return None


def ms(fn):
    t = time.perf_counter()
    out = fn()
    return (time.perf_counter() - t) * 1000.0, out


def dbits(W):
    return max(1, round(math.log2(W) / 2) - 4)


def get_git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "UNKNOWN"


def main():
    import importlib.metadata
    try:
        fastecdsa_ver = importlib.metadata.version("fastecdsa")
    except Exception:
        fastecdsa_ver = "unknown"

    meta = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "git_commit": get_git_commit(),
        "python_version": platform.python_version(),
        "fastecdsa_version": fastecdsa_ver,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "machine": platform.machine(),
        "kangaroo_default_cap": "8 * ceil(sqrt(W))",
    }
    print("=== SOFTWARE BENCHMARK METADATA ===")
    for k, v in meta.items():
        print(f"  {k}: {v}")

    x, Y = generate_keypair()
    lookup = {(m * G).x: m for m in range(100, 1301)}
    rows = []
    for N in (1, 2, 5, 10, 50, 100, 500, 1000, 2500):
        d, b, k, ok, kok = [], [], [], 0, 0
        T = 30 if N <= 500 else 10
        for _ in range(T):
            msgs = [encode_temperature(random.uniform(-40, 80)) for _ in range(N)]
            cts = [encrypt(m, Y) for m in msgs]
            agg = aggregate_ciphertexts(cts)
            W, truth = 1200 * N + 1, sum(msgs) - 100 * N
            t, got = ms(lambda: sum(lookup[decrypt_point(c, x).x] for c in cts))
            d.append(t)
            assert got == sum(msgs)
            shifted = lambda: apply_interval_shift(decrypt_aggregate_point(agg, x), N)
            t, got = ms(lambda: bsgs(shifted(), W))
            b.append(t)
            ok += int(got == truth)
            t, got = ms(lambda: solve_kangaroo(shifted(), W, d_bits=dbits(W))[0])
            k.append(t)
            kok += int(got == truth)
        r = [N, W, T, *(round(statistics.median(v), 3) for v in (d, b, k)), f"{ok}/{T}", f"{kok}/{T}"]
        rows.append(r)
        print(r, flush=True)

    os.makedirs("results/logs", exist_ok=True)
    csv_path = os.path.join("results", "software_benchmark.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as o:
        w = csv.writer(o)
        w.writerow("N W trials decrypt_each_ms bsgs_ms kangaroo_ms bsgs_ok kangaroo_ok".split())
        w.writerows(rows)
    print(f"Saved: {csv_path}")


if __name__ == "__main__":
    main()
