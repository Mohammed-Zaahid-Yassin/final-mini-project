"""
MQTT Telemetry Aggregator for Privacy-Preserving IoT Aggregation.
Subscribes to sensor topics (iot/sensor/+), validates Hop-1 MACs,
performs duplicate rejection, aggregates ciphertexts, generates Zero-Trust
XOR-MACs, and publishes authenticated binary aggregates to iot/decryptor/agg.
"""

import argparse
import math
import struct
import time
from typing import Dict, List, Optional, Set, Tuple
from fastecdsa.point import Point
from src.config import G
from src.elgamal import bytes_to_point, point_to_bytes, Ciphertext
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    xor_tags,
    verify_hop1_mac,
    compute_hop2_mac,
    build_bitmask,
    count_bitmask_sensors,
)
from src.aggregation import aggregate_ciphertexts

try:
    import paho.mqtt.client as mqtt
    PAHO_AVAILABLE = True
except ImportError:
    PAHO_AVAILABLE = False


class MQTTAggregator:
    """
    Production-grade MQTT Aggregator implementing Hop-1 packet validation,
    Zero-Trust XOR-MAC aggregation, and Hop-2 binary framing.
    """

    def __init__(
        self,
        decryptor_auth_key: bytes,
        sensor_universe: List[int],
        master_key: Optional[bytes] = None,
        sensor_keys: Optional[Dict[int, bytes]] = None,
        broker_host: str = "localhost",
        broker_port: int = 1883,
    ):
        self.decryptor_auth_key = decryptor_auth_key
        self.sensor_universe = list(sensor_universe)
        self.broker_host = broker_host
        self.broker_port = broker_port

        if sensor_keys is not None:
            self.sensor_keys = dict(sensor_keys)
        elif master_key is not None:
            self.sensor_keys = {sid: derive_sensor_key(master_key, sid) for sid in sensor_universe}
        else:
            raise ValueError("Must provide either sensor_keys or master_key")

        self.current_epoch: int = 0
        self.epoch_packets: List[Dict] = []
        self.seen_in_epoch: Set[int] = set()
        self.last_seq: Dict[int, int] = {sid: 0 for sid in sensor_universe}

        self.client: Optional[Any] = None

    def parse_and_verify_hop1(self, topic: str, payload: bytes) -> Tuple[bool, str, Optional[Dict]]:
        """
        Parses and validates a 210-byte binary Hop-1 sensor packet.

        Format:
            C1 (65B) || C2 (65B) || Seq (8B uint64) || Epoch (8B uint64) || ZT_Tag (32B) || Hop1_MAC (32B) = 210B
        """
        if len(payload) != 210:
            return False, f"Invalid payload size: expected 210B, got {len(payload)}B", None

        # Extract sensor ID from topic: iot/sensor/<id>
        try:
            sid_str = topic.split("/")[-1]
            sensor_id = int(sid_str)
        except Exception as e:
            return False, f"Invalid topic format '{topic}': {e}", None

        if sensor_id not in self.sensor_keys:
            return False, f"Sensor {sensor_id} not in enrolled universe", None

        # Unpack binary fields
        c1_bytes = payload[:65]
        c2_bytes = payload[65:130]
        seq, epoch = struct.unpack(">QQ", payload[130:146])
        zt_tag = payload[146:178]
        hop1_mac = payload[178:210]

        # Check duplicate presence in active epoch before sequence updates (mitigates XOR cancellation)
        if sensor_id in self.seen_in_epoch:
            return False, f"REJECT_DUPLICATE_IN_EPOCH: Sensor {sensor_id} already reported", None

        # Check sequence freshness
        if seq <= self.last_seq.get(sensor_id, 0):
            return False, f"Stale or replayed sequence {seq} <= {self.last_seq[sensor_id]}", None

        # Check epoch synchronization
        if self.current_epoch != 0 and epoch != self.current_epoch:
            return False, f"Epoch mismatch: packet {epoch} != active {self.current_epoch}", None

        # Verify cryptographic MAC
        try:
            c1_pt = bytes_to_point(c1_bytes)
            c2_pt = bytes_to_point(c2_bytes)
        except Exception as e:
            return False, f"Point deserialization failed: {e}", None

        key = self.sensor_keys[sensor_id]
        if not verify_hop1_mac(key, sensor_id, c1_pt, c2_pt, seq, epoch, zt_tag, hop1_mac):
            return False, "Hop-1 MAC verification failed", None

        return True, "ACCEPTED", {
            "sensor_id": sensor_id,
            "c1": c1_pt,
            "c2": c2_pt,
            "seq": seq,
            "epoch": epoch,
            "zt_tag": zt_tag,
        }

    def process_incoming_packet(self, topic: str, payload: bytes) -> Tuple[bool, str]:
        """Processes an incoming MQTT packet with duplicate suppression."""
        valid, reason, record = self.parse_and_verify_hop1(topic, payload)
        if not valid:
            return False, reason

        sid = record["sensor_id"]
        # Self-cancellation mitigation: Reject duplicates within current epoch
        if sid in self.seen_in_epoch:
            return False, f"REJECT_DUPLICATE_IN_EPOCH: Sensor {sid} already reported"

        self.last_seq[sid] = record["seq"]
        self.seen_in_epoch.add(sid)
        self.epoch_packets.append(record)
        return True, "ACCEPTED"

    def finalize_epoch(self, epoch: int) -> Tuple[Optional[bytes], int]:
        """
        Homomorphically aggregates collected ciphertexts, constructs participation
        bitmask, XORs participation tags, signs Hop-2 packet, and returns raw binary payload.

        Binary Format for ESP32:
            C1_agg (65B) || C2_agg (65B) || Epoch (8B uint64) || N (4B uint32)
            || len_bitmask (2B uint16) || Bitmask (raw bytes)
            || ZT_MAC_agg (32B) || Hop2_MAC (32B)
        """
        if not self.epoch_packets:
            return None, 0

        active_sids = [rec["sensor_id"] for rec in self.epoch_packets]
        ciphertexts = [Ciphertext(c1=rec["c1"], c2=rec["c2"]) for rec in self.epoch_packets]
        n_count = len(ciphertexts)

        # 1. Homomorphic curve point aggregation
        agg_ct = aggregate_ciphertexts(ciphertexts)

        # 2. XOR-homomorphic participation MAC
        zt_mac_agg = xor_tags([rec["zt_tag"] for rec in self.epoch_packets])

        # 3. Participation bitmask
        bitmask = build_bitmask(active_sids, self.sensor_universe)

        # 4. Hop-2 HMAC signature
        hop2_mac = compute_hop2_mac(
            decryptor_key=self.decryptor_auth_key,
            c1_agg=agg_ct.c1,
            c2_agg=agg_ct.c2,
            n_count=n_count,
            epoch=epoch,
            bitmask=bitmask,
            zt_mac_agg=zt_mac_agg,
        )

        # 5. Pack binary Hop-2 frame
        c1_bytes = point_to_bytes(agg_ct.c1)
        c2_bytes = point_to_bytes(agg_ct.c2)
        header = struct.pack(">QI H", epoch, n_count, len(bitmask))
        binary_payload = (
            c1_bytes
            + c2_bytes
            + header
            + bitmask
            + zt_mac_agg
            + hop2_mac
        )

        # Reset epoch state
        self.epoch_packets.clear()
        self.seen_in_epoch.clear()
        self.current_epoch = epoch + 1

        return binary_payload, n_count
