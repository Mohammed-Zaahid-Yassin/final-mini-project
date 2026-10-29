idf_component_register(
    SRCS
        "main.c"
        "flash_bsgs.c"
        "kangaroo.c"
        "decrypt_each.c"
        "../../common/src/zt_mac.c"
    INCLUDE_DIRS
        "."
        "../../common/include"
    REQUIRES
        mbedtls
        spi_flash
        esp_partition
        esp_timer
        esp_hw_support
)

