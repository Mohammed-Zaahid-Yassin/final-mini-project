/*
 * ESP32 Sensor Node Firmware Main Entry Point
 * Reads physical DHT22 telemetry, encodes via lroundf(),
 * encrypts with Lifted ElGamal P-256, and signs Hop-1 packet.
 */

#include <stdio.h>
#include <string.h>
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_timer.h"

#include "crypto_types.h"
#include "dht22.h"
#include "zt_mac.h"
#include "mbedtls/ecp.h"
#include "mbedtls/entropy.h"
#include "mbedtls/ctr_drbg.h"

static const char *TAG = "SENSOR_NODE";

#define SENSOR_ID_DEMO 1
#define SENSOR_GPIO    DHT22_DEFAULT_PIN

static void sensor_telemetry_loop(void *pvParameters) {
    ESP_LOGI(TAG, "Initializing Sensor Node #%d on GPIO %d...", SENSOR_ID_DEMO, SENSOR_GPIO);
    dht22_init(SENSOR_GPIO);

    /* Initialize Mbed TLS RNG */
    mbedtls_entropy_context entropy;
    mbedtls_ctr_drbg_context ctr_drbg;
    mbedtls_entropy_init(&entropy);
    mbedtls_ctr_drbg_init(&ctr_drbg);
    mbedtls_ctr_drbg_seed(&ctr_drbg, mbedtls_entropy_func, &entropy, (const uint8_t *)"SENSOR_SEED", 11);

    /* Initialize P-256 curve */
    mbedtls_ecp_group grp;
    mbedtls_ecp_group_init(&grp);
    mbedtls_ecp_group_load(&grp, MBEDTLS_ECP_DP_SECP256R1);

    /* Sensor secret authentication key */
    uint8_t master_key[32];
    memset(master_key, 0xAA, 32);
    uint8_t sensor_key[32];
    zt_derive_sensor_key(master_key, SENSOR_ID_DEMO, sensor_key);

    /* Decryptor public key Y */
    mbedtls_ecp_point pub_key_y;
    mbedtls_ecp_point_init(&pub_key_y);
    mbedtls_mpi x_mpi;
    mbedtls_mpi_init(&x_mpi);
    mbedtls_mpi_read_string(&x_mpi, 16, "1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF");
    mbedtls_ecp_mul(&grp, &pub_key_y, &x_mpi, &grp->G, NULL, NULL);

    uint64_t seq = 0;
    uint64_t epoch = 100;

    while (1) {
        seq++;
        dht22_reading_t r = dht22_read(SENSOR_GPIO);
        if (!r.is_valid) {
            ESP_LOGW(TAG, "Sensor reading invalid, retrying...");
            vTaskDelay(pdMS_TO_TICKS(2000));
            continue;
        }

        /* 1. Fixed-Point Quantization via C99 lroundf() */
        int32_t m_encoded = lroundf((r.temperature + 50.0f) * 10.0f);
        if (m_encoded < 100) m_encoded = 100;
        if (m_encoded > 1300) m_encoded = 1300;

        /* 2. Sample fresh ephemeral scalar r */
        mbedtls_mpi r_mpi;
        mbedtls_mpi_init(&r_mpi);
        mbedtls_ecp_gen_privkey(&grp, &r_mpi, mbedtls_ctr_drbg_random, &ctr_drbg);

        /* 3. Compute C1 = r * G */
        mbedtls_ecp_point c1;
        mbedtls_ecp_point_init(&c1);
        mbedtls_ecp_mul(&grp, &c1, &r_mpi, &grp->G, NULL, NULL);

        /* 4. Compute C2 = M*G + r*Y */
        mbedtls_ecp_point c2;
        mbedtls_ecp_point_init(&c2);
        mbedtls_mpi m_mpi;
        mbedtls_mpi_init(&m_mpi);
        mbedtls_mpi_lset(&m_mpi, m_encoded);

        mbedtls_ecp_muladd(&grp, &c2, &m_mpi, &grp->G, &r_mpi, &pub_key_y);

        /* 5. Layer 1: Zero-Trust participation tag */
        uint8_t zt_tag[32];
        zt_compute_tag(sensor_key, SENSOR_ID_DEMO, epoch, zt_tag);

        ESP_LOGI(TAG, "Epoch %llu: Temp=%.1f C -> M=%d, C1[0]=0x%02X, Seq=%llu",
                 epoch, r.temperature, (int)m_encoded, c1.X.p[0] & 0xFF, seq);

        mbedtls_ecp_point_free(&c1);
        mbedtls_ecp_point_free(&c2);
        mbedtls_mpi_free(&r_mpi);
        mbedtls_mpi_free(&m_mpi);

        vTaskDelay(pdMS_TO_TICKS(5000));
        epoch++;
    }
}

void app_main(void) {
    xTaskCreate(sensor_telemetry_loop, "sensor_task", 8192, NULL, 5, NULL);
}

