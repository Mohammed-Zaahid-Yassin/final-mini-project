"""
Binary Flash Table Generator for ESP32 Memory-Mapped BSGS.
Generates sorted bsgs_table.bin containing 12-byte packed records (<QI).
"""

import argparse
import hashlib
import os
import struct
import time
from typing import List, Tuple
from fastecdsa.point import Point
from src.config import G, P256_CURVE
from src.elgamal import get_infinity_point


def generate_table(entries_count: int) -> List[Tuple[int, int]]:
    """
    Generates baby-step points j*G for j in [0, entries_count - 1]
    and extracts 64-bit truncated SHA-256 fingerprints of affine X.

    Returns:
        List of tuples: (fingerprint_uint64, j_uint32)
    """
    records: List[Tuple[int, int]] = []
    current_pt = get_infinity_point()

    t0 = time.time()
    for j in range(entries_count):
        if j == 0:
            current_pt = get_infinity_point()
            # Fingerprint for identity: 8 zero bytes
            fp_uint64 = 0
        elif j == 1:
            current_pt = G
            x_bytes = current_pt.x.to_bytes(32, byteorder="big")
            fp_bytes = hashlib.sha256(x_bytes).digest()[:8]
            fp_uint64 = struct.unpack("<Q", fp_bytes)[0]
        else:
            current_pt = current_pt + G
            x_bytes = current_pt.x.to_bytes(32, byteorder="big")
            fp_bytes = hashlib.sha256(x_bytes).digest()[:8]
            fp_uint64 = struct.unpack("<Q", fp_bytes)[0]

        records.append((fp_uint64, j))

    dt = time.time() - t0
    print(f"Generated {entries_count} baby steps in {dt:.2f}s ({entries_count / dt:.0f} pts/sec)")

    # Sort in ascending order by fingerprint for binary search
    t_sort = time.time()
    records.sort(key=lambda rec: rec[0])
    print(f"Sorted {entries_count} records in {time.time() - t_sort:.2f}s")

    return records


def write_binary_file(records: List[Tuple[int, int]], output_path: str):
    """
    Packs records into binary format:
        struct __attribute__((packed)) {
            uint64_t fingerprint; // 8 bytes, little-endian (<Q)
            uint32_t scalar_index;// 4 bytes, little-endian (<I)
        } bsgs_entry_t;           // 12 bytes total
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "wb") as f:
        for fp, j in records:
            f.write(struct.pack("<QI", fp, j))

    file_size = os.path.getsize(output_path)
    expected_size = len(records) * 12
    assert file_size == expected_size, f"Size mismatch: {file_size} != {expected_size}"
    print(f"Successfully wrote {output_path}: {file_size:,} bytes ({file_size / (1024*1024):.2f} MB)")


def verify_table_integrity(bin_path: str, entries_count: int):
    """Verifies that the binary file is strictly sorted and valid."""
    print("Verifying binary table integrity...")
    with open(bin_path, "rb") as f:
        data = f.read()

    assert len(data) == entries_count * 12, "File size does not match record count * 12"

    last_fp = -1
    for i in range(entries_count):
        offset = i * 12
        fp, j = struct.unpack_from("<QI", data, offset)
        assert fp >= last_fp, f"Ordering violation at index {i}: {fp} < {last_fp}"
        assert 0 <= j < entries_count, f"Index out of bounds at {i}: {j}"
        last_fp = fp

    print(f"Integrity check PASSED: {entries_count} entries verified in ascending order.")


def main():
    parser = argparse.ArgumentParser(description="Generate binary BSGS flash table for ESP32")
    parser.add_argument("--entries", type=int, default=208333, help="Number of baby-step entries (default: 208333 for 2.5MB partition)")
    parser.add_argument("--output", type=str, default="benchmarks/bsgs_table.bin", help="Output binary file path")
    args = parser.parse_args()

    print(f"Building BSGS Flash Table: m = {args.entries:,} entries -> {args.entries * 12:,} bytes")
    records = generate_table(args.entries)
    write_binary_file(records, args.output)
    verify_table_integrity(args.output, args.entries)


if __name__ == "__main__":
    main()

