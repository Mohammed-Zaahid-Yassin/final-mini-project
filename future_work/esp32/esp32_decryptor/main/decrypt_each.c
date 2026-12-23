/*
 * Decrypt-Each Baseline Implementation in C
 * Uses 1,201-entry static RAM lookup table (~14 KB)
 */

#include "decrypt_each.h"
#include <string.h>
#include <stdlib.h>
#include "esp_log.h"
#include "mbedtls/sha256.h"

static const char *TAG = "DECRYPT_EACH";

/* 1,201 entries * 12 bytes = 14,412 bytes (~14 KB) */
static decrypt_each_entry_t s_ram_table[DECRYPT_EACH_TABLE_SIZE];
static bool s_table_initialized = false;

static int compare_entries(const void *a, const void *b) {
    const decrypt_each_entry_t *ea = (const decrypt_each_entry_t *)a;
    const decrypt_each_entry_t *eb = (const decrypt_each_entry_t *)b;
    if (ea->fingerprint < eb->fingerprint) return -1;
    if (ea->fingerprint > eb->fingerprint) return 1;
    return 0;
}

static uint64_t compute_x_fp(mbedtls_ecp_group *grp, const mbedtls_ecp_point *pt) {
    if (mbedtls_ecp_is_zero(pt)) return 0;
    uint8_t x_bytes[32];
    mbedtls_mpi_write_binary(&pt->X, x_bytes, 32);

    uint8_t sha[32];
    mbedtls_sha256(x_bytes, 32, sha, 0);

    uint64_t fp = 0;
    memcpy(&fp, sha, 8);
    return fp;
}

ppa_status_t decrypt_each_init(mbedtls_ecp_group *grp) {
    if (s_table_initialized) return PPA_SUCCESS;

    ESP_LOGI(TAG, "Initializing 1,201-entry RAM lookup table (~14 KB)...");
    mbedtls_ecp_point current_pt;
    mbedtls_ecp_point_init(&current_pt);

    mbedtls_mpi mpi_m;
    mbedtls_mpi_init(&mpi_m);

    /* Compute 100*G as base */
    mbedtls_mpi_lset(&mpi_m, 100);
    mbedtls_ecp_mul(grp, &current_pt, &mpi_m, &grp->G, NULL, NULL);

    for (uint32_t i = 0; i < DECRYPT_EACH_TABLE_SIZE; i++) {
        uint32_t m_val = 100 + i;
        uint64_t fp = compute_x_fp(grp, &current_pt);
        s_ram_table[i].fingerprint = fp;
        s_ram_table[i].encoded_m = m_val;

        /* Sequential addition: P_{i+1} = P_i + G */
        mbedtls_ecp_muladd(grp, &current_pt, &grp->P, &current_pt, &grp->P, &grp->G);
    }

    /* Sort by fingerprint for fast O(log M) binary search */
    qsort(s_ram_table, DECRYPT_EACH_TABLE_SIZE, sizeof(decrypt_each_entry_t), compare_entries);

    mbedtls_ecp_point_free(&current_pt);
    mbedtls_mpi_free(&mpi_m);

    s_table_initialized = true;
    ESP_LOGI(TAG, "RAM lookup table initialized successfully (14,412 bytes).");
    return PPA_SUCCESS;
}

ppa_status_t decrypt_each_single(
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *c1,
    const mbedtls_ecp_point *c2,
    const mbedtls_mpi *private_key_x,
    uint32_t *out_encoded_m
) {
    if (!grp || !c1 || !c2 || !private_key_x || !out_encoded_m) {
        return PPA_ERR_POINT_INVALID;
    }
    if (!s_table_initialized) {
        decrypt_each_init(grp);
    }

    /* Unmask: P = C2 - x * C1 */
    mbedtls_ecp_point p_unmasked;
    mbedtls_ecp_point xc1;
    mbedtls_ecp_point neg_xc1;

    mbedtls_ecp_point_init(&p_unmasked);
    mbedtls_ecp_point_init(&xc1);
    mbedtls_ecp_point_init(&neg_xc1);

    /* xc1 = x * C1 */
    mbedtls_ecp_mul(grp, &xc1, private_key_x, c1, NULL, NULL);

    /* neg_xc1 = (X, p - Y) */
    mbedtls_ecp_copy(&neg_xc1, &xc1);
    mbedtls_mpi_sub_mpi(&neg_xc1.Y, &grp->P, &neg_xc1.Y);

    /* P = C2 + neg_xc1 */
    mbedtls_ecp_muladd(grp, &p_unmasked, &grp->P, c2, &grp->P, &neg_xc1);

    /* Compute fingerprint of P */
    uint64_t target_fp = compute_x_fp(grp, &p_unmasked);

    /* Binary search in 14 KB table */
    int low = 0;
    int high = DECRYPT_EACH_TABLE_SIZE - 1;
    int found_idx = -1;

    while (low <= high) {
        int mid = low + (high - low) / 2;
        if (s_ram_table[mid].fingerprint == target_fp) {
            found_idx = mid;
            break;
        } else if (s_ram_table[mid].fingerprint < target_fp) {
            low = mid + 1;
        } else {
            high = mid - 1;
        }
    }

    ppa_status_t status = PPA_ERR_DLP_TIMEOUT;
    if (found_idx >= 0) {
        *out_encoded_m = s_ram_table[found_idx].encoded_m;
        status = PPA_SUCCESS;
    }

    mbedtls_ecp_point_free(&p_unmasked);
    mbedtls_ecp_point_free(&xc1);
    mbedtls_ecp_point_free(&neg_xc1);

    return status;
}

ppa_status_t decrypt_each_batch(
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *c1_array,
    const mbedtls_ecp_point *c2_array,
    size_t count,
    const mbedtls_mpi *private_key_x,
    uint32_t *out_m_sum,
    float *out_avg_temp
) {
    if (!grp || !c1_array || !c2_array || !private_key_x || !out_m_sum || !out_avg_temp || count == 0) {
        return PPA_ERR_POINT_INVALID;
    }

    uint32_t total_m = 0;
    for (size_t i = 0; i < count; i++) {
        uint32_t m_i = 0;
        ppa_status_t st = decrypt_each_single(grp, &c1_array[i], &c2_array[i], private_key_x, &m_i);
        if (st != PPA_SUCCESS) {
            return st;
        }
        total_m += m_i;
    }

    *out_m_sum = total_m;
    /* Convert encoded sum back to average temperature: T_avg = (M_sum / 10N) - 50.0 */
    *out_avg_temp = ((float)total_m / (10.0f * (float)count)) - 50.0f;
    return PPA_SUCCESS;
}

