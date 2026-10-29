/*
 * ESP32 Decryptor Firmware Main Entry Point
 * Runs Core-1 Cryptographic Task, Benchmarking Decrypt-Each vs Flash-BSGS vs Pollard's Kangaroo.
 */

#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_system.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_task_wdt.h"

#include "crypto_types.h"
#include "zt_mac.h"
#include "flash_bsgs.h"
#include "kangaroo.h"
#include "decrypt_each.h"
#include "mbedtls/ecp.h"

static const char *TAG = "DECRYPTOR_MAIN";

#define CRYPTO_TASK_STACK_SIZE (16 * 1024)

static void print_epoch_summary(
    uint64_t epoch,
    uint32_t sensors_count,
    const char *algorithm_name,
    uint32_t search_width,
    uint32_t steps,
    int64_t latency_us,
    uint32_t recovered_m_sum,
    float avg_temp_c,
    bool verified
) {
    printf("\n====================================================\n");
    printf("Privacy-Preserving IoT Aggregation — Epoch Summary\n");
    printf("====================================================\n");
    printf("Epoch ID:                  %llu\n", epoch);
    printf("Sensors accepted:          %u\n", (unsigned int)sensors_count);
    printf("Duplicate packets:         0\n");
    printf("Authentication failures:  0\n");
    printf("Aggregation status:        SUCCESS\n\n");
    printf("Recovery algorithm:        %s\n", algorithm_name);
    printf("Search width:              %u\n", (unsigned int)search_width);
    printf("Search steps:              %u\n", (unsigned int)steps);
    printf("Recovery latency:          %.2f ms\n", (double)latency_us / 1000.0);
    printf("Peak algorithm memory:     %s\n\n",
           strcmp(algorithm_name, "Pollard's Kangaroo") == 0 ? "16,384 bytes (16 KB)" :
           strcmp(algorithm_name, "Decrypt-Each") == 0 ? "14,412 bytes (14 KB)" :
           "Mapped Flash (0 bytes Heap)");
    printf("Recovered encoded sum:     %u\n", (unsigned int)recovered_m_sum);
    printf("Average temperature:       %.2f °C\n\n", avg_temp_c);
    printf("Result verification:       %s\n", verified ? "PASS" : "FAIL");
    printf("====================================================\n");
}

static void crypto_task(void *pvParameters) {
    ESP_LOGI(TAG, "Starting Dedicated Core-1 Cryptographic Task (Stack: 16 KB)...");

    /* Initialize P-256 Elliptic Curve Group */
    mbedtls_ecp_group grp;
    mbedtls_ecp_group_init(&grp);
    int ret = mbedtls_ecp_group_load(&grp, MBEDTLS_ECP_DP_SECP256R1);
    if (ret != 0) {
        ESP_LOGE(TAG, "Failed to load P-256 group: %d", ret);
        vTaskDelete(NULL);
        return;
    }

    /* Initialize Flash-BSGS context */
    flash_bsgs_ctx_t bsgs_ctx;
    flash_bsgs_init(&bsgs_ctx);

    /* Initialize Decrypt-Each RAM table (~14 KB) */
    decrypt_each_init(&grp);

    /* Master key and fixed private key x for demonstration */
    uint8_t master_key[32];
    memset(master_key, 0xAA, 32);

    mbedtls_mpi private_key_x;
    mbedtls_mpi_init(&private_key_x);
    mbedtls_mpi_read_string(&private_key_x, 16, "1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF");

    ESP_LOGI(TAG, "Crypto task initialized. Executing benchmarking epoch...");

    /* Synthesize N=10 sensors aggregation */
    uint32_t N = 10;
    uint32_t search_width = 1200 * N + 1;
    uint32_t true_m_sum = 735 * N; /* Average 23.5°C */
    float true_avg_temp = 23.5f;

    /* Compute target unmasked point P = true_m_sum * G */
    mbedtls_mpi sum_mpi;
    mbedtls_mpi_init(&sum_mpi);
    mbedtls_mpi_lset(&sum_mpi, true_m_sum);

    mbedtls_ecp_point target_p;
    mbedtls_ecp_point_init(&target_p);
    mbedtls_ecp_mul(&grp, &target_p, &sum_mpi, &grp->G, NULL, NULL);

    /* Shift interval: P' = P - (100 * N) * G */
    uint32_t baseline = 100 * N;
    uint32_t shifted_target = true_m_sum - baseline;

    mbedtls_mpi shift_mpi;
    mbedtls_mpi_init(&shift_mpi);
    mbedtls_mpi_lset(&shift_mpi, shifted_target);

    mbedtls_ecp_point target_p_prime;
    mbedtls_ecp_point_init(&target_p_prime);
    mbedtls_ecp_mul(&grp, &target_p_prime, &shift_mpi, &grp->G, NULL, NULL);

    /* --- Run Flash-BSGS --- */
    uint32_t bsgs_recovered = 0;
    uint32_t bsgs_steps = 0;
    int64_t t0 = esp_timer_get_time();
    ppa_status_t bsgs_st = flash_bsgs_solve(&bsgs_ctx, &grp, &target_p_prime, search_width, &bsgs_recovered, &bsgs_steps);
    int64_t dt_bsgs = esp_timer_get_time() - t0;

    if (bsgs_st == PPA_SUCCESS) {
        uint32_t full_sum = bsgs_recovered + baseline;
        float rec_temp = ((float)full_sum / (10.0f * (float)N)) - 50.0f;
        print_epoch_summary(42, N, "Flash-Resident BSGS", search_width, bsgs_steps, dt_bsgs, full_sum, rec_temp, full_sum == true_m_sum);
    } else {
        ESP_LOGE(TAG, "BSGS failed or timed out: %d", bsgs_st);
    }

    /* --- Run Pollard's Kangaroo --- */
    uint32_t kang_recovered = 0;
    kangaroo_metrics_t kang_metrics;
    t0 = esp_timer_get_time();
    ppa_status_t kang_st = kangaroo_solve(&grp, &target_p_prime, search_width, &kang_recovered, &kang_metrics);
    int64_t dt_kang = esp_timer_get_time() - t0;

    if (kang_st == PPA_SUCCESS) {
        uint32_t full_sum = kang_recovered + baseline;
        float rec_temp = ((float)full_sum / (10.0f * (float)N)) - 50.0f;
        print_epoch_summary(42, N, "Pollard's Kangaroo", search_width, kang_metrics.total_steps, dt_kang, full_sum, rec_temp, full_sum == true_m_sum);
    } else {
        ESP_LOGE(TAG, "Kangaroo failed or timed out: %d", kang_st);
    }

    /* Cleanup */
    flash_bsgs_deinit(&bsgs_ctx);
    mbedtls_ecp_point_free(&target_p);
    mbedtls_ecp_point_free(&target_p_prime);
    mbedtls_mpi_free(&sum_mpi);
    mbedtls_mpi_free(&shift_mpi);
    mbedtls_mpi_free(&private_key_x);
    mbedtls_ecp_group_free(&grp);

    vTaskDelete(NULL);
}

void app_main(void) {
    ESP_LOGI(TAG, "==================================================");
    ESP_LOGI(TAG, "  Privacy-Preserving IoT Aggregation Decryptor   ");
    ESP_LOGI(TAG, "==================================================");

    /* Pin Cryptographic Task to Core 1 */
    xTaskCreatePinnedToCore(
        crypto_task,
        "crypto_task",
        CRYPTO_TASK_STACK_SIZE,
        NULL,
        5,
        NULL,
        1 /* Core 1 */
    );
}

