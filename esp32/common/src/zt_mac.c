/*
 * Zero-Trust XOR-Homomorphic MAC Implementation in C
 * Uses Mbed TLS Hardware SHA-256 Driver
 */

#include "zt_mac.h"
#include <string.h>
#include "mbedtls/md.h"

ppa_status_t zt_derive_sensor_key(
    const uint8_t *master_key,
    uint32_t sensor_id,
    uint8_t *out_key
) {
    if (!master_key || !out_key) {
        return PPA_ERR_ZT_AUTH_FAIL;
    }

    uint8_t sid_be[4];
    sid_be[0] = (uint8_t)((sensor_id >> 24) & 0xFF);
    sid_be[1] = (uint8_t)((sensor_id >> 16) & 0xFF);
    sid_be[2] = (uint8_t)((sensor_id >> 8) & 0xFF);
    sid_be[3] = (uint8_t)(sensor_id & 0xFF);

    const mbedtls_md_info_t *md_info = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    int ret = mbedtls_md_hmac(md_info, master_key, 32, sid_be, 4, out_key);
    return (ret == 0) ? PPA_SUCCESS : PPA_ERR_ZT_AUTH_FAIL;
}

ppa_status_t zt_compute_tag(
    const uint8_t *sensor_key,
    uint32_t sensor_id,
    uint64_t epoch,
    uint8_t *out_tag
) {
    if (!sensor_key || !out_tag) {
        return PPA_ERR_ZT_AUTH_FAIL;
    }

    uint8_t payload[12];
    payload[0] = (uint8_t)((sensor_id >> 24) & 0xFF);
    payload[1] = (uint8_t)((sensor_id >> 16) & 0xFF);
    payload[2] = (uint8_t)((sensor_id >> 8) & 0xFF);
    payload[3] = (uint8_t)(sensor_id & 0xFF);

    for (int i = 0; i < 8; i++) {
        payload[4 + i] = (uint8_t)((epoch >> ((7 - i) * 8)) & 0xFF);
    }

    const mbedtls_md_info_t *md_info = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    int ret = mbedtls_md_hmac(md_info, sensor_key, 32, payload, 12, out_tag);
    return (ret == 0) ? PPA_SUCCESS : PPA_ERR_ZT_AUTH_FAIL;
}

void zt_xor_accumulate(uint8_t *accum, const uint8_t *tag) {
    for (int i = 0; i < 32; i++) {
        accum[i] ^= tag[i];
    }
}

ppa_status_t zt_verify_aggregate_mac(
    const uint8_t *master_key,
    const uint8_t *bitmask,
    size_t bitmask_len,
    uint32_t declared_count,
    uint64_t epoch,
    const uint8_t *received_mac_agg
) {
    if (!master_key || !bitmask || !received_mac_agg) {
        return PPA_ERR_ZT_AUTH_FAIL;
    }

    uint8_t expected_mac[32];
    memset(expected_mac, 0, 32);
    uint32_t active_count = 0;

    for (size_t byte_idx = 0; byte_idx < bitmask_len; byte_idx++) {
        uint8_t b = bitmask[byte_idx];
        if (b == 0) continue;

        for (int bit_idx = 0; bit_idx < 8; bit_idx++) {
            if ((b >> bit_idx) & 1) {
                active_count++;
                uint32_t sensor_id = (uint32_t)(byte_idx * 8 + bit_idx + 1);

                uint8_t k_i[32];
                uint8_t t_i[32];

                if (zt_derive_sensor_key(master_key, sensor_id, k_i) != PPA_SUCCESS) {
                    return PPA_ERR_ZT_AUTH_FAIL;
                }
                if (zt_compute_tag(k_i, sensor_id, epoch, t_i) != PPA_SUCCESS) {
                    return PPA_ERR_ZT_AUTH_FAIL;
                }

                zt_xor_accumulate(expected_mac, t_i);
            }
        }
    }

    if (active_count != declared_count) {
        return PPA_ERR_N_OUT_OF_BOUNDS;
    }

    // Constant-time memory comparison
    int diff = 0;
    for (int i = 0; i < 32; i++) {
        diff |= (expected_mac[i] ^ received_mac_agg[i]);
    }

    return (diff == 0) ? PPA_SUCCESS : PPA_ERR_ZT_AUTH_FAIL;
}

