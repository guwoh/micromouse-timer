import pytest
from PyQt6 import QtTest
from ui.theme import STATES, MUTED, SURFACE, CLOCK, CLOCK_TEXT, CLOCK_VALUE


def contrast(foreground, background):
    def lum(color):
        rgb = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
        rgb = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
        return sum(v * w for v, w in zip(rgb, (.2126, .7152, .0722)))
    low, high = sorted((lum(foreground), lum(background)))
    return (high + .05) / (low + .05)


def test_semantic_text_contrast():
    for bg, fg in STATES.values():
        assert contrast(fg, bg) >= 4.5
    for fg, bg in ((MUTED, SURFACE), (CLOCK_TEXT, CLOCK), (CLOCK_VALUE, CLOCK)):
        assert contrast(fg, bg) >= 4.5


@pytest.mark.parametrize("size", [(760,480), (1024,640), (1440,900), (1920,1080)])
def test_new_timing_hierarchy_fits(window, size):
    window.resize(*size)
    QtTest.QTest.qWait(80)
    p = window.status_panel
    assert p.elapsed_box.y() < p.remaining_box.y()
    assert p.elapsed_label.font().pixelSize() > p.countdown_label.font().pixelSize()
    widgets = (p.elapsed_box, p.remaining_box, p.best_label, p.run_count_label,
               window.control_panel.arm_btn, window.control_panel.next_run_btn,
               window.control_panel.reset_btn)
    for widget in widgets:
        assert p.rect().contains(widget.geometry())
    for i, first in enumerate(widgets):
        for second in widgets[i+1:]:
            assert not first.geometry().intersects(second.geometry())
    assert window.video_panel.preview.geometry().bottom() < window.video_panel.health.geometry().top()


def test_team_and_camera_status_labels(window):
    window.active_team.set_team("Team Phoenix")
    assert window.active_team.avatar.text() == "TP"
    window.header.set_connection(False, connecting=True)
    assert "Connecting" in window.header.connection.text()
    window.video_panel.set_health(True, False, "Camera moved")
    assert "CHECK VISION" in window.video_panel.health.text()
    window.video_panel.set_health(True, True, "Ready")
    assert "VISION READY" in window.video_panel.health.text()
