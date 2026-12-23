"""
Automated unit and integration tests for MQTT Aggregator and binary serialization.
"""

import struct
import pytest
from src.config import G
from src.elgamal import generate_keypair, encrypt, point_to_bytes, bytes_to_point
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    compute_hop1_mac,
    verify_hop2_mac,
    verify_zt_mac,
    decode_bitmask_sensors,
)
from scripts.aggregator_mqtt import MQTTAggregator


class TestMQTTAggregatorAndSerialization:
    """Tests Hop-1 packet ingestion, duplicate rejection, and Hop-2 framing."""

    @pytest.fixture
    def setup_env(self):
        master_key = bytes([0x33] * 32)
        decryptor_auth_key = bytes([0x44] * 32)
        universe = list(range(1, 17))  # 16 sensors
        priv, pub = generate_keypair()
        aggregator = MQTTAggregator(
            decryptor_auth_key=decryptor_auth_key,
            sensor_universe=universe,
            master_key=master_key,
        )
        return {
            "master_key": master_key,
            "decryptor_auth_key": decryptor_auth_key,
            "universe": universe,
            "priv": priv,
            "pub": pub,
            "aggregator": aggregator,
        }

    def test_hop1_packet_ingestion_and_duplicate_rejection(self, setup_env):
        agg = setup_env["aggregator"]
        pub = setup_env["pub"]
        master_key = setup_env["master_key"]

        epoch = 10
        agg.current_epoch = epoch
        sid = 1
        ki = derive_sensor_key(master_key, sid)
        ct = encrypt(735, pub)
        zt_tag = compute_zt_tag(ki, sid, epoch)
        seq = 1
        h1_mac = compute_hop1_mac(ki, sid, ct.c1, ct.c2, seq, epoch, zt_tag)

        payload = (
            point_to_bytes(ct.c1)
            + point_to_bytes(ct.c2)
            + struct.pack(">QQ", seq, epoch)
            + zt_tag
            + h1_mac
        )

        # 1. Ingestion succeeds
        valid, reason = agg.process_incoming_packet(f"iot/sensor/{sid}", payload)
        assert valid is True
        assert reason == "ACCEPTED"

        # 2. Duplicate submission in same epoch is rejected
        dup_valid, dup_reason = agg.process_incoming_packet(f"iot/sensor/{sid}", payload)
        assert dup_valid is False
        assert "REJECT_DUPLICATE_IN_EPOCH" in dup_reason

    def test_epoch_finalization_and_hop2_binary_framing(self, setup_env):
        agg = setup_env["aggregator"]
        pub = setup_env["pub"]
        master_key = setup_env["master_key"]
        decryptor_key = setup_env["decryptor_auth_key"]
        universe = setup_env["universe"]

        epoch = 20
        agg.current_epoch = epoch
        active_sensors = [1, 2, 3, 4, 5]

        for sid in active_sensors:
            ki = derive_sensor_key(master_key, sid)
            ct = encrypt(700 + sid * 10, pub)
            zt_tag = compute_zt_tag(ki, sid, epoch)
            seq = 1
            h1_mac = compute_hop1_mac(ki, sid, ct.c1, ct.c2, seq, epoch, zt_tag)
            payload = (
                point_to_bytes(ct.c1)
                + point_to_bytes(ct.c2)
                + struct.pack(">QQ", seq, epoch)
                + zt_tag
                + h1_mac
            )
            agg.process_incoming_packet(f"iot/sensor/{sid}", payload)

        binary_hop2, count = agg.finalize_epoch(epoch)
        assert count == 5
        assert binary_hop2 is not None

        # Verify binary framing structure:
        # C1_agg (65B) + C2_agg (65B) + Epoch (8B) + N (4B) + len_bitmask (2B) + bitmask (2B for 16 sensors) + ZT_MAC (32B) + Hop2_MAC (32B)
        # Expected size = 65 + 65 + 8 + 4 + 2 + 2 + 32 + 32 = 210 bytes
        expected_size = 130 + 14 + 2 + 64
        assert len(binary_hop2) == expected_size

        # Unpack and verify
        c1_agg_bytes = binary_hop2[:65]
        c2_agg_bytes = binary_hop2[65:130]
        rec_epoch, rec_n, len_bm = struct.unpack(">QI H", binary_hop2[130:144])
        assert rec_epoch == epoch
        assert rec_n == 5
        assert len_bm == 2

        offset = 144
        rec_bitmask = binary_hop2[offset:offset + len_bm]
        offset += len_bm
        rec_zt_mac = binary_hop2[offset:offset + 32]
        offset += 32
        rec_hop2_mac = binary_hop2[offset:offset + 32]

        c1_agg = bytes_to_point(c1_agg_bytes)
        c2_agg = bytes_to_point(c2_agg_bytes)

        # Verify Zero-Trust XOR-MAC
        assert verify_zt_mac(master_key, rec_bitmask, epoch, rec_zt_mac, universe) is True

        # Verify Hop-2 MAC
        assert verify_hop2_mac(
            decryptor_key=decryptor_key,
            c1_agg=c1_agg,
            c2_agg=c2_agg,
            n_count=rec_n,
            epoch=rec_epoch,
            bitmask=rec_bitmask,
            zt_mac_agg=rec_zt_mac,
            mac=rec_hop2_mac,
        ) is True

    def test_hop2_frame_208_plus_bitmask_ceiling_2432(self):
        from src.config import MAX_SENSORS
        import math
        assert MAX_SENSORS == 2432
        assert 208 + math.ceil(2432 / 8) == 512
        assert 208 + math.ceil(2433 / 8) == 513

