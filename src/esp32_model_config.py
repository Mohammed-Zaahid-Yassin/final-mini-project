"""
Single Configuration File for the ESP32 Analytical Crossover Model.

IMPORTANT:
    All timing constants in this file are marked ASSUMED because NO verified
    ESP32 hardware execution logs or cited per-primitive ESP-IDF benchmarks
    exist in this workspace. All model outputs derived from this configuration
    MUST carry the label: "ESP32 analytical model, not measured".
"""

from typing import Dict, Any

MODEL_LABEL = "ESP32 analytical model, not measured"

# Single authoritative dictionary of assumed ESP32 operation timings (ms).
# Every entry records its exact value, status ("ASSUMED" unless backed by a
# verified external source cited in `source`), unit, and operational role.
ESP32_OPERATION_TIMINGS_MS: Dict[str, Dict[str, Any]] = {
    "scalar_mult": {
        "time_ms": 10.0,
        "status": "ASSUMED",
        "source": "ASSUMED (hardware MPI P-256 variable-point k*P; no ESP32 measurement log in repo)",
        "description": "Single NIST P-256 variable-point scalar multiplication via assumed MPI accelerator (used equally by both paths)",
    },
    "point_add": {
        "time_ms": 0.15,
        "status": "ASSUMED",
        "source": "ASSUMED (Jacobian/mixed EC point addition; no ESP32 measurement log in repo)",
        "description": "Elliptic curve point addition / subtraction arithmetic excluding modular inversion",
    },
    "mod_inv": {
        "time_ms": 0.90,
        "status": "ASSUMED",
        "source": "ASSUMED (256-bit modular inversion mod p; no ESP32 measurement log in repo)",
        "description": "Modular inverse in GF(p) via Mbed TLS MPI",
    },
    "field_mul": {
        "time_ms": 0.008,
        "status": "ASSUMED",
        "source": "ASSUMED (single 256-bit GF(p) modular mult/sqr; no ESP32 measurement log in repo)",
        "description": "Modular multiplication / squaring mod p used in Montgomery batch inversion and affine conversion",
    },
    "sha256_compress": {
        "time_ms": 0.003,
        "status": "ASSUMED",
        "source": "ASSUMED (hardware SHA-256 single 64-byte compression block; no ESP32 measurement log in repo)",
        "description": "Single 64-byte SHA-256 block compression used inside HMAC and BSGS X-coordinate hashing",
    },
    "xor_32b": {
        "time_ms": 0.0001,
        "status": "ASSUMED",
        "source": "ASSUMED (32-byte XOR accumulate across 8x 32-bit registers; no ESP32 measurement log in repo)",
        "description": "Bitwise XOR accumulation of one 32-byte participation tag",
    },
    "lookup_cmp": {
        "time_ms": 0.002,
        "status": "ASSUMED",
        "source": "ASSUMED (single binary-search comparison step; no ESP32 measurement log in repo)",
        "description": "One binary-search comparison in a sorted lookup table (RAM or cached flash mmap)",
    },
}


def build_sensitivity_profiles() -> Dict[str, Dict[str, float]]:
    """
    Constructs all required sensitivity timing profiles:
      1. baseline (1.0x all timings)
      2. Each individual timing parameter at 0.5x and 2.0x (one-at-a-time)
      3. worst_overhead_vs_best_smul: scalar_mult at 0.5x (best-case) while all
         other overhead timings are at 2.0x (worst-case)
    """
    base = {k: float(v["time_ms"]) for k, v in ESP32_OPERATION_TIMINGS_MS.items()}
    profiles: Dict[str, Dict[str, float]] = {"baseline": dict(base)}

    for key in base:
        lo = dict(base)
        lo[key] = base[key] * 0.5
        profiles[f"{key}@0.5x"] = lo

        hi = dict(base)
        hi[key] = base[key] * 2.0
        profiles[f"{key}@2.0x"] = hi

    worst_overhead = {
        k: (base[k] * 0.5 if k == "scalar_mult" else base[k] * 2.0)
        for k in base
    }
    profiles["worst_overhead_vs_best_smul"] = worst_overhead
    return profiles
