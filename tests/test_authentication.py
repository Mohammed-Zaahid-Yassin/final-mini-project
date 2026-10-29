"""
Automated unit tests for Zero-Trust key derivation, participation XOR-MAC,
and two-hop authentication architecture.
"""

import secrets
import pytest
from src.config import (
    G,
    ERR_ZT_AUTH_FAIL,
    ERR_HOP1_AUTH_FAIL,
    ERR_HOP2_AUTH_FAIL,
)
from src.elgamal import generate_keypair, encrypt
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    xor_tags,
    verify_zt_mac,
    build_bitmask,
    count_bitmask_sensors,
    decode_bitmask_sensors,
    compute_hop1_mac,
    verify_hop1_mac,
    compute_hop2_mac,
    verify_hop2_mac,
    serialize_hop1_payload,
    serialize_hop2_payload,
)


class TestZeroTrustDerivationAndXOR:
    """Tests PRF key derivation, participation tags, and XOR-homomorphic aggregation."""

    def test_derive_sensor_key_deterministic(self):
        master_key = secrets.token_bytes(32)
        k1_a = derive_sensor_key(master_key, "sensor_001")
        k1_b = derive_sensor_key(master_key, 1)
        k2 = derive_sensor_key(master_key, 2)

        assert len(k1_a) == 32
        assert k1_a == k1_b  # Numeric parity
        assert k1_a != k2    # Different sensors have distinct keys

    def test_compute_zt_tag_epoch_binding(self):
        key = secrets.token_bytes(32)
        t_epoch1 = compute_zt_tag(key, 1, epoch=100)
        t_epoch2 = compute_zt_tag(key, 1, epoch=101)

        assert len(t_epoch1) == 32
        assert t_epoch1 != t_epoch2  # Epoch-bound

    def test_xor_tags_aggregation(self):
        t1 = secrets.token_bytes(32)
        t2 = secrets.token_bytes(32)
        t3 = secrets.token_bytes(32)

        mac_agg = xor_tags([t1, t2, t3])
        assert len(mac_agg) == 32

        # Mathematical verification: (t1 ^ t2 ^ t3) ^ t3 == t1 ^ t2
        partial = xor_tags([mac_agg, t3])
        expected_partial = xor_tags([t1, t2])
        assert partial == expected_partial

    def test_xor_tags_empty_returns_zeros(self):
        assert xor_tags([]) == b"\x00" * 32

    def test_xor_self_cancellation_property(self):
        # Demonstrates A ^ A = 0 property
        t1 = secrets.token_bytes(32)
        assert xor_tags([t1, t1]) == b"\x00" * 32

    def test_verify_zt_mac_success(self):
        master_key = secrets.token_bytes(32)
        universe = [1, 2, 3, 4, 5, 6, 7, 8]
        reporting = [1, 3, 5]
        epoch = 42

        # Sensor tags
        tags = []
        for sid in reporting:
            ki = derive_sensor_key(master_key, sid)
            tags.append(compute_zt_tag(ki, sid, epoch))

        mac_agg = xor_tags(tags)
        bitmask = build_bitmask(reporting, universe)

        # Verification succeeds
        assert verify_zt_mac(master_key, bitmask, epoch, mac_agg, universe) is True

    def test_verify_zt_mac_detects_bitmask_inflation(self):
        master_key = secrets.token_bytes(32)
        universe = [1, 2, 3, 4, 5, 6, 7, 8]
        reporting = [1, 3, 5]
        epoch = 42

        tags = [compute_zt_tag(derive_sensor_key(master_key, sid), sid, epoch) for sid in reporting]
        mac_agg = xor_tags(tags)

        # Adversary claims sensor 2 also participated without its tag
        forged_reporting = [1, 2, 3, 5]
        forged_bitmask = build_bitmask(forged_reporting, universe)

        assert verify_zt_mac(master_key, forged_bitmask, epoch, mac_agg, universe) is False

    def test_verify_zt_mac_detects_wrong_epoch(self):
        master_key = secrets.token_bytes(32)
        universe = [1, 2, 3, 4]
        reporting = [1, 2]
        epoch = 42

        tags = [compute_zt_tag(derive_sensor_key(master_key, sid), sid, epoch) for sid in reporting]
        mac_agg = xor_tags(tags)
        bitmask = build_bitmask(reporting, universe)

        # Replay at epoch 43
        assert verify_zt_mac(master_key, bitmask, epoch=43, received_mac_agg=mac_agg, sensor_universe=universe) is False


class TestBitmaskOperations:
    """Tests participation bitmask construction and parsing."""

    def test_bitmask_hamming_weight_and_roundtrip(self):
        universe = [f"sensor-{i:02d}" for i in range(16)]
        reporting = ["sensor-01", "sensor-04", "sensor-15"]

        bitmask = build_bitmask(reporting, universe)
        assert len(bitmask) == 2  # ceil(16 / 8) = 2 bytes
        assert count_bitmask_sensors(bitmask) == 3

        decoded = decode_bitmask_sensors(bitmask, universe)
        assert sorted(decoded) == sorted(reporting)

    def test_bitmask_all_sensors(self):
        universe = [f"s-{i}" for i in range(10)]
        bitmask = build_bitmask(universe, universe)
        assert count_bitmask_sensors(bitmask) == 10

    def test_unknown_sensor_in_bitmask_raises(self):
        universe = ["s-1", "s-2"]
        with pytest.raises(ValueError):
            build_bitmask(["s-3"], universe)


class TestHop1Authentication:
    """Tests Hop-1 (Sensor -> Aggregator) authentication integrity."""

    @pytest.fixture
    def test_data(self):
        _, pub = generate_keypair()
        ct = encrypt(735, pub)
        key = secrets.token_bytes(32)
        sensor_id = 42
        seq = 1
        epoch = 100
        zt_tag = compute_zt_tag(key, sensor_id, epoch)
        mac = compute_hop1_mac(key, sensor_id, ct.c1, ct.c2, seq, epoch, zt_tag)
        return {
            "key": key,
            "sensor_id": sensor_id,
            "c1": ct.c1,
            "c2": ct.c2,
            "seq": seq,
            "epoch": epoch,
            "zt_tag": zt_tag,
            "mac": mac,
        }

    def test_valid_hop1_mac_verification(self, test_data):
        assert verify_hop1_mac(
            sensor_key=test_data["key"],
            sensor_id=test_data["sensor_id"],
            c1=test_data["c1"],
            c2=test_data["c2"],
            seq=test_data["seq"],
            epoch=test_data["epoch"],
            zt_tag=test_data["zt_tag"],
            mac=test_data["mac"],
        ) is True

    def test_hop1_ciphertext_tampering_detected(self, test_data):
        tampered_c1 = test_data["c1"] + G
        assert verify_hop1_mac(
            sensor_key=test_data["key"],
            sensor_id=test_data["sensor_id"],
            c1=tampered_c1,
            c2=test_data["c2"],
            seq=test_data["seq"],
            epoch=test_data["epoch"],
            zt_tag=test_data["zt_tag"],
            mac=test_data["mac"],
        ) is False

    def test_hop1_zt_tag_tampering_detected(self, test_data):
        tampered_zt_tag = bytes(test_data["zt_tag"][:-1] + b"\x00")
        assert verify_hop1_mac(
            sensor_key=test_data["key"],
            sensor_id=test_data["sensor_id"],
            c1=test_data["c1"],
            c2=test_data["c2"],
            seq=test_data["seq"],
            epoch=test_data["epoch"],
            zt_tag=tampered_zt_tag,
            mac=test_data["mac"],
        ) is False


class TestHop2Authentication:
    """Tests Hop-2 (Aggregator -> Decryptor) transport authentication."""

    @pytest.fixture
    def test_data(self):
        _, pub = generate_keypair()
        ct = encrypt(1470, pub)
        key = secrets.token_bytes(32)
        n_count = 2
        epoch = 100
        bitmask = b"\x03"
        zt_mac_agg = secrets.token_bytes(32)
        mac = compute_hop2_mac(key, ct.c1, ct.c2, n_count, epoch, bitmask, zt_mac_agg)
        return {
            "key": key,
            "c1_agg": ct.c1,
            "c2_agg": ct.c2,
            "n_count": n_count,
            "epoch": epoch,
            "bitmask": bitmask,
            "zt_mac_agg": zt_mac_agg,
            "mac": mac,
        }

    def test_valid_hop2_mac_verification(self, test_data):
        assert verify_hop2_mac(
            decryptor_key=test_data["key"],
            c1_agg=test_data["c1_agg"],
            c2_agg=test_data["c2_agg"],
            n_count=test_data["n_count"],
            epoch=test_data["epoch"],
            bitmask=test_data["bitmask"],
            zt_mac_agg=test_data["zt_mac_agg"],
            mac=test_data["mac"],
        ) is True

    def test_hop2_zt_mac_agg_tampering_detected(self, test_data):
        tampered_zt_mac = bytes(test_data["zt_mac_agg"][:-1] + b"\xFF")
        assert verify_hop2_mac(
            decryptor_key=test_data["key"],
            c1_agg=test_data["c1_agg"],
            c2_agg=test_data["c2_agg"],
            n_count=test_data["n_count"],
            epoch=test_data["epoch"],
            bitmask=test_data["bitmask"],
            zt_mac_agg=tampered_zt_mac,
            mac=test_data["mac"],
        ) is False
