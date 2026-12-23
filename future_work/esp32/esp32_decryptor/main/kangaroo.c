/*
 * Pollard's Kangaroo Algorithm Implementation in C
 * Uses 16 KB Bounded Static DP Table and Watchdog Reset
 */

#include "kangaroo.h"
#include <string.h>
#include <math.h>
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "mbedtls/sha256.h"

static const char *TAG = "KANGAROO";

#define DP_TABLE_CAPACITY 1024
#define NUM_JUMPS         20

/* Statically allocated DP table: 1024 * 16 bytes = 16,384 bytes (16 KB) */
static dp_record_t s_dp_table[DP_TABLE_CAPACITY];
static uint32_t s_dp_count = 0;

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

static bool check_is_dp(uint64_t fp, uint32_t d_bits) {
    if (d_bits == 0) return true;
    uint32_t mask = (1U << d_bits) - 1;
    return ((uint32_t)fp & mask) == 0;
}

ppa_status_t kangaroo_solve(
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *target,
    uint32_t search_width,
    uint32_t *out_scalar,
    kangaroo_metrics_t *metrics
) {
    if (!grp || !target || !out_scalar) return PPA_ERR_POINT_INVALID;

    if (metrics) memset(metrics, 0, sizeof(kangaroo_metrics_t));
    s_dp_count = 0;

    if (mbedtls_ecp_is_zero(target)) {
        *out_scalar = 0;
        return PPA_SUCCESS;
    }

    uint32_t sqrt_w = (uint32_t)ceil(sqrt((double)search_width));
    uint32_t step_cap = 8 * sqrt_w;

    /* Calibrate d_bits so expected DPs ~ 8*sqrt(W)/2^d <= 1024 */
    uint32_t d_bits = 2;
    if (search_width > 65536) d_bits = 4;
    if (search_width > 1000000) d_bits = 6;

    /* Jump table precomputation */
    uint32_t mean_jump = (uint32_t)(0.5 * sqrt_w);
    if (mean_jump < 1) mean_jump = 1;

    uint32_t jump_distances[NUM_JUMPS];
    mbedtls_ecp_point jump_points[NUM_JUMPS];
    mbedtls_mpi j_mpi;
    mbedtls_mpi_init(&j_mpi);

    for (int r = 0; r < NUM_JUMPS; r++) {
        mbedtls_ecp_point_init(&jump_points[r]);
        double factor = pow(4.0 / 3.0, r - (NUM_JUMPS / 2));
        jump_distances[r] = (uint32_t)(mean_jump * factor);
        if (jump_distances[r] < 1) jump_distances[r] = 1;

        mbedtls_mpi_lset(&j_mpi, jump_distances[r]);
        mbedtls_ecp_mul(grp, &jump_points[r], &j_mpi, &grp->G, NULL, NULL);
    }

    /* Initialize Tame: starts at W / 2 */
    uint32_t x_tame_start = search_width / 2;
    mbedtls_ecp_point p_tame;
    mbedtls_ecp_point_init(&p_tame);
    mbedtls_mpi_lset(&j_mpi, x_tame_start);
    mbedtls_ecp_mul(grp, &p_tame, &j_mpi, &grp->G, NULL, NULL);
    uint32_t d_tame = 0;

    /* Initialize Wild: starts at target */
    mbedtls_ecp_point p_wild;
    mbedtls_ecp_point_init(&p_wild);
    mbedtls_ecp_copy(&p_wild, target);
    uint32_t d_wild = 0;

    mbedtls_ecp_point check_pt;
    mbedtls_ecp_point_init(&check_pt);

    ppa_status_t status = PPA_ERR_DLP_TIMEOUT;

    for (uint32_t step = 0; step < step_cap; step++) {
        if (metrics) metrics->total_steps += 2;

        /* Watchdog Reset every 1024 steps to prevent CPU starvation */
        if ((step & 0x3FF) == 0) {
            esp_task_wdt_reset();
        }

        /* --- Tame Step --- */
        uint32_t r_tame = p_tame.X.p[0] % NUM_JUMPS;
        mbedtls_ecp_muladd(grp, &p_tame, &grp->P, &p_tame, &grp->P, &jump_points[r_tame]);
        d_tame += jump_distances[r_tame];

        uint64_t fp_tame = compute_x_fp(grp, &p_tame);
        if (check_is_dp(fp_tame, d_bits)) {
            /* Check collision against Wild entries */
            for (uint32_t i = 0; i < s_dp_count; i++) {
                if (s_dp_table[i].walk_type == 1) { /* Wild record */
                    uint64_t rec_fp;
                    memcpy(&rec_fp, s_dp_table[i].fingerprint, 8);
                    if (rec_fp == fp_tame) {
                        if (metrics) metrics->collisions_tested++;
                        uint32_t cand = x_tame_start + d_tame - s_dp_table[i].distance;
                        if (cand < search_width) {
                            mbedtls_mpi_lset(&j_mpi, cand);
                            mbedtls_ecp_mul(grp, &check_pt, &j_mpi, &grp->G, NULL, NULL);
                            if (mbedtls_ecp_point_cmp(&check_pt, target) == 0) {
                                *out_scalar = cand;
                                status = PPA_SUCCESS;
                                break;
                            }
                        }
                    }
                }
            }
            if (status == PPA_SUCCESS) break;

            if (s_dp_count < DP_TABLE_CAPACITY) {
                memcpy(s_dp_table[s_dp_count].fingerprint, &fp_tame, 8);
                s_dp_table[s_dp_count].distance = d_tame;
                s_dp_table[s_dp_count].walk_type = 0; /* Tame */
                s_dp_count++;
            }
        }

        /* --- Wild Step --- */
        uint32_t r_wild = p_wild.X.p[0] % NUM_JUMPS;
        mbedtls_ecp_muladd(grp, &p_wild, &grp->P, &p_wild, &grp->P, &jump_points[r_wild]);
        d_wild += jump_distances[r_wild];

        uint64_t fp_wild = compute_x_fp(grp, &p_wild);
        if (check_is_dp(fp_wild, d_bits)) {
            /* Check collision against Tame entries */
            for (uint32_t i = 0; i < s_dp_count; i++) {
                if (s_dp_table[i].walk_type == 0) { /* Tame record */
                    uint64_t rec_fp;
                    memcpy(&rec_fp, s_dp_table[i].fingerprint, 8);
                    if (rec_fp == fp_wild) {
                        if (metrics) metrics->collisions_tested++;
                        uint32_t cand = x_tame_start + s_dp_table[i].distance - d_wild;
                        if (cand < search_width) {
                            mbedtls_mpi_lset(&j_mpi, cand);
                            mbedtls_ecp_mul(grp, &check_pt, &j_mpi, &grp->G, NULL, NULL);
                            if (mbedtls_ecp_point_cmp(&check_pt, target) == 0) {
                                *out_scalar = cand;
                                status = PPA_SUCCESS;
                                break;
                            }
                        }
                    }
                }
            }
            if (status == PPA_SUCCESS) break;

            if (s_dp_count < DP_TABLE_CAPACITY) {
                memcpy(s_dp_table[s_dp_count].fingerprint, &fp_wild, 8);
                s_dp_table[s_dp_count].distance = d_wild;
                s_dp_table[s_dp_count].walk_type = 1; /* Wild */
                s_dp_count++;
            }
        }
    }

    if (metrics) {
        metrics->dp_count = s_dp_count;
        metrics->timed_out = (status != PPA_SUCCESS);
    }

    /* Cleanup */
    for (int r = 0; r < NUM_JUMPS; r++) {
        mbedtls_ecp_point_free(&jump_points[r]);
    }
    mbedtls_ecp_point_free(&p_tame);
    mbedtls_ecp_point_free(&p_wild);
    mbedtls_ecp_point_free(&check_pt);
    mbedtls_mpi_free(&j_mpi);

    return status;
}

