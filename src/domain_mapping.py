"""
Configurable Domain Mapping Layer for Bounded Plaintext Cryptography.
Enables experimentation with arbitrary plaintext data ranges while strictly
preserving P-256 Lifted ElGamal mathematical correctness and C99 rounding parity.
"""

import math
from dataclasses import dataclass
from typing import Tuple, Union, Optional
from src.encoding import round_away_from_zero
from src.config import TEMP_MIN, TEMP_MAX, OFFSET, SCALE, M_MIN, M_MAX


@dataclass(frozen=True)
class DomainSpec:
    """
    Specification for a sensor plaintext data domain.
    
    Attributes:
        name: Human-readable identifier.
        val_min: Minimum physical/application plaintext value.
        val_max: Maximum physical/application plaintext value.
        scale: Scaling multiplier before integer rounding (1.0 for integer domains).
        offset: Offset added to value before scaling to ensure non-negative integers.
        is_fixed_point: True if fractional values are supported via scaling.
        description: Academic context / application sensor type.
    """
    name: str
    val_min: float
    val_max: float
    scale: float = 1.0
    offset: float = 0.0
    is_fixed_point: bool = False
    description: str = ""

    @property
    def domain_size(self) -> int:
        """Total number of discrete possible encoded integer values D."""
        m_low = round_away_from_zero((self.val_min + self.offset) * self.scale)
        m_high = round_away_from_zero((self.val_max + self.offset) * self.scale)
        return m_high - m_low + 1

    @property
    def bit_width(self) -> int:
        """Bits required to represent an individual plaintext: ceil(log2(D))."""
        d = self.domain_size
        return max(1, math.ceil(math.log2(max(1, d))))

    @property
    def encoded_range(self) -> Tuple[int, int]:
        """Range of single-sensor encoded integer scalars [M_min, M_max]."""
        m_low = round_away_from_zero((self.val_min + self.offset) * self.scale)
        m_high = round_away_from_zero((self.val_max + self.offset) * self.scale)
        return (m_low, m_high)


# Standard Reference Domain Presets
PRESET_TEMPERATURE = DomainSpec(
    name="Temperature (Reference)",
    val_min=TEMP_MIN,   # -40.0°C
    val_max=TEMP_MAX,   # +80.0°C
    scale=SCALE,        # 10.0
    offset=OFFSET,      # 50.0
    is_fixed_point=True,
    description="Standard research scenario: tenths-of-a-degree Celsius (D=1,201, M in [100, 1300])"
)

PRESET_4BIT = DomainSpec(
    name="4-Bit Unsigned Integer",
    val_min=0.0,
    val_max=15.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="Micro domain: 4-bit status / state flags (D=16, M in [0, 15])"
)

PRESET_8BIT = DomainSpec(
    name="8-Bit Unsigned Integer",
    val_min=0.0,
    val_max=255.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="Byte domain: 8-bit sensor telemetry / light level (D=256, M in [0, 255])"
)

PRESET_10BIT = DomainSpec(
    name="10-Bit ADC Channel",
    val_min=0.0,
    val_max=1023.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="Standard microcontroller ADC (D=1,024, M in [0, 1023])"
)

PRESET_12BIT = DomainSpec(
    name="12-Bit ESP32 SAR ADC",
    val_min=0.0,
    val_max=4095.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="ESP32 internal 12-bit analog input (D=4,096, M in [0, 4095])"
)

PRESET_16BIT_UNSIGNED = DomainSpec(
    name="16-Bit Unsigned Integer",
    val_min=0.0,
    val_max=65535.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="Word domain: 16-bit industrial counter / pulse rate (D=65,536, M in [0, 65535])"
)

PRESET_16BIT_SIGNED_IMU = DomainSpec(
    name="16-Bit Signed Accelerometer Axis",
    val_min=-32768.0,
    val_max=32767.0,
    scale=1.0,
    offset=32768.0,
    is_fixed_point=False,
    description="MPU-6050 single-axis raw reading shifted non-negative (D=65,536, M in [0, 65535])"
)

PRESET_20BIT = DomainSpec(
    name="20-Bit Precision Sensor",
    val_min=0.0,
    val_max=1000000.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="High-precision pressure / flow rate meter (D=1,000,001, ~20 bits)"
)

PRESET_24BIT_ADC = DomainSpec(
    name="24-Bit Precision ADC (ADS1220)",
    val_min=0.0,
    val_max=16777215.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="High-resolution laboratory load cell / weigh scale (D=16,777,216, 24 bits)"
)

PRESET_32BIT = DomainSpec(
    name="32-Bit Standard Integer",
    val_min=0.0,
    val_max=4294967295.0,
    scale=1.0,
    offset=0.0,
    is_fixed_point=False,
    description="Standard uint32: crypto timestamp / cumulative energy (D=4.29×10^9, 32 bits)"
)


class ConfigurableDomainMapper:
    """
    Handles encoding, interval shifting, and decoding for an arbitrary domain.
    """
    def __init__(self, spec: DomainSpec):
        self.spec = spec
        self.m_min, self.m_max = self.spec.encoded_range
        self.d = self.spec.domain_size

    def encode(self, val: Union[float, int]) -> int:
        """Encodes physical value to integer scalar M."""
        if not isinstance(val, (int, float)):
            raise TypeError(f"Value must be numeric, got {type(val).__name__}")
        if val < self.spec.val_min or val > self.spec.val_max:
            raise ValueError(
                f"Value {val} outside valid domain [{self.spec.val_min}, {self.spec.val_max}]"
            )
        scaled = (float(val) + self.spec.offset) * self.spec.scale
        return round_away_from_zero(scaled)

    def decode_single(self, m: int) -> float:
        """Decodes single encoded scalar back to physical value."""
        if not (self.m_min <= m <= self.m_max):
            raise ValueError(f"Scalar {m} outside single-sensor range [{self.m_min}, {self.m_max}]")
        val = (float(m) / self.spec.scale) - self.spec.offset
        return round(val, 1) if self.spec.is_fixed_point else val

    def get_search_width(self, n_sensors: int) -> int:
        """
        Calculates aggregate ECDLP search width W for N participating sensors.
        
        W = N * (D - 1) + 1
        """
        if n_sensors < 1:
            raise ValueError(f"Sensor count must be >= 1, got {n_sensors}")
        return n_sensors * (self.d - 1) + 1

    def get_aggregate_range(self, n_sensors: int) -> Tuple[int, int]:
        """Returns [M_sum_min, M_sum_max]."""
        return (self.m_min * n_sensors, self.m_max * n_sensors)

    def get_interval_shift(self, n_sensors: int) -> int:
        """
        Returns scalar base shift K_base = N * M_min so shifted scalar:
        k = M_sum - K_base in [0, W - 1]
        """
        return self.m_min * n_sensors

    def decode_aggregate_sum(self, m_sum: int, n_sensors: int) -> float:
        """Decodes aggregate sum back to sum of physical values."""
        min_sum = self.m_min * n_sensors
        max_sum = self.m_max * n_sensors
        if not (min_sum <= m_sum <= max_sum):
            raise ValueError(f"Sum {m_sum} outside allowable range [{min_sum}, {max_sum}] for N={n_sensors}")
        val_sum = (float(m_sum) - (self.spec.offset * self.spec.scale * n_sensors)) / self.spec.scale
        return round(val_sum, 1) if self.spec.is_fixed_point else val_sum

