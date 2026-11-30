"""Vstupný bod desktopovej aplikácie CNC Posuv & Moment Studio (Artem Lavrishko)."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk

from studio_app import CncTorqueFeedStudio


def _enable_dpi_awareness() -> None:
    """Zapne podporu High-DPI na systéme Windows pre ostré vykresľovanie."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    CncTorqueFeedStudio(root)
    root.mainloop()


if __name__ == "__main__":
    main()
