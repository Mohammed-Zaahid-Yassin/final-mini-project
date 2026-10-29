/*
 * Pollard's Kangaroo Algorithm in C for ESP32
 * Features Jacobian projective walk, bounded 16 KB DP table (1,024 entries),
 * and periodic Task Watchdog servicing.
 */

#ifndef KANGAROO_H
#define KANGAROO_H

#include "crypto_types.h"
#include "mbedtls/ecp.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t total_steps;
    uint32_t dp_count;
    uint32_t collisions_tested;
    bool timed_out;
} kangaroo_metrics_t;

/**
 * Initializes Kangaroo context and jump tables for a given search width.
 */
ppa_status_t kangaroo_solve(
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *target,
    uint32_t search_width,
    uint32_t *out_scalar,
    kangaroo_metrics_t *metrics
);

#ifdef __cplusplus
}
#endif

#endif /* KANGAROO_H */

