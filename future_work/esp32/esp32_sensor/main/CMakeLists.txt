idf_component_register(
    SRCS
        "main.c"
        "dht22.c"
        "../../common/src/zt_mac.c"
    INCLUDE_DIRS
        "."
        "../../common/include"
    REQUIRES
        mbedtls
        driver
        esp_timer
        esp_hw_support
)

