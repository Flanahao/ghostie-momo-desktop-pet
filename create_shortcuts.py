from __future__ import annotations

import os
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHONW = os.path.join(BASE_DIR, ".venv", "Scripts", "pythonw.exe")
MAIN_PY = os.path.join(BASE_DIR, "main.py")
ICO_PATH = os.path.join(BASE_DIR, "assets", "ghostie_momo.ico")


def create_shortcut(lnk_path: str) -> None:
    os.makedirs(os.path.dirname(lnk_path), exist_ok=True)
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{lnk_path}'); "
        f"$s.TargetPath = '{PYTHONW}'; "
        f"$s.Arguments = '\"{MAIN_PY}\"'; "
        f"$s.WorkingDirectory = '{BASE_DIR}'; "
        f"$s.IconLocation = '{ICO_PATH},0'; "
        "$s.Description = 'Ghostie Momo 考研陪伴桌宠 (点击打开每日冲刺计划)'; "
        "$s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        check=True,
    )
    print(f"SHORTCUT_CREATED: {lnk_path}")


def main() -> None:
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    programs = os.path.join(
        os.environ.get("APPDATA", ""),
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
    )
    taskbar_pinned = os.path.join(
        os.environ.get("APPDATA", ""),
        "Microsoft",
        "Internet Explorer",
        "Quick Launch",
        "User Pinned",
        "TaskBar",
    )

    targets = [
        os.path.join(desktop, "Ghostie Momo 桌宠.lnk"),
        os.path.join(programs, "Ghostie Momo 桌宠.lnk"),
    ]
    if os.path.isdir(taskbar_pinned):
        targets.append(os.path.join(taskbar_pinned, "Ghostie Momo 桌宠.lnk"))

    for t in targets:
        create_shortcut(t)


if __name__ == "__main__":
    main()
