"""Create a Windows desktop shortcut for Traderoot executable.

This script attempts to create a .lnk shortcut using `pythoncom`/`win32com` if
available; otherwise it falls back to creating an Internet Shortcut (.url) that
opens the executable path.

Usage:
  python scripts/create_shortcut.py --target "C:\\path\\to\\traderoot.exe"
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path


def _desktop_path() -> Path:
    return Path(os.path.join(os.environ.get("USERPROFILE", ""), "Desktop"))


def create_url_shortcut(target: str, name: str = "Traderoot Paper Trading") -> None:
    desk = _desktop_path()
    p = desk / f"{name}.url"
    content = f"[InternetShortcut]\nURL=file:///{target.replace('\\','/') }\n"
    try:
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(content)
    except Exception:
        pass


def create_lnk_shortcut(target: str, working_dir: str | None = None, icon: str | None = None, name: str = "Traderoot Paper Trading") -> bool:
    try:
        # Try pywin32 COM method
        import pythoncom
        from win32com.shell import shell, shellcon

        desk = _desktop_path()
        path = str(desk / f"{name}.lnk")
        shell_link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink)
        shell_link.SetPath(target)
        if working_dir:
            shell_link.SetWorkingDirectory(working_dir)
        if icon and os.path.exists(icon):
            shell_link.SetIconLocation(icon, 0)
        persist_file = shell_link.QueryInterface(pythoncom.IID_IPersistFile)
        persist_file.Save(path, 0)
        return True
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True, help="Path to traderoot.exe")
    parser.add_argument("--working-dir", help="Working directory for shortcut")
    parser.add_argument("--icon", help="Optional icon path (.ico)")
    args = parser.parse_args()

    created = False
    try:
        created = create_lnk_shortcut(args.target, args.working_dir, args.icon)
    except Exception:
        created = False

    if not created:
        create_url_shortcut(args.target)


if __name__ == "__main__":
    main()
