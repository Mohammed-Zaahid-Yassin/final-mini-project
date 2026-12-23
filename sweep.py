"""
Wide-interval BSGS domain sweep benchmark (bits in {16, 20, 24, 28, 32}).
Uses benchmarks/bsgs_table.bin (M = 208,333 entries).
"""
exec(open("benchmark_software.py", encoding="utf-8").read().split("def dbits")[0])
import csv
import os
import platform
import subprocess
import time

try:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
except Exception:
    commit = "UNKNOWN"

print("=== DOMAIN SWEEP METADATA ===")
print("  timestamp:", time.strftime("%Y-%m-%d %H:%M:%S"))
print("  git_commit:", commit)
print("  python_version:", platform.python_version())
print("  platform:", platform.platform())
print("  processor:", platform.processor())

os.makedirs("results", exist_ok=True)
csv_path = os.path.join("results", "domain_sweep.csv")
with open(csv_path, "w", newline="", encoding="utf-8") as o:
    w = csv.writer(o)
    w.writerow("bits max_giant_steps bsgs_ms ok".split())
    for bits in (16, 20, 24, 28, 32):
        W = 2 ** bits
        t_ = []
        ok = 0
        for _ in range(15):
            s = random.randrange(1, W)
            P = s * G
            t, got = ms(lambda: bsgs(P, W))
            t_.append(t)
            ok += int(got == s)
        r = [bits, W // M + 1, round(statistics.median(t_), 2), f"{ok}/15"]
        w.writerow(r)
        print(r, flush=True)
print(f"Saved: {csv_path}")
