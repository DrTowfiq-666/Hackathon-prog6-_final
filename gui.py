import sys
from collections import deque

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPen, QFont, QPainter
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QMessageBox,
)

from provider_base import VitalSignsProvider, VitalSignsData
from provider_mock import MockProvider
from provider_i2c import I2CProvider


# Patient monitor UI prototype – Lifeliners


class WaveformWidget(QWidget):
    """
    Scrolling waveform; call add_sample(value) with values in [-1, 1].
    """
    def __init__(self, line_color: QColor, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(80)
        self.setAutoFillBackground(False)

        self.line_color = line_color
        self.bg_color = QColor(0, 0, 0)
        self.samples = deque(maxlen=400)

    def add_sample(self, value: float):
        self.samples.append(value)
        self.update()

    def add_samples(self, values):
        for v in values:
            self.samples.append(v)
        self.update()

    def clear(self):
        self.samples.clear()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.bg_color)

        if len(self.samples) < 2:
            return

        w = self.width()
        h = self.height()
        n = len(self.samples)
        dx = w / (n - 1)

        pen = QPen(self.line_color, 2)
        painter.setPen(pen)

        x_prev = 0
        y_prev = self._value_to_y(self.samples[0], h)
        for i, value in enumerate(list(self.samples)[1:], start=1):
            x = i * dx
            y = self._value_to_y(value, h)
            painter.drawLine(int(x_prev), int(y_prev), int(x), int(y))
            x_prev, y_prev = x, y

    @staticmethod
    def _value_to_y(value: float, height: int) -> float:
        return height / 2 - value * (height / 2 - 4)


class PatientMonitorWindow(QMainWindow):
    def __init__(self, provider: VitalSignsProvider):
        super().__init__()
        self.provider = provider

        self.setWindowTitle("Patient Monitor Simulation")
        self.setMinimumSize(1280, 720)
        self.setStyleSheet("background-color: black;")

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        title_bar = QHBoxLayout()
        title_label = QLabel("Patient Monitor Emulator")
        title_label.setStyleSheet(
            "color: white; font-size: 14px; font-weight: bold;"
        )

        user_label = QLabel("logged in as: student")
        user_label.setStyleSheet("color: white; font-size: 12px;")

        title_bar.addWidget(title_label)
        title_bar.addStretch(1)
        title_bar.addWidget(user_label)

        main_layout.addLayout(title_bar)

        self.ecg_wave = WaveformWidget(QColor(0, 255, 0))
        self.hr_panel = self._make_big_label_panel("HR", "--", QColor(0, 255, 0))
        self.ecg_status = self._make_status_label()

        ecg_row = QHBoxLayout()
        ecg_row.addWidget(self.ecg_wave, stretch=5)

        ecg_right = QVBoxLayout()
        ecg_right.addWidget(self.hr_panel, alignment=Qt.AlignmentFlag.AlignRight)
        ecg_right.addWidget(self.ecg_status, alignment=Qt.AlignmentFlag.AlignRight)
        ecg_row.addLayout(ecg_right, stretch=1)

        main_layout.addLayout(ecg_row)

        self.spo2_wave = WaveformWidget(QColor(255, 0, 255))
        self.spo2_panel = self._make_big_label_panel("SpO₂", "--", QColor(255, 0, 255))
        self.pulse_label = self._make_small_side_label("Pulse", "--", QColor(255, 0, 0))
        self.spo2_status = self._make_status_label()

        spo2_right = QVBoxLayout()
        spo2_right.addWidget(self.spo2_panel)
        spo2_right.addWidget(self.pulse_label, alignment=Qt.AlignmentFlag.AlignRight)
        spo2_right.addWidget(self.spo2_status, alignment=Qt.AlignmentFlag.AlignRight)

        spo2_row = QHBoxLayout()
        spo2_row.addWidget(self.spo2_wave, stretch=5)
        spo2_row.addLayout(spo2_right, stretch=1)
        main_layout.addLayout(spo2_row)

        self.resp_wave = WaveformWidget(QColor(255, 255, 255))
        self.resp_panel = self._make_big_label_panel("Resp", "--", QColor(255, 255, 255))
        self.resp_status = self._make_status_label()

        resp_row = QHBoxLayout()
        resp_row.addWidget(self.resp_wave, stretch=5)

        resp_right = QVBoxLayout()
        resp_right.addWidget(self.resp_panel, alignment=Qt.AlignmentFlag.AlignRight)
        resp_right.addWidget(self.resp_status, alignment=Qt.AlignmentFlag.AlignRight)
        resp_row.addLayout(resp_right, stretch=1)

        main_layout.addLayout(resp_row)

        vitals_row = QHBoxLayout()
        main_layout.addLayout(vitals_row)

        vitals_row.addStretch(5)

        self.nibp_label = self._make_small_side_label("NIBP", "--", QColor(255, 0, 0))
        self.temp_label = self._make_small_side_label("Temp", "--", QColor(0, 255, 0))
        self.nibp_status = self._make_status_label()
        self.temp_status = self._make_status_label()

        right_vitals = QVBoxLayout()
        right_vitals.addWidget(self.nibp_label)
        right_vitals.addWidget(self.nibp_status, alignment=Qt.AlignmentFlag.AlignRight)
        right_vitals.addSpacing(6)
        right_vitals.addWidget(self.temp_label)
        right_vitals.addWidget(self.temp_status, alignment=Qt.AlignmentFlag.AlignRight)
        vitals_row.addLayout(right_vitals, stretch=1)

        lifeliners_label = QLabel("LIFELINERS")
        lifeliners_label.setStyleSheet(
            "color: white; font-size: 18px; font-weight: bold; letter-spacing: 2px;"
        )
        lifeliners_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        main_layout.addWidget(lifeliners_label)

        button_row = QHBoxLayout()
        button_row.setSpacing(6)

        def make_btn(text, bg, fg="black"):
            btn = QPushButton(text)
            btn.setMinimumHeight(40)
            btn.setStyleSheet(
                f"background-color: {bg}; color: {fg}; "
                "font-size: 14px; font-weight: bold;"
            )
            btn.clicked.connect(lambda checked, name=text: self.on_button_clicked(name))
            return btn

        buttons = [
            make_btn("SILENCE", "#FFCC33"),
            make_btn("PAUSE",   "#666666", "white"),
            make_btn("NIBP",    "#444444", "white"),
            make_btn("DEFIB",   "#444444", "white"),
            make_btn("IMAGING", "#444444", "white"),
            make_btn("LAB",     "#444444", "white"),
            make_btn("START TIMER", "#444444", "white"),
            make_btn("STANDBY", "#555577", "white"),
            make_btn("EXIT",    "#3366CC", "white"),
        ]
        for b in buttons:
            button_row.addWidget(b)

        main_layout.addLayout(button_row)

        self.timer = QTimer(self)
        self.timer.setInterval(40)  # 25 Hz UI refresh; provider may return multiple samples
        self.timer.timeout.connect(self.update_from_provider)
        self.timer.start()

        self.showMaximized()

    def _make_status_label(self) -> QLabel:
        lbl = QLabel("")
        lbl.setStyleSheet("color: #AAAAAA; font-size: 12px;")
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return lbl

    def _make_big_label_panel(self, title: str, value: str, color: QColor) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(f"color: {color.name()}; font-size: 14px;")
        value_lbl = QLabel(value)
        value_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        font = QFont("Arial", 40, QFont.Weight.Bold)
        value_lbl.setFont(font)
        value_lbl.setStyleSheet(f"color: {color.name()};")

        container.value_lbl = value_lbl
        layout.addWidget(title_lbl, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addWidget(value_lbl, alignment=Qt.AlignmentFlag.AlignRight)

        return container

    def _make_small_side_label(self, title: str, value: str, color: QColor) -> QLabel:
        lbl = QLabel(f"{title}  {value}")
        lbl.setStyleSheet(
            f"color: {color.name()}; font-size: 18px; font-weight: bold;"
        )
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return lbl

    def _set_lead_status(self, label: QLabel, attached: bool):
        label.setText("" if attached else "LEAD OFF")

    def update_from_provider(self):
        data = self.provider.read()
        self.apply_vitals(data)

    def apply_vitals(self, data: VitalSignsData):
        # ECG
        self._set_lead_status(self.ecg_status, data.ecg_attached)
        if data.ecg_attached and data.ecg_samples:
            self.ecg_wave.add_samples(data.ecg_samples)
            self.hr_panel.value_lbl.setText(str(data.heart_rate) if data.heart_rate is not None else "--")
        else:
            self.ecg_wave.clear()
            self.hr_panel.value_lbl.setText("--")

        # SpO2 waveform + value
        self._set_lead_status(self.spo2_status, data.spo2_attached)
        if data.spo2_attached and data.spo2_wave_samples:
            self.spo2_wave.add_samples(data.spo2_wave_samples)
            self.spo2_panel.value_lbl.setText(str(data.spo2) if data.spo2 is not None else "--")
            self.pulse_label.setText(f"Pulse  {data.pulse if data.pulse is not None else '--'}")
        else:
            self.spo2_wave.clear()
            self.spo2_panel.value_lbl.setText("--")
            self.pulse_label.setText("Pulse  --")

        # Resp
        self._set_lead_status(self.resp_status, data.resp_attached)
        if data.resp_attached and data.resp_samples:
            self.resp_wave.add_samples(data.resp_samples)
            self.resp_panel.value_lbl.setText(str(data.resp_rate) if data.resp_rate is not None else "--")
        else:
            self.resp_wave.clear()
            self.resp_panel.value_lbl.setText("--")

        # NIBP + Temp (text-only right now)
        self._set_lead_status(self.nibp_status, data.nibp_attached)
        self._set_lead_status(self.temp_status, data.temp_attached)

        self.nibp_label.setText(f"NIBP  {data.nibp_text if (data.nibp_attached and data.nibp_text) else '--'}")
        self.temp_label.setText(
            f"Temp  {data.temperature_c:.1f}" if (data.temp_attached and data.temperature_c is not None) else "Temp  --"
        )

    def on_button_clicked(self, name: str):
        if name == "EXIT":
            self.close()
            return

        QMessageBox.information(
            self,
            "Button pressed",
            f"{name} button was pressed.\n\n"
            "In this prototype it just shows this message.\n"
            "In the final version, this is where we'll add the real behaviour.",
        )


def main():
    # Choose provider:
    # - default: mock
    # - run with i2c: python gui.py --provider i2c
    provider_name = "mock"
    if "--provider" in sys.argv:
        i = sys.argv.index("--provider")
        if i + 1 < len(sys.argv):
            provider_name = sys.argv[i + 1].strip().lower()

    if provider_name == "i2c":
        provider = I2CProvider()
    else:
        # lead_drop_every_s=8 makes it toggle LEAD OFF every 8s (good test)
        provider = MockProvider(lead_drop_every_s=8)

    app = QApplication(sys.argv)
    win = PatientMonitorWindow(provider=provider)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

