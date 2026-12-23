"""
Executes all 240 protocol validation runs (ATK-01..ATK-12, 20 trials each),
explicitly split into:
  - VALID CASE:  ATK-01 (20 trials, expected Accepted)
  - ATTACK CASES: ATK-02..ATK-12 (220 trials, expected Rejected)

Saves full per-trial output log to `results/logs/protocol_validation_240.log`.
"""

import datetime
import os
import secrets
import sys

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_DIR)

from src.config import G, ERR_EPOCH_REPLAY, ERR_N_OUT_OF_BOUNDS
from src.elgamal import generate_keypair
from src.protocol import SensorNode, Aggregator, Decryptor
from src.authentication import (
    SensorPacket,
    AggregatePacket,
    derive_sensor_key,
    build_bitmask,
    compute_hop2_mac,
    verify_hop1_mac,
    ERR_ZT_AUTH_FAIL,
    ERR_HOP1_AUTH_FAIL,
    ERR_HOP2_AUTH_FAIL,
)


def run_240_validation_log() -> str:
    rng_priv, rng_pub = generate_keypair()
    universe = [1, 2, 3, 4, 5, 6, 7, 8]
    trials_per_case = 20

    def run_single(atk_id: str):
        master_key = secrets.token_bytes(32)
        dec_key = secrets.token_bytes(32)
        skeys = {sid: derive_sensor_key(master_key, sid) for sid in universe}
        sensors = {sid: SensorNode(sid, skeys[sid], rng_pub) for sid in universe}
        agg = Aggregator(dec_key, skeys, universe)
        dec = Decryptor(master_key, rng_priv, rng_pub, dec_key, universe, min_quorum=5)
        ep = 100
        pkts = [sensors[sid].generate_reading(20.0 + sid, ep) for sid in [1, 2, 3, 4, 5]]

        if atk_id == "ATK-01":
            ap, _, _ = agg.aggregate_epoch(pkts, ep)
            ok, reason, _ = dec.process_aggregate(ap)
            return ok is True, f"ACCEPTED ({reason})"
        if atk_id == "ATK-02":
            bad = SensorPacket(pkts[0].sensor_id, pkts[0].c1, pkts[0].c2 + G, pkts[0].seq, ep, pkts[0].zt_tag, pkts[0].mac)
            ok, reason = agg.verify_sensor_packet(bad, ep)
            return (not ok) and reason == ERR_HOP1_AUTH_FAIL, reason
        if atk_id == "ATK-03":
            bad = SensorPacket(pkts[0].sensor_id, pkts[0].c1, pkts[0].c2, pkts[0].seq, ep, pkts[0].zt_tag, b"\xAB" * 32)
            ok, reason = agg.verify_sensor_packet(bad, ep)
            return (not ok) and reason == ERR_HOP1_AUTH_FAIL, reason
        if atk_id == "ATK-04":
            agg.aggregate_epoch(pkts, ep)
            # Replay valid packet WITHIN the active epoch ep -> asserts replay error, NOT stale epoch
            ok, reason = agg.verify_sensor_packet(pkts[0], ep)
            return (not ok) and reason.startswith("REJECT_REPLAY_OR_OUT_OF_ORDER"), reason
        if atk_id == "ATK-05":
            # Same epoch: accept valid seq=2, then send validly signed seq=1 from same sensor
            s1_seq1 = pkts[0]
            s1_seq2 = sensors[1].generate_reading(22.0, ep)
            assert s1_seq1.seq == 1 and s1_seq2.seq == 2
            _, acc_ids, _ = agg.aggregate_epoch([s1_seq2] + pkts[1:], ep)
            assert 1 in acc_ids and agg.last_seq["1"] == 2
            ok, reason = agg.verify_sensor_packet(s1_seq1, ep)
            return (not ok) and reason.startswith("REJECT_REPLAY_OR_OUT_OF_ORDER") and "seq 1 <= last seen 2" in reason, reason
        if atk_id == "ATK-06":
            old_p = sensors[2].generate_reading(22.0, ep - 1)
            ok, reason = agg.verify_sensor_packet(old_p, ep + 1)
            return (not ok) and "REJECT_STALE_EPOCH" in reason, reason
        if atk_id == "ATK-07":
            unk = SensorPacket(999, pkts[0].c1, pkts[0].c2, 1, ep, pkts[0].zt_tag, pkts[0].mac)
            ok, reason = agg.verify_sensor_packet(unk, ep)
            return (not ok) and "REJECT_UNKNOWN_SENSOR" in reason, reason
        if atk_id == "ATK-08":
            ap, _, _ = agg.aggregate_epoch(pkts, ep)
            bad_ap = AggregatePacket(ap.c1_agg, ap.c2_agg, ap.count, ap.epoch, ap.bitmask, ap.zt_mac_agg, b"\xCD" * 32)
            ok, reason, _ = dec.process_aggregate(bad_ap)
            return (not ok) and reason == ERR_HOP2_AUTH_FAIL, reason
        if atk_id == "ATK-09":
            ap, _, _ = agg.aggregate_epoch(pkts, ep)
            wrong_n = 6  # In-range (min_quorum=5 <= 6 <= universe=8), mismatches bitmask weight=5
            assert dec.min_quorum <= wrong_n <= len(universe) and wrong_n != ap.count
            h2 = compute_hop2_mac(dec_key, ap.c1_agg, ap.c2_agg, wrong_n, ep, ap.bitmask, ap.zt_mac_agg)
            bad_ap = AggregatePacket(ap.c1_agg, ap.c2_agg, wrong_n, ep, ap.bitmask, ap.zt_mac_agg, h2)
            ok, reason, _ = dec.process_aggregate(bad_ap)
            return (not ok) and reason == ERR_N_OUT_OF_BOUNDS, f"{reason} (wrong in-range N={wrong_n}, bitmask weight={ap.count}, bounds=[{dec.min_quorum},{len(universe)}])"
        if atk_id == "ATK-10":
            ap, _, _ = agg.aggregate_epoch(pkts, ep)
            bad_bm = build_bitmask([1, 2, 3, 4, 6], universe)
            h2 = compute_hop2_mac(dec_key, ap.c1_agg, ap.c2_agg, 5, ep, bad_bm, ap.zt_mac_agg)
            bad_ap = AggregatePacket(ap.c1_agg, ap.c2_agg, 5, ep, bad_bm, ap.zt_mac_agg, h2)
            ok, reason, _ = dec.process_aggregate(bad_ap)
            return (not ok) and reason == ERR_ZT_AUTH_FAIL, reason
        if atk_id == "ATK-11":
            ap, _, _ = agg.aggregate_epoch(pkts, ep)
            dec.process_aggregate(ap)
            h2 = compute_hop2_mac(dec_key, ap.c1_agg, ap.c2_agg, 5, ep - 1, ap.bitmask, ap.zt_mac_agg)
            old_ap = AggregatePacket(ap.c1_agg, ap.c2_agg, 5, ep - 1, ap.bitmask, ap.zt_mac_agg, h2)
            ok, reason, _ = dec.process_aggregate(old_ap)
            return (not ok) and reason == ERR_EPOCH_REPLAY, reason
        if atk_id == "ATK-12":
            ok = verify_hop1_mac(
                skeys[2], pkts[0].sensor_id, pkts[0].c1, pkts[0].c2,
                pkts[0].seq, pkts[0].epoch, pkts[0].zt_tag, pkts[0].mac
            )
            return (ok is False), "REJECT_ISOLATED_SENSOR_KEY" if not ok else "UNEXPECTED_ACCEPT"
        raise ValueError(atk_id)

    valid_defs = [("ATK-01", "Valid Sensor Packet (Normal Baseline)", "Accepted")]
    attack_defs = [
        ("ATK-02", "MitM Ciphertext Tamper (Hop 1)", "Rejected (Bad MAC)"),
        ("ATK-03", "Forged Sensor MAC (Hop 1)", "Rejected (Bad MAC)"),
        ("ATK-04", "Packet Replay Attack", "Rejected (Stale/Replay)"),
        ("ATK-05", "Out-of-Order Sequence Number", "Rejected (Bad Seq)"),
        ("ATK-06", "Stale Cross-Epoch Packet", "Rejected (Stale Epoch)"),
        ("ATK-07", "Unregistered Sensor Injection", "Rejected (Unknown ID)"),
        ("ATK-08", "Forged Aggregate MAC (Hop 2)", "Rejected (Bad MAC)"),
        ("ATK-09", "Metadata Tampering (Count N)", "Rejected (Bitmask Count)"),
        ("ATK-10", "Metadata Tampering (Bitmask)", "Rejected (ZT XOR-MAC)"),
        ("ATK-11", "Non-Monotonic Epoch (Decryptor)", "Rejected (Epoch Replay)"),
        ("ATK-12", "Sensor Key Confusion", "Rejected (Isolated Key)"),
    ]

    lines = [
        "=" * 84,
        "  240 PROTOCOL VALIDATION RUNS — SPLIT INTO VALID AND ATTACK CASES",
        f"  Timestamp: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "=" * 84,
        "",
        "--- SECTION A: VALID CASES (1 scenario x 20 trials = 20 runs) ---",
    ]
    valid_pass = 0
    for atk_id, name, exp in valid_defs:
        sc_pass = 0
        for t in range(1, trials_per_case + 1):
            ok, detail = run_single(atk_id)
            sc_pass += int(ok)
            lines.append(f"[{atk_id}] trial={t:02d}/20 | VALID  | {'PASS' if ok else 'FAIL'} | {detail}")
        valid_pass += sc_pass
        lines.append(f"  => Summary {atk_id} ({name}): {sc_pass}/{trials_per_case} accepted")

    lines.extend(["", "--- SECTION B: ATTACK CASES (11 scenarios x 20 trials = 220 runs) ---"])
    attack_pass = 0
    for atk_id, name, exp in attack_defs:
        sc_pass = 0
        for t in range(1, trials_per_case + 1):
            ok, detail = run_single(atk_id)
            sc_pass += int(ok)
            lines.append(f"[{atk_id}] trial={t:02d}/20 | ATTACK | {'PASS' if ok else 'FAIL'} | {detail}")
        attack_pass += sc_pass
        lines.append(f"  => Summary {atk_id} ({name}): {sc_pass}/{trials_per_case} rejected")

    lines.extend([
        "",
        "=" * 84,
        f"  VALID CASES:  {valid_pass}/20 accepted ({valid_pass/20*100:.1f}%)",
        f"  ATTACK CASES: {attack_pass}/220 rejected ({attack_pass/220*100:.1f}%)",
        f"  COMBINED:     {valid_pass + attack_pass}/240 enforced ({(valid_pass+attack_pass)/240*100:.1f}%)",
        "=" * 84,
    ])

    out_path = os.path.join(WORKSPACE_DIR, "results", "logs", "protocol_validation_240.log")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Saved: {out_path}")
    print("\n".join(lines[-10:]))
    return out_path


if __name__ == "__main__":
    run_240_validation_log()
