"""Install the source checkout into a local venv and register OS shortcuts."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
APP = ROOT / "microtimer"
VENV = ROOT / ".venv"
NAME = "Micromouse Timer"
DESKTOP_ID = "micromouse-timer"
WINDOWS = sys.platform == "win32"


def interpreter(venv=VENV, gui=False):
    if WINDOWS:
        return venv / "Scripts" / ("pythonw.exe" if gui else "python.exe")
    return venv / "bin" / "python"


def run(args, **kwargs):
    subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def desktop_value(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")


def desktop_exec_arg(value):
    value = str(value).replace("%", "%%")
    value = "".join("\\" + c if c in '\\"$`' else c for c in value)
    return desktop_value('"' + value + '"')


def linux_entry(root=ROOT):
    app = root / "microtimer"
    python = root / ".venv" / "bin" / "python"
    return (
        "[Desktop Entry]\n"
        "Version=1.0\nType=Application\nName=Micromouse Timer\n"
        "Comment=Camera-based robot competition timer\n"
        f"Exec={desktop_exec_arg(python)} -m app.main\n"
        f"Path={desktop_value(app)}\n"
        f"Icon={desktop_value(app / 'assets/icons/micromouse.png')}\n"
        "Terminal=false\nCategories=Education;Robotics;\n"
        "StartupNotify=true\nKeywords=Micromouse;Robot;Camera;Timer;\n"
    )


def install_linux_shortcut():
    directory = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"
    directory.mkdir(parents=True, exist_ok=True)
    entry = directory / f"{DESKTOP_ID}.desktop"
    entry.write_text(linux_entry(), encoding="utf-8")
    if shutil.which("desktop-file-validate"):
        run(["desktop-file-validate", entry])
    if shutil.which("update-desktop-database"):
        run(["update-desktop-database", directory])
    print(f"Application menu: {entry}")


def install_windows_shortcuts():
    env = os.environ.copy()
    env.update(MICROTIMER_PYTHON=str(interpreter(gui=True)), MICROTIMER_APP=str(APP),
               MICROTIMER_ICON=str(APP / "assets/icons/micromouse.ico"))
    script = r"""
$ErrorActionPreference = 'Stop'
$wsh = New-Object -ComObject WScript.Shell
foreach ($folder in @('Programs', 'DesktopDirectory')) {
    $path = [Environment]::GetFolderPath($folder)
    if (-not $path) { throw "Cannot resolve shortcut folder: $folder" }
    New-Item -ItemType Directory -Path $path -Force | Out-Null
    $link = $wsh.CreateShortcut((Join-Path $path 'Micromouse Timer.lnk'))
    $link.TargetPath = $env:MICROTIMER_PYTHON
    $link.Arguments = '-m app.main'
    $link.WorkingDirectory = $env:MICROTIMER_APP
    $link.IconLocation = $env:MICROTIMER_ICON + ',0'
    $link.Description = 'Camera-based robot competition timer'
    $link.Save()
    Write-Output $link.FullName
}
"""
    run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], env=env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="Install test dependencies as well")
    parser.add_argument("--shortcut-only", action="store_true", help="Reuse the existing .venv without installing packages")
    parser.add_argument("--no-shortcut", action="store_true", help="Only prepare the environment (e.g. CI)")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("Python 3.11 or newer is required.")
    if not WINDOWS and not sys.platform.startswith("linux"):
        parser.error("This installer supports Windows and Linux.")
    python = interpreter()
    if not args.shortcut_only:
        if not python.is_file():
            run([sys.executable, "-m", "venv", VENV])
        requirements = APP / ("requirements-dev.txt" if args.dev else "requirements.txt")
        run([python, "-m", "pip", "install", "-r", requirements])
    if not python.is_file():
        parser.error("No .venv found. Run setup_app.py without --shortcut-only first.")
    run([python, "-c", "import cv2, numpy, PyQt6.QtWidgets, yaml, openpyxl; print('Dependencies OK')"])
    if not args.no_shortcut:
        if WINDOWS:
            install_windows_shortcuts()
        else:
            install_linux_shortcut()
    print("Setup complete. Open Micromouse Timer from your application menu.")


if __name__ == "__main__":
    main()
