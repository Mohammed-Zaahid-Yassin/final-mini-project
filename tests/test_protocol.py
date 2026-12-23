"""
Automated end-to-end protocol simulation tests for Sensor, Aggregator, and Zero-Trust Decryptor.
Includes adversarial fault injection, duplicate rejection, and quorum enforcement.
"""

import secrets
import pytest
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
from src.encoding import encode_temperature
from src.elgamal import generate_keypair
from src.authentication import (
    derive_sensor_key,
    compute_zt_tag,
    xor_tags,
    build_bitmask,
    SensorPacket,
    AggregatePacket,
)
from src.protocol import SensorNode, Aggregator, Decryptor


class TestProtocolPipeline:
    """Tests the full multi-tier execution lifecycle under Zero-Trust constraints."""

    @pytest.fixture
    def environment(self):
        sensor_ids = [1, 2, 3, 4, 5, 6, 7, 8]
        master_key = secrets.token_bytes(32)
        sensor_keys = {sid: derive_sensor_key(master_key, sid) for sid in sensor_ids}
        decryptor_auth_key = secrets.token_bytes(32)

        priv, pub = generate_keypair()
        sensors = {sid: SensorNode(sid, sensor_keys[sid], pub) for sid in sensor_ids}
        aggregator = Aggregator(decryptor_auth_key, sensor_keys, sensor_ids)
        decryptor = Decryptor(
            master_key=master_key,
            private_key=priv,
            public_key=pub,
            decryptor_auth_key=decryptor_auth_key,
            sensor_universe=sensor_ids,
            min_quorum=5,
        )

        return {
            "master_key": master_key,
            "sensor_ids": sensor_ids,
            "sensor_keys": sensor_keys,
            "decryptor_auth_key": decryptor_auth_key,
            "sensors": sensors,
            "aggregator": aggregator,
            "decryptor": decryptor,
            "pub": pub,
            "priv": priv,
        }

    def test_end_to_end_successful_epoch_with_zero_trust(self, environment):
        sensors = environment["sensors"]
        aggregator = environment["aggregator"]
        decryptor = environment["decryptor"]

        epoch = 1
        # 6 reporting sensors (satisfies min_quorum = 5)
        temps = {1: 20.0, 2: 22.5, 3: 25.0, 4: 27.5, 5: 30.0, 6: 15.0}
        packets = [sensors[sid].generate_reading(temps[sid], epoch) for sid in temps]

        agg_pkt, accepted, rejections = aggregator.aggregate_epoch(packets, current_epoch=epoch)
        assert len(accepted) == 6
        assert len(rejections) == 0
        assert agg_pkt is not None

        expected_m_sum = sum(encode_temperature(t) for t in temps.values())
        success, reason, result = decryptor.process_aggregate(agg_pkt, candidate_m_sum=expected_m_sum)

        assert success is True
        assert reason == "ACCEPTED_POINT_VALID"
        assert result["candidate_match"] is True
        assert result["count"] == 6
        # Average: (20.0 + 22.5 + 25.0 + 27.5 + 30.0 + 15.0) / 6 = 23.33°C
        assert result["avg_temp"] == pytest.approx(23.33, abs=0.01)

    def test_duplicate_packet_suppression_prevents_xor_cancellation(self, environment):
        sensors = environment["sensors"]
        aggregator = environment["aggregator"]

        epoch = 1
        pkt = sensors[1].generate_reading(20.0, epoch)

        # Same packet submitted twice to aggregator in one epoch
        agg_pkt, accepted, rejections = aggregator.aggregate_epoch([pkt, pkt], current_epoch=epoch)
        assert len(accepted) == 1
        assert len(rejections) == 1
        assert rejections[0][1] == "REJECT_DUPLICATE_IN_EPOCH"

    def test_zero_trust_attack_bitmask_inflation_fails(self, environment):
        sensors = environment["sensors"]
        aggregator = environment["aggregator"]
        decryptor = environment["decryptor"]

        epoch = 1
        # 5 sensors report
        temps = {1: 20.0, 2: 22.5, 3: 25.0, 4: 27.5, 5: 30.0}
        packets = [sensors[sid].generate_reading(temps[sid], epoch) for sid in temps]
        agg_pkt, _, _ = aggregator.aggregate_epoch(packets, current_epoch=epoch)

        # Adversary alters bitmask to claim sensor 6 also reported
        forged_bitmask = build_bitmask([1, 2, 3, 4, 5, 6], environment["sensor_ids"])
        # Re-sign Hop 2 MAC with forged bitmask
        from src.authentication import compute_hop2_mac
        forged_hop2_mac = compute_hop2_mac(
            environment["decryptor_auth_key"],
            agg_pkt.c1_agg,
            agg_pkt.c2_agg,
            6,
            epoch,
            forged_bitmask,
            agg_pkt.zt_mac_agg,
        )
        forged_pkt = AggregatePacket(
            c1_agg=agg_pkt.c1_agg,
            c2_agg=agg_pkt.c2_agg,
            count=6,
            epoch=epoch,
            bitmask=forged_bitmask,
            zt_mac_agg=agg_pkt.zt_mac_agg,
            mac=forged_hop2_mac,
        )

        success, reason, _ = decryptor.process_aggregate(forged_pkt)
        assert success is False
        assert reason == ERR_ZT_AUTH_FAIL

    def test_epoch_replay_rejected(self, environment):
        sensors = environment["sensors"]
        aggregator = environment["aggregator"]
        decryptor = environment["decryptor"]

        # Epoch 10 processed
        temps = {1: 20.0, 2: 22.0, 3: 24.0, 4: 26.0, 5: 28.0}
        packets = [sensors[sid].generate_reading(temps[sid], epoch=10) for sid in temps]
        agg_pkt, _, _ = aggregator.aggregate_epoch(packets, current_epoch=10)
        decryptor.process_aggregate(agg_pkt)

        # Replay epoch 9 (older than last_seen_epoch = 10)
        packets_old = [sensors[sid].generate_reading(temps[sid], epoch=9) for sid in temps]
        agg_old, _, _ = aggregator.aggregate_epoch(packets_old, current_epoch=9)
        success, reason, _ = decryptor.process_aggregate(agg_old)

        assert success is False
        assert reason == ERR_EPOCH_REPLAY

    def test_quorum_violation_rejected(self, environment):
        sensors = environment["sensors"]
        aggregator = environment["aggregator"]
        decryptor = environment["decryptor"]

        # Only 2 sensors report (minimum quorum is 5)
        temps = {1: 20.0, 2: 22.0}
        packets = [sensors[sid].generate_reading(temps[sid], epoch=1) for sid in temps]
        agg_pkt, _, _ = aggregator.aggregate_epoch(packets, current_epoch=1)

        success, reason, _ = decryptor.process_aggregate(agg_pkt)
        assert success is False
        assert reason == ERR_N_OUT_OF_BOUNDS

    def test_all_12_attack_matrix_scenarios(self, environment):
        """Verifies all 12 scenarios in docs/tables/table_e_authentication_attack_matrix.csv."""
        from src.authentication import compute_hop1_mac, compute_hop2_mac, verify_hop1_mac
        sensors = environment["sensors"]
        aggregator = environment["aggregator"]
        decryptor = environment["decryptor"]
        skeys = environment["sensor_keys"]
        dec_key = environment["decryptor_auth_key"]
        universe = environment["sensor_ids"]

        # ATK-01: Valid Sensor Packet
        epoch = 50
        pkts = [sensors[sid].generate_reading(21.0 + sid, epoch) for sid in [1, 2, 3, 4, 5]]
        ok1, _ = aggregator.verify_sensor_packet(pkts[0], epoch)
        assert ok1 is True

        # ATK-02: MitM Ciphertext Tamper (C2 + G)
        tampered_c2 = SensorPacket(pkts[0].sensor_id, pkts[0].c1, pkts[0].c2 + G, pkts[0].seq, epoch, pkts[0].zt_tag, pkts[0].mac)
        ok2, reason2 = aggregator.verify_sensor_packet(tampered_c2, epoch)
        assert ok2 is False and reason2 == ERR_HOP1_AUTH_FAIL

        # ATK-03: Hop-1 MAC Forgery
        forged_h1 = SensorPacket(pkts[0].sensor_id, pkts[0].c1, pkts[0].c2, pkts[0].seq, epoch, pkts[0].zt_tag, b"\xAB" * 32)
        ok3, reason3 = aggregator.verify_sensor_packet(forged_h1, epoch)
        assert ok3 is False and reason3 == ERR_HOP1_AUTH_FAIL

        # Process valid epoch 50 so last_seq advances and decryptor last_seen_epoch = 50
        agg_pkt, _, _ = aggregator.aggregate_epoch(pkts, epoch)
        assert agg_pkt is not None
        ok_dec, _, _ = decryptor.process_aggregate(agg_pkt)
        assert ok_dec is True

        # ATK-04: Packet Replay Attack (re-submit valid epoch-50 pkt WITHIN active epoch 50)
        ok4, reason4 = aggregator.verify_sensor_packet(pkts[0], epoch)
        assert ok4 is False and reason4.startswith("REJECT_REPLAY_OR_OUT_OF_ORDER")

        # ATK-05: Out-of-Order Sequence Number (same epoch: accept valid seq=2, then send valid seq=1)
        s1_fresh = SensorNode(1, skeys[1], sensors[1].public_key)
        s1_seq1 = s1_fresh.generate_reading(21.5, epoch + 1)
        s1_seq2 = s1_fresh.generate_reading(22.0, epoch + 1)
        assert s1_seq1.seq == 1 and s1_seq2.seq == 2
        _, accepted_ids5, _ = aggregator.aggregate_epoch([s1_seq2], epoch + 1)
        assert 1 in accepted_ids5 and aggregator.last_seq["1"] == 2
        ok5, reason5 = aggregator.verify_sensor_packet(s1_seq1, epoch + 1)
        assert ok5 is False and reason5.startswith("REJECT_REPLAY_OR_OUT_OF_ORDER") and "seq 1 <= last seen 2" in reason5

        # ATK-06: Stale Cross-Epoch Packet (fresh seq, past epoch)
        old_epoch_pkt = sensors[2].generate_reading(22.0, epoch - 1)
        ok6, reason6 = aggregator.verify_sensor_packet(old_epoch_pkt, epoch + 1)
        assert ok6 is False and "REJECT_STALE_EPOCH" in reason6

        # ATK-07: Unregistered Sensor Injection
        unknown_pkt = SensorPacket(999, pkts[0].c1, pkts[0].c2, 1, epoch + 1, b"\x01" * 32, b"\x02" * 32)
        ok7, reason7 = aggregator.verify_sensor_packet(unknown_pkt, epoch + 1)
        assert ok7 is False and "REJECT_UNKNOWN_SENSOR" in reason7

        # ATK-08: Hop-2 Aggregate Forgery
        forged_h2_pkt = AggregatePacket(agg_pkt.c1_agg, agg_pkt.c2_agg, agg_pkt.count, agg_pkt.epoch, agg_pkt.bitmask, agg_pkt.zt_mac_agg, b"\xCD" * 32)
        ok8, reason8, _ = decryptor.process_aggregate(forged_h2_pkt)
        assert ok8 is False and reason8 == ERR_HOP2_AUTH_FAIL

        # ATK-09: Metadata Tampering (wrong but in-range Count N=6 with bitmask weight=5; 5 <= 6 <= 8)
        bm5 = agg_pkt.bitmask
        wrong_n = 6
        assert decryptor.min_quorum <= wrong_n <= len(universe) and wrong_n != 5
        h2_bad_n = compute_hop2_mac(dec_key, agg_pkt.c1_agg, agg_pkt.c2_agg, wrong_n, epoch, bm5, agg_pkt.zt_mac_agg)
        bad_n_pkt = AggregatePacket(agg_pkt.c1_agg, agg_pkt.c2_agg, wrong_n, epoch, bm5, agg_pkt.zt_mac_agg, h2_bad_n)
        ok9, reason9, _ = decryptor.process_aggregate(bad_n_pkt)
        assert ok9 is False and reason9 == ERR_N_OUT_OF_BOUNDS

        # ATK-10: Metadata Tampering (Bitmask altered -> ZT XOR-MAC or Hop-2 fails)
        bad_bm = build_bitmask([1, 2, 3, 4, 6], universe)
        h2_bad_bm = compute_hop2_mac(dec_key, agg_pkt.c1_agg, agg_pkt.c2_agg, 5, epoch, bad_bm, agg_pkt.zt_mac_agg)
        bad_bm_pkt = AggregatePacket(agg_pkt.c1_agg, agg_pkt.c2_agg, 5, epoch, bad_bm, agg_pkt.zt_mac_agg, h2_bad_bm)
        ok10, reason10, _ = decryptor.process_aggregate(bad_bm_pkt)
        assert ok10 is False and reason10 == ERR_ZT_AUTH_FAIL

        # ATK-11: Non-Monotonic Epoch at Decryptor (epoch < last_seen_epoch)
        h2_old_ep = compute_hop2_mac(dec_key, agg_pkt.c1_agg, agg_pkt.c2_agg, 5, epoch - 1, bm5, agg_pkt.zt_mac_agg)
        old_ep_pkt = AggregatePacket(agg_pkt.c1_agg, agg_pkt.c2_agg, 5, epoch - 1, bm5, agg_pkt.zt_mac_agg, h2_old_ep)
        ok11, reason11, _ = decryptor.process_aggregate(old_ep_pkt)
        assert ok11 is False and reason11 == ERR_EPOCH_REPLAY

        # ATK-12: Sensor Key Confusion / Substitution
        assert verify_hop1_mac(
            sensor_key=skeys[2], sensor_id=pkts[0].sensor_id,
            c1=pkts[0].c1, c2=pkts[0].c2, seq=pkts[0].seq,
            epoch=pkts[0].epoch, zt_tag=pkts[0].zt_tag, mac=pkts[0].mac
        ) is False
