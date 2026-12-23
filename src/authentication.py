"""
Two-hop authentication and Zero-Trust participation architecture.
Implements Zero-Trust key derivation, epoch-bound participation tags,
XOR-homomorphic MAC aggregation, and two-layer packet authentication.
"""

from dataclasses import dataclass
import hashlib
import hmac
import math
import struct
from typing import Sequence, List, Dict, Tuple, Optional, Union
from fastecdsa.point import Point
from src.config import (
    POINT_SEC1_BYTES,
    HMAC_KEY_BYTES,
    ERR_ZT_AUTH_FAIL,
    ERR_HOP1_AUTH_FAIL,
    ERR_HOP2_AUTH_FAIL,
)
from src.elgamal import (
    point_to_bytes,
    bytes_to_point,
    is_point_on_curve,
    Ciphertext,
)

# Domain separation tags to prevent cross-protocol collision attacks
HOP1_DOMAIN_TAG: bytes = b"PPA-IOT-HOP1-SENSOR-V2"
HOP2_DOMAIN_TAG: bytes = b"PPA-IOT-HOP2-AGGREGATOR-V2"
ZT_KEY_DOMAIN_TAG: bytes = b"PPA-IOT-ZT-KEYDERIVE-V2"


def sensor_id_to_int(sid: Union[int, str]) -> int:
    """Converts a sensor identifier (int or canonical string) to an integer index."""
    if isinstance(sid, int):
        if sid < 0 or sid > 0xFFFFFFFF:
            raise ValueError(f"Sensor ID {sid} exceeds 32-bit unsigned range")
        return sid
    if isinstance(sid, str):
        # Extract numeric portion if formatted like 'sensor_001' or 's1'
        digits = "".join(ch for ch in sid if ch.isdigit())
        if digits:
            val = int(digits)
            if val < 0 or val > 0xFFFFFFFF:
                raise ValueError(f"Sensor ID {sid} exceeds 32-bit unsigned range")
            return val
    raise ValueError(f"Cannot parse sensor ID '{sid}' to a 32-bit integer index")


# ---------------------------------------------------------------------------
# Zero-Trust Key Derivation & Participation XOR-MAC (Week 2 Specification)
# ---------------------------------------------------------------------------

def derive_sensor_key(master_key: bytes, sensor_id: Union[int, str]) -> bytes:
    """
    Derives a 32-byte per-sensor symmetric key from the Decryptor's master key.

    Formula:
        K_i = HMAC_SHA256(K_master, pack_>I(sensor_id))

    Properties:
        - O(1) key storage: Decryptor stores only K_master and derives K_i on the fly.
        - Domain separation: Key derivation uses big-endian 32-bit integer encoding.
    """
    if len(master_key) < 16:
        raise ValueError("Master key must be at least 16 bytes")
    sid_int = sensor_id_to_int(sensor_id)
    sid_packed = struct.pack(">I", sid_int)
    return hmac.new(master_key, sid_packed, hashlib.sha256).digest()


def compute_zt_tag(sensor_key: bytes, sensor_id: Union[int, str], epoch: int) -> bytes:
    """
    Computes an epoch-bound Zero-Trust participation tag for a sensor.

    Formula:
        T_i = HMAC_SHA256(K_i, pack_>I(sensor_id) || pack_>Q(epoch))

    Purpose:
        Cryptographically indicates that sensor_id holds K_i and generated a tag
        for this specific epoch, enabling detection of claimed offline participants.

    Security Limitation:
        The XOR participation tag does NOT cover the ciphertext (C1_i, C2_i).
        Therefore, it does NOT prove that the aggregate ciphertext contains the exact
        readings from the listed sensors or that homomorphic addition was performed honestly.
    """
    if len(sensor_key) < 16:
        raise ValueError("Sensor key must be at least 16 bytes")
    sid_int = sensor_id_to_int(sensor_id)
    payload = struct.pack(">I", sid_int) + struct.pack(">Q", epoch)
    return hmac.new(sensor_key, payload, hashlib.sha256).digest()


def xor_tags(tag_list: Sequence[bytes]) -> bytes:
    """
    Combines an arbitrary list of 32-byte participation tags via bitwise XOR.

    Formula:
        MAC_agg = big_oplus_{i in Active} T_i

    Self-Cancellation Warning:
        XOR has the property that A ^ A = 0. The Aggregator must enforce duplicate
        suppression so that no sensor tag is XORed twice in the same epoch.
    """
    if not tag_list:
        return b"\x00" * 32

    accum = bytearray(32)
    for tag in tag_list:
        if len(tag) != 32:
            raise ValueError(f"Expected 32-byte tag, got {len(tag)} bytes")
        for i in range(32):
            accum[i] ^= tag[i]

    return bytes(accum)


def verify_zt_mac(
    master_key: bytes,
    bitmask: bytes,
    epoch: int,
    received_mac_agg: bytes,
    sensor_universe: Sequence[Union[int, str]],
) -> bool:
    """
    Reconstructs and verifies the aggregate Zero-Trust participation XOR-MAC.

    Procedure on Decryptor:
        1. Identifies active sensors from the bitmask.
        2. In O(1) memory, for each active sensor i:
           - Derives K_i = derive_sensor_key(K_master, sid_i)
           - Computes T_i = compute_zt_tag(K_i, sid_i, epoch)
        3. Computes expected MAC_agg = big_oplus T_i.
        4. Compares with received_mac_agg in constant time.
    """
    if not isinstance(received_mac_agg, (bytes, bytearray)) or len(received_mac_agg) != 32:
        return False

    active_sensors = decode_bitmask_sensors(bitmask, sensor_universe)
    if not active_sensors:
        return hmac.compare_digest(b"\x00" * 32, received_mac_agg)

    expected_tags = []
    for sid in active_sensors:
        ki = derive_sensor_key(master_key, sid)
        ti = compute_zt_tag(ki, sid, epoch)
        expected_tags.append(ti)

    expected_mac_agg = xor_tags(expected_tags)
    return hmac.compare_digest(expected_mac_agg, received_mac_agg)


# ---------------------------------------------------------------------------
# Bitmask Manipulation Functions
# ---------------------------------------------------------------------------

def build_bitmask(
    reporting_sensor_ids: Sequence[Union[int, str]],
    sensor_universe: Sequence[Union[int, str]],
) -> bytes:
    """
    Constructs a compact binary bitmask indicating which sensors in the universe reported.

    Format:
        For U sensors, bitmask length is ceil(U / 8) bytes.
        Sensor at index i in sensor_universe sets bit (i % 8) in byte (i // 8).
    """
    if not sensor_universe:
        raise ValueError("Sensor universe cannot be empty")

    universe_map = {str(sid): idx for idx, sid in enumerate(sensor_universe)}
    total_sensors = len(sensor_universe)
    n_bytes = math.ceil(total_sensors / 8)
    mask = bytearray(n_bytes)

    for sid in reporting_sensor_ids:
        s_key = str(sid)
        if s_key not in universe_map:
            raise ValueError(f"Unknown sensor ID '{sid}' not in sensor universe")
        idx = universe_map[s_key]
        byte_idx = idx // 8
        bit_idx = idx % 8
        mask[byte_idx] |= (1 << bit_idx)

    return bytes(mask)


def count_bitmask_sensors(bitmask: bytes) -> int:
    """Computes the Hamming weight (number of set bits) in a bitmask."""
    count = 0
    for byte in bitmask:
        count += bin(byte).count("1")
    return count


def decode_bitmask_sensors(
    bitmask: bytes,
    sensor_universe: Sequence[Union[int, str]],
) -> List[Union[int, str]]:
    """
    Recovers the list of reporting sensor IDs from a bitmask and sensor universe.
    """
    expected_bytes = math.ceil(len(sensor_universe) / 8)
    if len(bitmask) != expected_bytes:
        raise ValueError(
            f"Bitmask length mismatch: expected {expected_bytes} bytes for {len(sensor_universe)} sensors, got {len(bitmask)}"
        )

    reporting = []
    for idx, sid in enumerate(sensor_universe):
        byte_idx = idx // 8
        bit_idx = idx % 8
        if (bitmask[byte_idx] >> bit_idx) & 1:
            reporting.append(sid)
    return reporting


# ---------------------------------------------------------------------------
# Hop-1: Sensor -> Aggregator (Ciphertext Integrity Tag)
# ---------------------------------------------------------------------------

def serialize_hop1_payload(
    sensor_id: Union[int, str],
    c1: Point,
    c2: Point,
    seq: int,
    epoch: int,
    zt_tag: bytes,
) -> bytes:
    """
    Deterministically serializes the Hop-1 payload for HMAC computation.

    Format:
        HOP1_DOMAIN_TAG (23 bytes)
        || sensor_id (4 bytes uint32 big-endian)
        || C1 (65 bytes SEC1)
        || C2 (65 bytes SEC1)
        || Seq (8 bytes uint64 big-endian)
        || Epoch (8 bytes uint64 big-endian)
        || zt_tag (32 bytes)
    """
    sid_int = sensor_id_to_int(sensor_id)
    sid_bytes = struct.pack(">I", sid_int)
    c1_bytes = point_to_bytes(c1)
    c2_bytes = point_to_bytes(c2)
    seq_bytes = struct.pack(">Q", seq)
    epoch_bytes = struct.pack(">Q", epoch)

    if len(zt_tag) != 32:
        raise ValueError(f"Zero-Trust tag must be 32 bytes, got {len(zt_tag)}")

    return (
        HOP1_DOMAIN_TAG
        + sid_bytes
        + c1_bytes
        + c2_bytes
        + seq_bytes
        + epoch_bytes
        + zt_tag
    )


def compute_hop1_mac(
    sensor_key: bytes,
    sensor_id: Union[int, str],
    c1: Point,
    c2: Point,
    seq: int,
    epoch: int,
    zt_tag: bytes,
) -> bytes:
    """Computes an HMAC-SHA256 authentication tag for Hop-1."""
    if len(sensor_key) < 16:
        raise ValueError("Sensor authentication key must be at least 16 bytes")
    payload = serialize_hop1_payload(sensor_id, c1, c2, seq, epoch, zt_tag)
    return hmac.new(sensor_key, payload, hashlib.sha256).digest()


def verify_hop1_mac(
    sensor_key: bytes,
    sensor_id: Union[int, str],
    c1: Point,
    c2: Point,
    seq: int,
    epoch: int,
    zt_tag: bytes,
    mac: bytes,
) -> bool:
    """Verifies a Hop-1 HMAC tag in constant time."""
    if not isinstance(mac, (bytes, bytearray)) or len(mac) != 32:
        return False
    expected = compute_hop1_mac(sensor_key, sensor_id, c1, c2, seq, epoch, zt_tag)
    return hmac.compare_digest(expected, mac)


@dataclass(frozen=True)
class SensorPacket:
    """Represents an authenticated telemetry packet from a sensor to the aggregator."""
    sensor_id: Union[int, str]
    c1: Point
    c2: Point
    seq: int
    epoch: int
    zt_tag: bytes
    mac: bytes

    def ciphertext(self) -> Ciphertext:
        return Ciphertext(c1=self.c1, c2=self.c2)


# ---------------------------------------------------------------------------
# Hop-2: Aggregator -> Decryptor
# ---------------------------------------------------------------------------

def serialize_hop2_payload(
    c1_agg: Point,
    c2_agg: Point,
    n_count: int,
    epoch: int,
    bitmask: bytes,
    zt_mac_agg: bytes,
) -> bytes:
    """
    Deterministically serializes the Hop-2 payload for HMAC computation.

    Format:
        HOP2_DOMAIN_TAG (27 bytes)
        || C1_agg (65 bytes SEC1)
        || C2_agg (65 bytes SEC1)
        || N_count (4 bytes uint32 big-endian)
        || Epoch (8 bytes uint64 big-endian)
        || len(bitmask) (2 bytes uint16 big-endian)
        || bitmask (raw bytes)
        || zt_mac_agg (32 bytes XOR-MAC)
    """
    c1_bytes = point_to_bytes(c1_agg)
    c2_bytes = point_to_bytes(c2_agg)
    n_bytes = struct.pack(">I", n_count)
    epoch_bytes = struct.pack(">Q", epoch)
    len_bitmask = struct.pack(">H", len(bitmask))

    if len(zt_mac_agg) != 32:
        raise ValueError(f"Aggregate ZT MAC must be 32 bytes, got {len(zt_mac_agg)}")

    return (
        HOP2_DOMAIN_TAG
        + c1_bytes
        + c2_bytes
        + n_bytes
        + epoch_bytes
        + len_bitmask
        + bitmask
        + zt_mac_agg
    )


def compute_hop2_mac(
    decryptor_key: bytes,
    c1_agg: Point,
    c2_agg: Point,
    n_count: int,
    epoch: int,
    bitmask: bytes,
    zt_mac_agg: bytes,
) -> bytes:
    """Computes an HMAC-SHA256 authentication tag for Hop-2."""
    if len(decryptor_key) < 16:
        raise ValueError("Decryptor authentication key must be at least 16 bytes")
    payload = serialize_hop2_payload(c1_agg, c2_agg, n_count, epoch, bitmask, zt_mac_agg)
    return hmac.new(decryptor_key, payload, hashlib.sha256).digest()


def verify_hop2_mac(
    decryptor_key: bytes,
    c1_agg: Point,
    c2_agg: Point,
    n_count: int,
    epoch: int,
    bitmask: bytes,
    zt_mac_agg: bytes,
    mac: bytes,
) -> bool:
    """Verifies a Hop-2 HMAC tag in constant time."""
    if not isinstance(mac, (bytes, bytearray)) or len(mac) != 32:
        return False
    expected = compute_hop2_mac(decryptor_key, c1_agg, c2_agg, n_count, epoch, bitmask, zt_mac_agg)
    return hmac.compare_digest(expected, mac)


@dataclass(frozen=True)
class AggregatePacket:
    """Represents an authenticated aggregated packet from the aggregator to the decryptor."""
    c1_agg: Point
    c2_agg: Point
    count: int
    epoch: int
    bitmask: bytes
    zt_mac_agg: bytes
    mac: bytes

    def ciphertext(self) -> Ciphertext:
        return Ciphertext(c1=self.c1_agg, c2=self.c2_agg)
