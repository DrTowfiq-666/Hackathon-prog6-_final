from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class VitalSignsData:
    # Waveforms: values should be in [-1, 1] for your WaveformWidget
    ecg_samples: List[float] = field(default_factory=list)
    spo2_wave_samples: List[float] = field(default_factory=list)
    resp_samples: List[float] = field(default_factory=list)

    # Numerics
    heart_rate: Optional[int] = None          # bpm
    spo2: Optional[int] = None                # %
    pulse: Optional[int] = None               # bpm
    resp_rate: Optional[int] = None           # breaths/min
    temperature_c: Optional[float] = None     # °C

    # NIBP as display text for now (easy + hackathon-friendly)
    nibp_text: Optional[str] = None           # e.g. "70/50 (56)"

    # Attach / lead flags
    ecg_attached: bool = False
    spo2_attached: bool = False
    resp_attached: bool = False
    temp_attached: bool = False
    nibp_attached: bool = False


class VitalSignsProvider:
    """Interface for providers. GUI calls read() periodically."""
    def read(self) -> VitalSignsData:
        raise NotImplementedError

