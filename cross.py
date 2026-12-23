"""
Fine-grained Python software crossover sweep (Decrypt-Each vs BSGS)
and Kangaroo step-cap reliability comparison (4x, 8x, 16x sqrt(W)).
"""
exec(open("benchmark_software.py", encoding="utf-8").read().split("def dbits")[0])
import csv
import math
import os
import platform
import subprocess
import time

try:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
except Exception:
    commit = "UNKNOWN"

print("=== CROSSOVER & KANGAROO CAP SWEEP METADATA ===")
print("  timestamp:", time.strftime("%Y-%m-%d %H:%M:%S"))
print("  git_commit:", commit)
print("  python_version:", platform.python_version())
print("  platform:", platform.platform())
print("  processor:", platform.processor())

x, Y = generate_keypair()
lookup = {(m * G).x: m for m in range(100, 1301)}

cross_rows = []
# Test N = 1..15 to locate the empirical crossover unambiguously on the host machine
for N in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15):
    d, b = [], []
    trials = 200
    for _ in range(trials):
        msgs = [encode_temperature(random.uniform(-40, 80)) for _ in range(N)]
        cts = [encrypt(m, Y) for m in msgs]
        agg = aggregate_ciphertexts(cts)
        d.append(ms(lambda: sum(lookup[decrypt_point(c, x).x] for c in cts))[0])
        b.append(ms(lambda: bsgs(apply_interval_shift(decrypt_aggregate_point(agg, x), N), 1200 * N + 1))[0])
    d_med = round(statistics.median(d), 3)
    b_med = round(statistics.median(b), 3)
    print("cross", N, d_med, b_med, flush=True)
    cross_rows.append([N, 1200 * N + 1, trials, d_med, b_med, "BSGS" if b_med < d_med else "Decrypt-Each"])

cap_rows = []
for N in (10, 100):
    for cap in (4, 8, 16):
        random.seed(1)
        ok = 0
        trials = 100
        for _ in range(trials):
            W = 1200 * N + 1
            s = random.randrange(1, W)
            ok += int(
                solve_kangaroo(
                    s * G,
                    W,
                    d_bits=max(1, round(math.log2(W) / 2) - 4),
                    max_steps=cap * math.ceil(math.sqrt(W)),
                )[0] == s
            )
        print("kang", N, cap, ok, flush=True)
        cap_rows.append([N, 1200 * N + 1, f"{cap}*sqrt(W)", trials, ok, f"{ok}/{trials}"])

os.makedirs("results", exist_ok=True)
with open("results/crossover_sweep.csv", "w", newline="", encoding="utf-8") as f_c:
    w = csv.writer(f_c)
    w.writerow(["N", "W", "trials", "decrypt_each_ms", "bsgs_ms", "faster"])
    w.writerows(cross_rows)

with open("results/kangaroo_cap_comparison.csv", "w", newline="", encoding="utf-8") as f_k:
    w = csv.writer(f_k)
    w.writerow(["N", "W", "step_cap_formula", "trials", "successes", "rate_str"])
    w.writerows(cap_rows)

print("Saved: results/crossover_sweep.csv and results/kangaroo_cap_comparison.csv")
