"""Farebná téma „Teplý výkresový papier & Medená / Petrol“ a štýly ttk."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

# Paleta teplého technického výkresu
BG_PAPER = "#F5F2EB"
BG_CARD = "#FFFDF9"
BG_SAND = "#EDE8DD"
BG_ROW_ALT = "#F9F6EF"
BG_HEADER = "#1F1D1A"
BG_HEADER_ACTIVE = "#2E2A25"
BORDER_TAUPE = "#D6CFC2"
BORDER_INPUT = "#C4BBA9"

ACCENT_COPPER = "#C84B11"
ACCENT_COPPER_HOVER = "#A83B0B"
ACCENT_COPPER_SOFT = "#FCECE4"

ACCENT_PETROL = "#0F766E"
ACCENT_PETROL_HOVER = "#115E59"
ACCENT_PETROL_SOFT = "#CCFBF1"

ACCENT_DANGER = "#B91C1C"
ACCENT_DANGER_SOFT = "#FEE2E2"

TEXT_INK = "#1C1917"
TEXT_MUTED = "#57534E"
TEXT_LIGHT = "#FAF8F5"

FONT_FAMILY = "Segoe UI"
FONT_MONO = "Consolas"


def configure_ttk_styles(root: tk.Tk) -> None:
    """Nastaví jednotný dizajn ttk widgetov pre celú pracovnú plochu."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(
        "Studio.Treeview",
        font=(FONT_MONO, 9),
        rowheight=25,
        background=BG_CARD,
        fieldbackground=BG_CARD,
        foreground=TEXT_INK,
        borderwidth=0,
    )
    style.configure(
        "Studio.Treeview.Heading",
        font=(FONT_FAMILY, 9, "bold"),
        background=BG_SAND,
        foreground=TEXT_INK,
        relief=tk.FLAT,
        padding=(8, 6),
        borderwidth=0,
    )
    style.map(
        "Studio.Treeview.Heading",
        background=[("active", BORDER_TAUPE)],
    )
    style.map(
        "Studio.Treeview",
        background=[("selected", ACCENT_COPPER_SOFT)],
        foreground=[("selected", ACCENT_COPPER_HOVER)],
    )

    style.configure(
        "Studio.TCombobox",
        font=(FONT_FAMILY, 9),
        fieldbackground=BG_CARD,
        background=BG_SAND,
        foreground=TEXT_INK,
        bordercolor=BORDER_INPUT,
        arrowcolor=TEXT_INK,
        padding=(6, 4),
    )
    style.map(
        "Studio.TCombobox",
        fieldbackground=[("readonly", BG_CARD)],
        selectbackground=[("readonly", ACCENT_COPPER_SOFT)],
        selectforeground=[("readonly", TEXT_INK)],
    )

    for orientation in ("Vertical", "Horizontal"):
        style.configure(
            f"Studio.{orientation}.TScrollbar",
            background=BG_SAND,
            troughcolor=BG_PAPER,
            bordercolor=BORDER_TAUPE,
            arrowcolor=TEXT_MUTED,
            relief=tk.FLAT,
        )
        style.map(
            f"Studio.{orientation}.TScrollbar",
            background=[("active", BORDER_INPUT)],
        )
