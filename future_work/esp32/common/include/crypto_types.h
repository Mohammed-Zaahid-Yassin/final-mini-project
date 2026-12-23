/*
 * Common Cryptographic Structures & Protocol Definitions for ESP32
 * Benchmarking Bounded ECDLP Recovery for Privacy-Preserving IoT Aggregation
 */

#ifndef CRYPTO_TYPES_H
#define CRYPTO_TYPES_H

#include <stdint.h>
#include <stdbool.h>

#define POINT_SEC1_LEN          65
#define HMAC_DIGEST_LEN         32
#define MAX_SENSORS_SUPPORTED   2432 /* 208 fixed bytes + ceil(2432/8) = 512 bytes (excl. MQTT header) */
#define MIN_QUORUM_DEFAULT      5

/*
 * Memory-Mapped BSGS Table Entry
 * Pack into exactly 12 bytes: 8-byte fingerprint + 4-byte scalar index
 */
typedef struct __attribute__((packed)) {
    uint64_t fingerprint; /* Truncated SHA-256 of Affine X (little-endian) */
    uint32_t scalar_idx;  /* Scalar integer index j (little-endian)        */
} bsgs_entry_t;

_Static_assert(sizeof(bsgs_entry_t) == 12, "bsgs_entry_t size must be exactly 12 bytes");

/*
 * Memory-Bounded Pollard's Kangaroo Distinguished Point Record
 * Aligned to 4-byte boundary, exactly 16 bytes per entry
 */
typedef struct __attribute__((aligned(4))) {
    uint8_t  fingerprint[8]; /* Truncated SHA-256 of Affine X */
    uint32_t distance;       /* Accumulated walk distance      */
    uint8_t  walk_type;      /* 0 = Tame, 1 = Wild             */
    uint8_t  padding[3];     /* Explicit struct padding        */
} dp_record_t;

_Static_assert(sizeof(dp_record_t) == 16, "dp_record_t size must be exactly 16 bytes");

/*
 * Decrypt-Each RAM Lookup Table Record (~14 KB for 1,201 entries)
 */
typedef struct __attribute__((packed)) {
    uint64_t fingerprint; /* 8-byte fingerprint of M * G */
    uint32_t encoded_m;   /* Encoded message scalar M     */
} decrypt_each_entry_t;

_Static_assert(sizeof(decrypt_each_entry_t) == 12, "decrypt_each_entry_t must be 12 bytes");

/*
 * Machine-Readable Error Codes
 */
typedef enum {
    PPA_SUCCESS               = 0,
    PPA_ERR_ZT_AUTH_FAIL      = -1,
    PPA_ERR_N_OUT_OF_BOUNDS   = -2,
    PPA_ERR_EPOCH_REPLAY      = -3,
    PPA_ERR_HOP1_AUTH_FAIL    = -4,
    PPA_ERR_HOP2_AUTH_FAIL    = -5,
    PPA_ERR_DLP_TIMEOUT       = -6,
    PPA_ERR_POINT_INVALID     = -7,
    PPA_ERR_FLASH_MMAP_FAIL   = -8,
} ppa_status_t;

#endif /* CRYPTO_TYPES_H */

