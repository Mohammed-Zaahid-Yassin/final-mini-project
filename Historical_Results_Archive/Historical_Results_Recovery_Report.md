# Software-Only Data Audit & Consolidated Archive Report

## 1. Purpose
This archive consolidates **only** verifiable software benchmark CSVs, raw terminal logs, executed protocol tests, and the separately labeled ESP32 analytical model. Every unlogged ESP32 silicon/hardware claim has been deleted.

## 2. Deleted Unlogged Claims Audit Table

| Item | Prior Claim / Contradiction | Raw Hardware Log Status | Action Taken |
|---|---|---|---|
| ESP32 Decrypt-Each Single Latency | 14.4074 ms / 14.4 ms claimed measured/silicon | NONE (0 ESP32 serial or IDF logs in repo or git history) | Deleted from all results; replaced with separately labeled ESP32 analytical model |
| ESP32 BSGS / Kangaroo Latencies | 15.1 ms / 19.1 ms / 124 us / 840 us / 3.1 us / 18.2 us / 374x speedup | NONE (0 ESP32 hardware logs; resource_usage.csv marked platform=Simulated without generator log) | Deleted (benchmarks/resource_usage.csv removed; firmware moved to future_work/, marked untested) |
| ESP32 Physical Crossover Claim | N = 2 physical ESP32 crossover | NONE (derived from unlogged 14.4074 ms constant) | Deleted hardware claim; Python crossover taken from cross.py; ESP32 analytical model reported separately |
| ESP32 RAM / Flash / Watchdog Limits | 18,508 B / 110 KB RAM, 48-41,580 B Flash, 5,000 ms TWDT timeouts | NONE (firmware never compiled or flashed) | Deleted empirical claims; moved ESP-IDF files to future_work/esp32/ marked untested |
| ESP-IDF 2,000-Trial Throughput Claim | EXP-SILICON-01 / 02 / 03 / Week-4 HMAC-only 2000-trial runs | NONE (fabricated summary constants) | Deleted all EXP-SILICON-* and unlogged EXP-HIST-* rows |
| Hop-2 Fixed Header Offset & Limit | 194 + ceil(N/8) bytes, limit 2,544 sensors at 512 bytes | Contradicted scripts/aggregator_mqtt.py pack format | Corrected to 208 + ceil(N/8) bytes, limit 2,432 identities at 512 bytes (excluding MQTT overhead) |
| XOR Participation Tag Scope | Implied end-to-end zero-trust verification of aggregate ciphertexts | src/authentication.py compute_zt_tag signs (sensor_id, epoch) only | Clarified explicitly that XOR tag does NOT cover ciphertexts or prove aggregate correctness |
| Graph 5 Hardcoded Attack Trials | Hardcoded 8 scenarios [50, 30, ...] instead of real protocol runs across 12 ATK cases | graph5_protocol_validation.csv previously had hardcoded counts | Regenerated via real protocol execution across all 12 scenarios (ATK-01..ATK-12, 20 trials each = 240 runs) |
| Duplicate Consolidated Rows & MATH-004 ID | 439-row CSV with duplicate 2D Temp rows; duplicate MATH-004 in MATHEMATICAL_CHANGELOG.md | Audited in source generator | Eliminated duplicates; consolidated CSV built 1-to-1 from current CSVs; fixed MATH-005 ID |
| Test & Record Counts + Default Kangaroo Cap | Stated 75/79/80 test passes; Kangaroo default cap 4*sqrt(W); inconsistent month counts | Verified via pytest and src/kangaroo.py | Updated Kangaroo cap to 8*ceil(sqrt(W)) iterations; use exact pytest count from latest test_results.xml |

## 3. Verified Raw Sources Preserved
- Total raw source files archived in `Historical_Results_Archive/raw_sources/`: **32**
- Total consolidated rows in `Complete_Consolidated_Dataset.csv`: **90** (zero duplicates, zero silicon rows).
