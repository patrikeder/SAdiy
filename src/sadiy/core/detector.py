"""Log detector model (AD8318 class): Vout = slope * (Pin - intercept).

A digital detector (the AD9226 and the PL's IF path) delivers dBm itself and has no slope: it only uses the range
fields (`floor_dbm`, `max_dbm`, `target_dbm`), see `Detector.from_level_config`."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Detector:
    slope_v_per_db: float = -0.0245
    intercept_dbm: float = 20.0
    divider_ratio: float = 1.0   # Vadc / Vdet when a divider sits between detector and ADC
    floor_dbm: float = -65.0     # at or below this the output has flattened: a reading is only an upper bound
    max_dbm: float = -1.0        # at or above this the detector is in overload: the reading is not trusted
    target_dbm: float = -15.0    # auto-ranging moves the attenuator until the sweep peak sits at this level

    @classmethod
    def from_config(cls, section: dict) -> "Detector":
        return cls(
            slope_v_per_db=section["slope_v_per_db"],
            intercept_dbm=section["intercept_dbm"],
            divider_ratio=section.get("divider_ratio", 1.0),
            floor_dbm=section.get("floor_dbm", -65.0),
            max_dbm=section.get("max_dbm", -1.0),
            target_dbm=section.get("target_dbm", -15.0),
        )

    @classmethod
    def from_level_config(cls, section: dict) -> "Detector":
        """Range of a detector that delivers dBm (config section `[ad9226]`); slope and intercept stay unused
        by the sweep and keep their defaults (the virtual spectrum converts there and back with them)."""
        return cls(floor_dbm=float(section["floor_dbm"]), max_dbm=float(section["max_dbm"]),
                   target_dbm=float(section["target_dbm"]))

    def dbm_from_volts(self, v_det: float) -> float:
        return self.intercept_dbm + v_det / self.slope_v_per_db

    def volts_from_dbm(self, p_dbm: float) -> float:
        return self.slope_v_per_db * (p_dbm - self.intercept_dbm)

    def dbm_from_adc_volts(self, v_adc: float) -> float:
        return self.dbm_from_volts(v_adc / self.divider_ratio)
