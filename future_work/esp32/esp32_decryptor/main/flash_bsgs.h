/*
 * Flash-Resident Baby-Step Giant-Step (BSGS) in C for ESP32
 * Uses esp_partition_mmap for zero-copy binary search over SPI Flash.
 */

#ifndef FLASH_BSGS_H
#define FLASH_BSGS_H

#include "crypto_types.h"
#include "esp_partition.h"
#include "mbedtls/ecp.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    const esp_partition_t *partition;
    esp_partition_mmap_handle_t mmap_handle;
    const bsgs_entry_t *table;
    size_t entries_count;
    bool is_initialized;
} flash_bsgs_ctx_t;

/**
 * Initializes and memory-maps the bsgs_data partition.
 */
ppa_status_t flash_bsgs_init(flash_bsgs_ctx_t *ctx);

/**
 * Unmaps the flash partition.
 */
void flash_bsgs_deinit(flash_bsgs_ctx_t *ctx);

/**
 * Recovers bounded discrete logarithm x such that target == x * G.
 * Returns recovered scalar in out_scalar.
 */
ppa_status_t flash_bsgs_solve(
    flash_bsgs_ctx_t *ctx,
    mbedtls_ecp_group *grp,
    const mbedtls_ecp_point *target,
    uint32_t search_width,
    uint32_t *out_scalar,
    uint32_t *out_giant_steps
);

#ifdef __cplusplus
}
#endif

#endif /* FLASH_BSGS_H */

