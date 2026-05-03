from __future__ import annotations

import math
import time
from typing import Optional

from provider_base import VitalSignsData, VitalSignsProvider


class MockProvider(VitalSignsProvider):
    """
    Generates fake but monitor-like waveforms + numbers.
    Includes optional lead-drop simulation to test 'LEAD OFF' behavior.
    """

    def __init__(self, lead_drop_every_s: Optional[float] = 0.0):
        self.phase = 0.0
        self.breath_phase = 0.0
        self.start_time = time.time()
        self.lead_drop_every_s = float(lead_drop_every_s or 0.0)

    def _attached_state(self) -> bool:
        # If lead_drop_every_s == 0 -> always attached
        if self.lead_drop_every_s <= 0:
            return True

        # Toggle attached/unattached every lead_drop_every_s seconds
        t = time.time() - self.start_time
        period = self.lead_drop_every_s
        block = int(t // period)
        return (block % 2) == 0  # attached, then off, then attached...

    def read(self) -> VitalSignsData:
        self.phase += 0.15
        self.breath_phase += 0.03

        ecg_value = math.sin(self.phase) ** 3
        spo2_wave = 0.6 * math.sin(self.phase) + 0.2 * math.sin(3 * self.phase)
        resp_value = math.sin(self.breath_phase)

        hr = 130 + int(5 * math.sin(self.phase / 10.0))
        spo2 = 98 + int(1 * math.sin(self.phase / 15.0))
        resp = 35 + int(2 * math.sin(self.breath_phase / 5.0))
        temp = 36.8 + 0.1 * math.sin(self.breath_phase / 8.0)

        attached = self._attached_state()

        data = VitalSignsData()

        # Waveforms (single-sample per tick; GUI calls at ~25Hz)
        data.ecg_samples = [ecg_value]
        data.spo2_wave_samples = [spo2_wave]
        data.resp_samples = [resp_value]

        # Numerics
        data.heart_rate = hr
        data.spo2 = spo2
        data.pulse = hr
        data.resp_rate = resp
        data.temperature_c = temp
        data.nibp_text = "70/50 (56)"

        # Attach flags (tomorrow these come from hardware lead detect)
        data.ecg_attached = attached
        data.spo2_attached = attached
        data.resp_attached = attached
        data.temp_attached = attached
        data.nibp_attached = attached

        return data

