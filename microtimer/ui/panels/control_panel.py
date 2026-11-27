from PyQt6 import QtWidgets

from ui.components.dashboard import Card, button, label


class ControlPanel(Card):
    """Session setup; run controls are mounted in the timing card."""
    def __init__(self):
        super().__init__()
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(9)
        layout.addWidget(label("Session setup", title=True))
        form = QtWidgets.QGridLayout()
        form.setHorizontalSpacing(8)
        self.team_name_edit = QtWidgets.QLineEdit()
        self.team_name_edit.setPlaceholderText("Team name")
        self.duration_spin = QtWidgets.QSpinBox()
        self.duration_spin.setRange(1, 180)
        self.duration_spin.setValue(10)
        self.duration_spin.setSuffix(" min")
        team_label = QtWidgets.QLabel("Team")
        team_label.setBuddy(self.team_name_edit)
        self.team_name_edit.setAccessibleName("Team name")
        duration_label = QtWidgets.QLabel("Duration")
        duration_label.setBuddy(self.duration_spin)
        self.duration_spin.setAccessibleName("Session duration in minutes")
        form.addWidget(team_label, 0, 0)
        form.addWidget(self.team_name_edit, 0, 1)
        form.addWidget(duration_label, 1, 0)
        form.addWidget(self.duration_spin, 1, 1)
        layout.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        self.start_session_btn = button("Start Session", "primary")
        self.stop_session_btn = button("Stop Session", "danger")
        row.addWidget(self.start_session_btn)
        row.addWidget(self.stop_session_btn)
        layout.addLayout(row)
        self.settings_btn = button("Sampling / Detection…")
        layout.addWidget(self.settings_btn)
        self.arm_btn = button("Arm", "primary")
        self.reset_btn = button("Reset")
        self.next_run_btn = button("Next Run")
