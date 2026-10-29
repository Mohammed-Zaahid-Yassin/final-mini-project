/*
 * Decrypt-Each Baseline Implementation for ESP32
 * Features 1,201-entry static RAM lookup table (~14 KB)
 * for O(1) resolution of individual sensor plaintexts.
 */

#ifndef DECRYPT_EACH_H
#define DECRYPT_EACH_H

#include "crypto_types.h"
#include "mbedtls/ecp.h"

#ifdef __cplusplus
extern "C" {
#endif

#define DECRYPT_EACH_TABLE_SIZE 1201 /* Encoded M in [100, 1300] */

/**
 * Initializes the 1,201-entry static RAM lookup table (~14 KB).
 * Precomputes M * G for M in [100, 1300].
 */
ppa_status_t decrypt_each_init(mbedtls_ecp_group *grp);

/**
 * Decrypts a single sensor ciphertext (C1, C2) using private key x.
 * Computes P = C2 - x * C1 and resolves M via the 14 KB RAM table in O(1) time.
 */
ppa_status_t decrypt_each_single(
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *c1,
    const mbedtls_ecp_point *c2,
    const mbedtls_mpi *private_key_x,
    uint32_t *out_encoded_m
);

/**
 * Decrypts an array of N individual sensor ciphertexts.
 * Computes sum and average in Celsius.
 */
ppa_status_t decrypt_each_batch(
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *c1_array,
    const mbedtls_ecp_point *c2_array,
    size_t count,
    const mbedtls_mpi *private_key_x,
    uint32_t *out_m_sum,
    float *out_avg_temp
);

#ifdef __cplusplus
}
#endif

#endif /* DECRYPT_EACH_H */

