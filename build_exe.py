"""Skript na zostavenie samostatného .exe súboru cez PyInstaller.

Obsahuje opravu známej chyby v Python 3.10.0 (`bpo-45711` v `dis._unpack_opargs`),
ktorá sa pri zostavovaní aplikácií s knižnicou Matplotlib prejavuje chybou
`IndexError: tuple index out of range` počas statickej analýzy bajtkódu.
"""

from __future__ import annotations

import dis
import sys


def _patch_python_310_dis() -> None:
    """Dočasne opraví `dis._unpack_opargs` v pamäti pre Python 3.10.0."""
    if sys.version_info[:3] != (3, 10, 0):
        return

    def _unpack_opargs_fixed(code):
        extended_arg = 0
        for i in range(0, len(code), 2):
            op = code[i]
            if op >= dis.HAVE_ARGUMENT:
                arg = code[i + 1] | extended_arg
                extended_arg = (arg << 8) if op == dis.EXTENDED_ARG else 0
            else:
                arg = None
                extended_arg = 0
            yield (i, op, arg)

    dis._unpack_opargs = _unpack_opargs_fixed


def main() -> None:
    _patch_python_310_dis()
    import PyInstaller.__main__

    PyInstaller.__main__.run(
        [
            "--onefile",
            "--windowed",
            "--name",
            "Artem_Lavrishko_Zadanie2",
            "--clean",
            "--paths",
            ".",
            "--hidden-import=matplotlib.backends.backend_tkagg",
            "--exclude-module",
            "PyQt5",
            "--exclude-module",
            "PyQt6",
            "--exclude-module",
            "PySide2",
            "--exclude-module",
            "PySide6",
            "--exclude-module",
            "scipy",
            "--exclude-module",
            "IPython",
            "--exclude-module",
            "jupyter",
            "main.py",
        ]
    )


if __name__ == "__main__":
    main()
