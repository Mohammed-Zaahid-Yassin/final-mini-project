"""
Unit tests for configurable domain mapping and 2D capacity boundaries.
"""

import pytest
from src.domain_mapping import (
    DomainSpec, ConfigurableDomainMapper,
    PRESET_TEMPERATURE, PRESET_4BIT, PRESET_8BIT, PRESET_16BIT_UNSIGNED, PRESET_16BIT_SIGNED_IMU
)


def test_temperature_preset_matches_original_encoding():
    """Verify PRESET_TEMPERATURE produces exact same output as src.encoding."""
    mapper = ConfigurableDomainMapper(PRESET_TEMPERATURE)
    assert mapper.spec.domain_size == 1201
    assert mapper.spec.bit_width == 11
    assert mapper.encode(-40.0) == 100
    assert mapper.encode(0.0) == 500
    assert mapper.encode(23.5) == 735
    assert mapper.encode(80.0) == 1300
    assert mapper.decode_single(735) == 23.5
    assert mapper.get_search_width(1) == 1201
    assert mapper.get_search_width(10) == 12001


def test_4bit_domain_mapping():
    """Verify 4-bit domain (D=16)."""
    mapper = ConfigurableDomainMapper(PRESET_4BIT)
    assert mapper.spec.domain_size == 16
    assert mapper.spec.bit_width == 4
    assert mapper.encode(0) == 0
    assert mapper.encode(15) == 15
    assert mapper.get_search_width(1) == 16
    assert mapper.get_search_width(5) == 5 * 15 + 1  # 76


def test_16bit_signed_imu_mapping():
    """Verify signed IMU range [-32768, 32767] shifts to non-negative [0, 65535]."""
    mapper = ConfigurableDomainMapper(PRESET_16BIT_SIGNED_IMU)
    assert mapper.spec.domain_size == 65536
    assert mapper.spec.bit_width == 16
    assert mapper.encode(-32768) == 0
    assert mapper.encode(0) == 32768
    assert mapper.encode(32767) == 65535
    assert mapper.decode_single(0) == -32768
    assert mapper.decode_single(32768) == 0
    assert mapper.decode_single(65535) == 32767


def test_domain_out_of_bounds_rejection():
    """Verify values outside defined domain are strictly rejected."""
    mapper = ConfigurableDomainMapper(PRESET_8BIT)
    with pytest.raises(ValueError):
        mapper.encode(-1)
    with pytest.raises(ValueError):
        mapper.encode(256)

