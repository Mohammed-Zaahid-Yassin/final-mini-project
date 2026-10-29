/*
 * DHT22 Temperature & Humidity Sensor Driver for ESP32
 */

#ifndef DHT22_H
#define DHT22_H

#include <stdbool.h>
#include "driver/gpio.h"

#ifdef __cplusplus
extern "C" {
#endif

#define DHT22_DEFAULT_PIN GPIO_NUM_4

typedef struct {
    float temperature;
    float humidity;
    bool is_valid;
} dht22_reading_t;

/**
 * Initializes DHT22 GPIO pin.
 */
void dht22_init(gpio_num_t pin);

/**
 * Reads physical temperature and humidity from DHT22 with microsecond timing.
 * Enforces [-40.0C, 80.0C] boundary validation.
 */
dht22_reading_t dht22_read(gpio_num_t pin);

#ifdef __cplusplus
}
#endif

#endif /* DHT22_H */

