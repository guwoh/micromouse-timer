from PyQt6 import QtCore, QtGui, QtWidgets

from ui.components.dashboard import Card, label
from ui.theme import CLOCK, CLOCK_TEXT, CLOCK_VALUE, INK, MUTED, STATES


class StatusPanel(Card):
    """Stable geometry, with the race clock as the dominant visual element."""
    def __init__(self, controls):
        super().__init__()
        self._clock_family = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont).family()
        self.title = label("Timing", self, title=True)
        self.state_label = QtWidgets.QLabel("IDLE", self)
        self.state_label.setAccessibleName("Run state")
        self.state_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.remaining_box, self.countdown_label = self._clock("SESSION LEFT", "00:00", "#edf2f6", MUTED)
        self.elapsed_box, self.elapsed_label = self._clock("CURRENT RUN", "0.000 s", CLOCK, CLOCK_TEXT)
        self.countdown_label.setAccessibleName("Session time remaining")
        self.elapsed_label.setAccessibleName("Current run elapsed time")
        self._state = None
        self.set_state("IDLE")
        self.controls = controls
        for widget in (controls.arm_btn, controls.reset_btn, controls.next_run_btn):
            widget.setParent(self)
        self.best_title = label("BEST TIME", self)
        self.best_label = QtWidgets.QLabel("—", self)
        self.runs_title = label("RUNS", self)
        self.run_count_label = QtWidgets.QLabel("0", self)
        for widget in (self.best_label, self.run_count_label):
            widget.setStyleSheet("font-size: 16px; font-weight: bold;")
            widget.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)

    def set_state(self, state):
        if state == self._state:
            return
        self._state = state
        self.state_label.setText(state)
        background, foreground = STATES.get(state, STATES["IDLE"])
        self.state_label.setStyleSheet(f"background: {background}; color: {foreground}; border-radius: 6px; font-size: 12px; font-weight: bold;")
        self.elapsed_box.value.setStyleSheet(self._clock_style(self._hero_pixels if hasattr(self, "_hero_pixels") else 30, CLOCK_VALUE))

    def _clock_style(self, pixels, color):
        return f"color: {color}; font-family: '{self._clock_family}'; font-size: {pixels}px; font-weight: bold;"

    def _clock(self, title, text, color, caption_color):
        box = QtWidgets.QFrame(self)
        box.setStyleSheet(f"QFrame {{ background: {color}; border-radius: 8px; }}")
        caption = label(title, box)
        caption.setStyleSheet(f"font-size: 12px; color: {caption_color}; font-weight: bold;")
        value = QtWidgets.QLabel(text, box)
        value.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        value.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        value.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Ignored)
        box.caption, box.value = caption, value
        return box, value

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w, h, m, gap = self.width(), self.height(), 14, 8
        inner = w - 2 * m
        self.title.setGeometry(m, 9, w - 140, 28)
        self.state_label.setGeometry(w - m - 106, 9, 106, 28)
        controls_height = 40 if h < 380 else 46
        metrics_height = 60
        hero_y = 44
        hero_height = max(78, h - hero_y - metrics_height - 2 * controls_height - 3 * gap - m)
        self.elapsed_box.setGeometry(m, hero_y, inner, hero_height)
        self.elapsed_box.caption.setGeometry(14, 9, inner - 28, 18)
        self.elapsed_box.value.setGeometry(14, 28, inner - 28, hero_height - 32)
        self._hero_pixels = max(24, min(hero_height - 38, (inner - 28) // 7))
        self.elapsed_label.setStyleSheet(self._clock_style(self._hero_pixels, CLOCK_VALUE))
        y = hero_y + hero_height + gap
        left = int(inner * .43)
        self.remaining_box.setGeometry(m, y, left, metrics_height)
        self.remaining_box.caption.setGeometry(8, 5, left - 16, 18)
        self.remaining_box.value.setGeometry(8, 23, left - 16, 32)
        self.countdown_label.setStyleSheet(self._clock_style(max(16, min(23, (left - 16) // 4)), INK))
        right_x = m + left + gap
        runs_width = 46
        best_width = max(60, inner - left - 2 * gap - runs_width)
        self.best_title.setGeometry(right_x, y + 5, best_width, 18)
        self.best_label.setGeometry(right_x, y + 23, best_width, 30)
        self.runs_title.setGeometry(w - m - runs_width, y + 5, runs_width, 18)
        self.run_count_label.setGeometry(w - m - runs_width, y + 23, runs_width, 30)
        y += metrics_height + gap
        half = (inner - gap) // 2
        self.controls.arm_btn.setGeometry(m, y, half, controls_height)
        self.controls.next_run_btn.setGeometry(m + half + gap, y, inner - half - gap, controls_height)
        self.controls.reset_btn.setGeometry(m, y + controls_height + gap, inner, controls_height)
