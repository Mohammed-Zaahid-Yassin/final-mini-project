/*
 * Flash-Resident BSGS Implementation in C for ESP32
 */

#include "flash_bsgs.h"
#include <string.h>
#include <math.h>
#include "esp_log.h"
#include "mbedtls/sha256.h"

static const char *TAG = "FLASH_BSGS";

static uint64_t compute_point_fingerprint(mbedtls_ecp_group *grp, const mbedtls_ecp_point *pt) {
    if (mbedtls_ecp_is_zero(pt)) {
        return 0;
    }
    uint8_t x_bytes[32];
    size_t olen = 0;
    mbedtls_mpi_write_binary(&pt->X, x_bytes, 32);

    uint8_t sha_out[32];
    mbedtls_sha256(x_bytes, 32, sha_out, 0);

    uint64_t fp = 0;
    memcpy(&fp, sha_out, 8);
    return fp;
}

ppa_status_t flash_bsgs_init(flash_bsgs_ctx_t *ctx) {
    if (!ctx) return PPA_ERR_FLASH_MMAP_FAIL;
    memset(ctx, 0, sizeof(flash_bsgs_ctx_t));

    ctx->partition = esp_partition_find_first(
        ESP_PARTITION_TYPE_DATA,
        0x99, /* Subtype 0x99 for bsgs_data */
        "bsgs_data"
    );

    if (!ctx->partition) {
        ESP_LOGE(TAG, "Failed to find 'bsgs_data' partition!");
        return PPA_ERR_FLASH_MMAP_FAIL;
    }

    const void *mapped_ptr = NULL;
    esp_err_t err = esp_partition_mmap(
        ctx->partition,
        0,
        ctx->partition->size,
        ESP_PARTITION_MMAP_DATA,
        &mapped_ptr,
        &ctx->mmap_handle
    );

    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_partition_mmap failed: %d", err);
        return PPA_ERR_FLASH_MMAP_FAIL;
    }

    ctx->table = (const bsgs_entry_t *)mapped_ptr;
    ctx->entries_count = ctx->partition->size / sizeof(bsgs_entry_t);
    ctx->is_initialized = true;

    ESP_LOGI(TAG, "Mapped BSGS Flash table: %u entries (%u bytes)",
             (unsigned int)ctx->entries_count, (unsigned int)ctx->partition->size);
    return PPA_SUCCESS;
}

void flash_bsgs_deinit(flash_bsgs_ctx_t *ctx) {
    if (ctx && ctx->is_initialized) {
        esp_partition_munmap(ctx->mmap_handle);
        ctx->is_initialized = false;
        ctx->table = NULL;
    }
}

static int binary_search_table(const bsgs_entry_t *table, size_t count, uint64_t target_fp) {
    size_t low = 0;
    size_t high = count;

    while (low < high) {
        size_t mid = low + (high - low) / 2;
        if (table[mid].fingerprint < target_fp) {
            low = mid + 1;
        } else {
            high = mid;
        }
    }
    return (int)low;
}

ppa_status_t flash_bsgs_solve(
    flash_bsgs_ctx_t *ctx,
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *target,
    uint32_t search_width,
    uint32_t *out_scalar,
    uint32_t *out_giant_steps
) {
    if (!ctx || !ctx->is_initialized || !grp || !target || !out_scalar) {
        return PPA_ERR_POINT_INVALID;
    }

    if (mbedtls_ecp_is_zero(target)) {
        *out_scalar = 0;
        if (out_giant_steps) *out_giant_steps = 0;
        return PPA_SUCCESS;
    }

    uint32_t m = (uint32_t)ceil(sqrt((double)search_width));
    if (m > ctx->entries_count) {
        m = ctx->entries_count;
    }

    /* Compute Stride: M_stride = m * G */
    mbedtls_ecp_point m_stride;
    mbedtls_ecp_point neg_stride;
    mbedtls_ecp_point current_q;
    mbedtls_ecp_point check_pt;

    mbedtls_ecp_point_init(&m_stride);
    mbedtls_ecp_point_init(&neg_stride);
    mbedtls_ecp_point_init(&current_q);
    mbedtls_ecp_point_init(&check_pt);

    mbedtls_mpi m_mpi;
    mbedtls_mpi_init(&m_mpi);
    mbedtls_mpi_set_bit(&m_mpi, 0, 1);
    mbedtls_mpi_lset(&m_mpi, m);

    /* m_stride = m * G */
    mbedtls_ecp_mul(grp, &m_stride, &m_mpi, &grp->G, NULL, NULL);

    /* neg_stride = -m_stride = (X, p - Y) */
    mbedtls_ecp_copy(&neg_stride, &m_stride);
    mbedtls_mpi_sub_mpi(&neg_stride.Y, &grp->P, &neg_stride.Y);

    /* current_q = target */
    mbedtls_ecp_copy(&current_q, target);

    ppa_status_t status = PPA_ERR_DLP_TIMEOUT;
    uint32_t giant_steps = 0;

    for (uint32_t i = 0; i <= m; i++) {
        giant_steps++;
        uint64_t q_fp = compute_point_fingerprint(grp, &current_q);

        int idx = binary_search_table(ctx->table, ctx->entries_count, q_fp);
        while (idx < ctx->entries_count && ctx->table[idx].fingerprint == q_fp) {
            uint32_t j = ctx->table[idx].scalar_idx;

            /* Candidate 1: k = i*m + j */
            uint32_t cand1 = i * m + j;
            if (cand1 < search_width) {
                mbedtls_mpi_lset(&m_mpi, cand1);
                mbedtls_ecp_mul(grp, &check_pt, &m_mpi, &grp->G, NULL, NULL);
                if (mbedtls_ecp_point_cmp(&check_pt, target) == 0) {
                    *out_scalar = cand1;
                    status = PPA_SUCCESS;
                    break;
                }
            }

            /* Candidate 2: k = i*m - j (Weierstrass +-Y symmetry) */
            if (i * m >= j) {
                uint32_t cand2 = i * m - j;
                if (cand2 < search_width) {
                    mbedtls_mpi_lset(&m_mpi, cand2);
                    mbedtls_ecp_mul(grp, &check_pt, &m_mpi, &grp->G, NULL, NULL);
                    if (mbedtls_ecp_point_cmp(&check_pt, target) == 0) {
                        *out_scalar = cand2;
                        status = PPA_SUCCESS;
                        break;
                    }
                }
            }
            idx++;
        }

        if (status == PPA_SUCCESS) break;

        /* Advance: Q = Q + neg_stride */
        mbedtls_ecp_muladd(grp, &current_q, &grp->P, &current_q, &grp->P, &neg_stride);
    }

    if (out_giant_steps) *out_giant_steps = giant_steps;

    mbedtls_ecp_point_free(&m_stride);
    mbedtls_ecp_point_free(&neg_stride);
    mbedtls_ecp_point_free(&current_q);
    mbedtls_ecp_point_free(&check_pt);
    mbedtls_mpi_free(&m_mpi);

    return status;
}

