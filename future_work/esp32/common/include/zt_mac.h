/*
 * Zero-Trust XOR-Homomorphic MAC Implementation for ESP32 (Mbed TLS)
 */

#ifndef ZT_MAC_H
#define ZT_MAC_H

#include "crypto_types.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * Derives a 32-byte per-sensor key from the master key in O(1) RAM.
 * K_i = HMAC_SHA256(K_master, pack_>I(sensor_id))
 */
ppa_status_t zt_derive_sensor_key(
    const uint8_t *master_key,
    uint32_t sensor_id,
    uint8_t *out_key
);

/**
 * Computes an epoch-bound participation tag for a sensor.
 * T_i = HMAC_SHA256(K_i, pack_>I(sensor_id) || pack_>Q(epoch))
 */
ppa_status_t zt_compute_tag(
    const uint8_t *sensor_key,
    uint32_t sensor_id,
    uint64_t epoch,
    uint8_t *out_tag
);

/**
 * Bitwise XOR combination of two 32-byte tags: out ^= in
 */
void zt_xor_accumulate(uint8_t *accum, const uint8_t *tag);

/**
 * Reconstructs and verifies the aggregate Zero-Trust XOR-MAC.
 * Decryptor regenerates T_i for each active bit in bitmask and compares.
 */
ppa_status_t zt_verify_aggregate_mac(
    const uint8_t *master_key,
    const uint8_t *bitmask,
    size_t bitmask_len,
    uint32_t declared_count,
    uint64_t epoch,
    const uint8_t *received_mac_agg
);

#ifdef __cplusplus
}
#endif

#endif /* ZT_MAC_H */

