"""
Three-tier privacy-preserving protocol coordinator.
Coordinates SensorNode, Untrusted Aggregator, and Zero-Trust Decryptor roles.
"""

import math
from typing import Dict, List, Tuple, Optional, Any, Sequence, Union
from fastecdsa.point import Point
from src.config import (
    G,
    MIN_QUORUM,
    MAX_SENSORS,
    ERR_ZT_AUTH_FAIL,
    ERR_N_OUT_OF_BOUNDS,
    ERR_EPOCH_REPLAY,
    ERR_HOP1_AUTH_FAIL,
    ERR_HOP2_AUTH_FAIL,
)
from src.encoding import (
    encode_temperature,
    decode_temperature_sum,
)
from src.elgamal import (
    Ciphertext,
    encrypt,
    is_infinity,
    is_point_on_curve,
)
from src.aggregation import (
    aggregate_ciphertexts,
    decrypt_aggregate_point,
    apply_interval_shift,
    handle_infinity_edge_case,
    verify_candidate_sum,
)
from src.authentication import (
    SensorPacket,
    AggregatePacket,
    derive_sensor_key,
    compute_zt_tag,
    xor_tags,
    verify_zt_mac,
    compute_hop1_mac,
    verify_hop1_mac,
    compute_hop2_mac,
    verify_hop2_mac,
    build_bitmask,
    count_bitmask_sensors,
    decode_bitmask_sensors,
)


class SensorNode:
    """
    Simulates an IoT sensor node (e.g., ESP32 with DHT22 temperature sensor).

    Responsibilities:
        1. Encodes physical temperature M = round((T + 50) * 10).
        2. Encrypts M under Decryptor public key Y using fresh ephemeral scalar r.
        3. Computes 32-byte Zero-Trust participation tag T_i bound to epoch.
        4. Computes Hop-1 ciphertext integrity MAC M_i covering (C1, C2, Seq, T_i).
        5. Transmits authenticated SensorPacket to Aggregator.
    """

    def __init__(self, sensor_id: Union[int, str], auth_key: bytes, public_key: Point):
        self.sensor_id = sensor_id
        self.auth_key = auth_key
        self.public_key = public_key
        self.seq: int = 0

    def generate_reading(self, temperature: float, epoch: int) -> SensorPacket:
        """
        Creates an authenticated sensor telemetry packet.
        """
        encoded_m = encode_temperature(temperature)
        ct = encrypt(encoded_m, self.public_key)

        self.seq += 1

        # Layer 1: Zero-Trust participation tag
        zt_tag = compute_zt_tag(
            sensor_key=self.auth_key,
            sensor_id=self.sensor_id,
            epoch=epoch,
        )

        # Layer 2 (Hop-1): Ciphertext integrity tag
        hop1_mac = compute_hop1_mac(
            sensor_key=self.auth_key,
            sensor_id=self.sensor_id,
            c1=ct.c1,
            c2=ct.c2,
            seq=self.seq,
            epoch=epoch,
            zt_tag=zt_tag,
        )

        return SensorPacket(
            sensor_id=self.sensor_id,
            c1=ct.c1,
            c2=ct.c2,
            seq=self.seq,
            epoch=epoch,
            zt_tag=zt_tag,
            mac=hop1_mac,
        )


class Aggregator:
    """
    Simulates the Untrusted Aggregator (e.g., intermediate edge broker / gateway).

    Security Posture:
        - UNTRUSTED with respect to confidentiality (never holds decryption private key x).
        - ZERO-TRUST with respect to participation (cannot forge participation count N or tags).

    Responsibilities:
        1. Validates Hop-1 MAC on incoming packets.
        2. Enforces monotonic sequence numbers per sensor to reject replays.
        3. Enforces matching epoch identifiers.
        4. Mitigates XOR self-cancellation by dropping duplicate packets in the same epoch.
        5. Homomorphically aggregates valid ciphertexts: C1_agg = sum(C1), C2_agg = sum(C2).
        6. Combines participation tags via bitwise XOR into MAC_agg = big_oplus T_i.
        7. Constructs participation bitmask over the known sensor universe.
        8. Signs Hop-2 packet with decryptor_auth_key.
    """

    def __init__(
        self,
        decryptor_auth_key: bytes,
        sensor_keys: Dict[Union[int, str], bytes],
        sensor_universe: Sequence[Union[int, str]],
    ):
        self.decryptor_auth_key = decryptor_auth_key
        self.sensor_keys = {str(k): v for k, v in sensor_keys.items()}
        self.sensor_universe = list(sensor_universe)
        self.last_seq: Dict[str, int] = {str(sid): 0 for sid in sensor_universe}

    def verify_sensor_packet(self, packet: SensorPacket, current_epoch: int) -> Tuple[bool, str]:
        """Validates incoming packet authenticity, freshness, and replay policy."""
        sid_str = str(packet.sensor_id)
        if sid_str not in self.sensor_keys:
            return False, f"REJECT_UNKNOWN_SENSOR: Sensor '{packet.sensor_id}' not enrolled"

        if packet.epoch != current_epoch:
            return False, f"REJECT_STALE_EPOCH: Packet epoch {packet.epoch} != active epoch {current_epoch}"

        last = self.last_seq.get(sid_str, 0)
        if packet.seq <= last:
            return False, f"REJECT_REPLAY_OR_OUT_OF_ORDER: Received seq {packet.seq} <= last seen {last}"

        key = self.sensor_keys[sid_str]
        if not verify_hop1_mac(
            sensor_key=key,
            sensor_id=packet.sensor_id,
            c1=packet.c1,
            c2=packet.c2,
            seq=packet.seq,
            epoch=packet.epoch,
            zt_tag=packet.zt_tag,
            mac=packet.mac,
        ):
            return False, ERR_HOP1_AUTH_FAIL

        return True, "ACCEPTED"

    def aggregate_epoch(
        self,
        packets: Sequence[SensorPacket],
        current_epoch: int,
    ) -> Tuple[Optional[AggregatePacket], List[Union[int, str]], List[Tuple[SensorPacket, str]]]:
        """
        Processes an epoch collection of sensor packets, filtering invalid or duplicate
        packets, and producing an authenticated AggregatePacket.
        """
        accepted_packets: List[SensorPacket] = []
        accepted_ids: List[Union[int, str]] = []
        seen_in_this_epoch: set = set()
        rejections: List[Tuple[SensorPacket, str]] = []

        for pkt in packets:
            sid_str = str(pkt.sensor_id)
            # Crucial: Prevent XOR self-cancellation (A ^ A = 0)
            if sid_str in seen_in_this_epoch:
                rejections.append((pkt, "REJECT_DUPLICATE_IN_EPOCH"))
                continue

            valid, reason = self.verify_sensor_packet(pkt, current_epoch)
            if valid:
                self.last_seq[sid_str] = pkt.seq
                seen_in_this_epoch.add(sid_str)
                accepted_packets.append(pkt)
                accepted_ids.append(pkt.sensor_id)
            else:
                rejections.append((pkt, reason))

        if not accepted_packets:
            return None, [], rejections

        # 1. Homomorphically aggregate curve points
        ciphertexts = [pkt.ciphertext() for pkt in accepted_packets]
        agg_ct = aggregate_ciphertexts(ciphertexts)

        # 2. XOR-homomorphic participation MAC aggregation
        zt_mac_agg = xor_tags([pkt.zt_tag for pkt in accepted_packets])

        # 3. Construct participation bitmask
        bitmask = build_bitmask(accepted_ids, self.sensor_universe)
        n_count = len(accepted_packets)

        # 4. Sign Hop-2 transport container
        hop2_mac = compute_hop2_mac(
            decryptor_key=self.decryptor_auth_key,
            c1_agg=agg_ct.c1,
            c2_agg=agg_ct.c2,
            n_count=n_count,
            epoch=current_epoch,
            bitmask=bitmask,
            zt_mac_agg=zt_mac_agg,
        )

        agg_packet = AggregatePacket(
            c1_agg=agg_ct.c1,
            c2_agg=agg_ct.c2,
            count=n_count,
            epoch=current_epoch,
            bitmask=bitmask,
            zt_mac_agg=zt_mac_agg,
            mac=hop2_mac,
        )

        return agg_packet, accepted_ids, rejections


class Decryptor:
    """
    Simulates the Trusted Decryptor node (ESP32 institutional sink / authorized gateway).

    Security Posture:
        - Holds the master private key x.
        - Holds master symmetric key K_master (O(1) storage for deriving all K_i).
        - Holds Hop-2 authentication key.
        - Enforces Zero-Trust participation verification before running curve operations.
    """

    def __init__(
        self,
        master_key: bytes,
        private_key: int,
        public_key: Point,
        decryptor_auth_key: bytes,
        sensor_universe: Sequence[Union[int, str]],
        min_quorum: int = MIN_QUORUM,
        max_sensors: int = MAX_SENSORS,
    ):
        self.master_key = master_key
        self.private_key = private_key
        self.public_key = public_key
        self.decryptor_auth_key = decryptor_auth_key
        self.sensor_universe = list(sensor_universe)
        self.min_quorum = min_quorum
        self.max_sensors = max_sensors
        self.last_seen_epoch: int = 0

    def process_aggregate(
        self,
        packet: AggregatePacket,
        candidate_m_sum: Optional[int] = None,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Validates aggregate metadata, Zero-Trust XOR-MAC, decrypts the curve point,
        applies interval shifting, and checks the Point at Infinity lower bound.
        """
        result: Dict[str, Any] = {
            "epoch": packet.epoch,
            "count": packet.count,
            "is_infinity": False,
            "m_sum": None,
            "avg_temp": None,
            "candidate_match": None,
        }

        # 1. Verify Hop-2 MAC authenticity
        if not verify_hop2_mac(
            decryptor_key=self.decryptor_auth_key,
            c1_agg=packet.c1_agg,
            c2_agg=packet.c2_agg,
            n_count=packet.count,
            epoch=packet.epoch,
            bitmask=packet.bitmask,
            zt_mac_agg=packet.zt_mac_agg,
            mac=packet.mac,
        ):
            return False, ERR_HOP2_AUTH_FAIL, result

        # 2. Verify epoch freshness / monotonic order
        if packet.epoch < self.last_seen_epoch:
            return False, ERR_EPOCH_REPLAY, result

        # 3. Verify bitmask byte length
        expected_bytes = math.ceil(len(self.sensor_universe) / 8)
        if len(packet.bitmask) != expected_bytes:
            return False, f"REJECT_INVALID_BITMASK_LENGTH: Expected {expected_bytes}B, got {len(packet.bitmask)}B", result

        # 4. Verify count consistency with bitmask Hamming weight
        actual_count = count_bitmask_sensors(packet.bitmask)
        if actual_count != packet.count:
            return False, ERR_N_OUT_OF_BOUNDS, result

        # 5. Verify quorum bounds: k <= N <= N_max
        if packet.count < self.min_quorum or packet.count > self.max_sensors or packet.count > len(self.sensor_universe):
            return False, ERR_N_OUT_OF_BOUNDS, result

        # 6. Verify Zero-Trust participation XOR-MAC
        if not verify_zt_mac(
            master_key=self.master_key,
            bitmask=packet.bitmask,
            epoch=packet.epoch,
            received_mac_agg=packet.zt_mac_agg,
            sensor_universe=self.sensor_universe,
        ):
            return False, ERR_ZT_AUTH_FAIL, result

        # Update epoch tracking
        self.last_seen_epoch = packet.epoch

        # 7. Decrypt unshifted elliptic curve point: P = C2_agg - (x * C1_agg)
        p_decrypted = decrypt_aggregate_point(packet.ciphertext(), self.private_key)

        # 8. Apply interval shift: P' = P - (100 * N) * G
        p_shifted = apply_interval_shift(p_decrypted, packet.count)

        # 9. Explicit Point at Infinity check (all sensors reported -40.0°C)
        is_inf, recovered_m_sum, recovered_avg = handle_infinity_edge_case(p_shifted, packet.count)
        if is_inf:
            result["is_infinity"] = True
            result["m_sum"] = recovered_m_sum
            result["avg_temp"] = recovered_avg
            if candidate_m_sum is not None:
                result["candidate_match"] = (candidate_m_sum == recovered_m_sum)
            return True, "ACCEPTED_POINT_AT_INFINITY_LOWER_BOUND", result

        # 10. Verify candidate sum if provided (Known-candidate verification)
        if candidate_m_sum is not None:
            match = verify_candidate_sum(p_shifted, candidate_m_sum, packet.count)
            result["candidate_match"] = match
            if match:
                result["m_sum"] = candidate_m_sum
                total_temp = decode_temperature_sum(candidate_m_sum, packet.count)
                result["avg_temp"] = round(total_temp / packet.count, 2)

        return True, "ACCEPTED_POINT_VALID", result
