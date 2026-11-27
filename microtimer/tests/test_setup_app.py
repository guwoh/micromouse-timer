import importlib.util
import subprocess
import shutil
from pathlib import Path, PurePosixPath

import pytest


spec = importlib.util.spec_from_file_location("setup_app", Path(__file__).resolve().parents[2] / "setup_app.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


def test_linux_desktop_entry_quotes_paths(tmp_path):
    root = PurePosixPath("/home/test/Robot Lab")
    entry = setup.linux_entry(root)
    assert f'Exec="{root / ".venv/bin/python"}" -m app.main' in entry
    assert f"Path={root / 'microtimer'}" in entry
    assert "Terminal=false" in entry
    if shutil.which("desktop-file-validate"):
        file = tmp_path / "micromouse-timer.desktop"
        file.write_text(entry, encoding="utf-8")
        subprocess.run(["desktop-file-validate", str(file)], check=True)


def test_windows_shortcut_plan_uses_pythonw_and_shell_folders(monkeypatch):
    monkeypatch.setattr(setup, "WINDOWS", True)
    calls = []
    monkeypatch.setattr(setup, "run", lambda args, **kwargs: calls.append((args, kwargs)))
    setup.install_windows_shortcuts()
    args, kwargs = calls[0]
    assert args[0] == "powershell.exe"
    assert "Programs" in args[-1] and "DesktopDirectory" in args[-1]
    assert "WorkingDirectory" in args[-1]
    assert kwargs["env"]["MICROTIMER_PYTHON"].endswith("pythonw.exe")
    assert kwargs["env"]["MICROTIMER_ICON"].endswith("micromouse.ico")
