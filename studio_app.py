"""Desktopová aplikácia CNC Posuv & Krútiaci moment Studio (Artem Lavrishko)."""

from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

import matplotlib

matplotlib.use("TkAgg")
import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from cnc_engine import (
    DISTRIBUTION_LABELS,
    DRIVE_PRESETS,
    MILLING_TOOL_PRESETS,
    MIN_SERIES_COUNT,
    calc_feed_rate,
    calc_feed_rate_series,
    calc_shaft_torque,
    calc_shaft_torque_series,
    compute_moving_average,
    compute_series_stats,
    evaluate_threshold,
    export_report_json,
    export_report_text,
    generate_speed_series,
    parse_float,
    parse_int,
    sort_by_deviation_from_mean,
    sort_series,
)
from theme import (
    ACCENT_COPPER,
    ACCENT_COPPER_HOVER,
    ACCENT_COPPER_SOFT,
    ACCENT_DANGER,
    ACCENT_DANGER_SOFT,
    ACCENT_PETROL,
    ACCENT_PETROL_HOVER,
    ACCENT_PETROL_SOFT,
    BG_CARD,
    BG_HEADER,
    BG_HEADER_ACTIVE,
    BG_PAPER,
    BG_ROW_ALT,
    BG_SAND,
    BORDER_INPUT,
    BORDER_TAUPE,
    FONT_FAMILY,
    FONT_MONO,
    TEXT_INK,
    TEXT_LIGHT,
    TEXT_MUTED,
    configure_ttk_styles,
)


@dataclass(frozen=True)
class FormulaSpec:
    """Konfigurácia jedného inžinierskeho vzorca z Mendixu."""

    key: str
    tab_label: str
    title: str
    equation: str
    description: str
    default_low: str
    default_high: str
    param_a_label: str
    param_a_default: str
    param_b_label: str
    param_b_default: str
    param_b_is_int: bool
    limit_default: str
    preset_label: str
    presets: dict[str, tuple[float, float | int]]
    input_name: str
    input_unit: str
    output_name: str
    output_symbol: str
    output_unit: str
    single_n_default: str


FORMULA_SPECS: dict[str, FormulaSpec] = {
    "vf": FormulaSpec(
        key="vf",
        tab_label="01 · Posuv CNC (vf)",
        title="Posuvová rýchlosť CNC frézy (vf)",
        equation="vf = fz × z × n  [mm/min]",
        description=(
            "Výpočet pracovného posuvu CNC frézy podľa posuvu na zub fz, "
            "počtu zubov nástroja z a otáčok vretena n."
        ),
        default_low="500",
        default_high="6000",
        param_a_label="Posuv fz [mm/zub]",
        param_a_default="0.08",
        param_b_label="Počet zubov z [-]",
        param_b_default="4",
        param_b_is_int=True,
        limit_default="1500",
        preset_label="Predvoľba frézy",
        presets=MILLING_TOOL_PRESETS,
        input_name="Otáčky n",
        input_unit="ot/min",
        output_name="Posuv vf",
        output_symbol="vf",
        output_unit="mm/min",
        single_n_default="2400",
    ),
    "mk": FormulaSpec(
        key="mk",
        tab_label="02 · Krútiaci moment (Mk)",
        title="Krútiaci moment hriadeľa (Mk)",
        equation="Mk = (9550 × P × η / 100) / n  [N·m]",
        description=(
            "Výpočet krútiaceho momentu na hriadeli z prenášaného výkonu P, "
            "účinnosti prevodu η a otáčok hriadeľa n."
        ),
        default_low="300",
        default_high="3000",
        param_a_label="Výkon P [kW]",
        param_a_default="7.5",
        param_b_label="Účinnosť η [%]",
        param_b_default="88.0",
        param_b_is_int=False,
        limit_default="80",
        preset_label="Predvoľba pohonu",
        presets=DRIVE_PRESETS,
        input_name="Otáčky n",
        input_unit="ot/min",
        output_name="Moment Mk",
        output_symbol="Mk",
        output_unit="N·m",
        single_n_default="1500",
    ),
}

CHART_MODES: tuple[tuple[str, str], ...] = (
    ("line_compare", "Porovnanie (Čiary)"),
    ("bar_curve", "Stĺpce + Krivka"),
    ("scatter_relation", "Závislosť f(n) + Porovnanie"),
)

TABLE_FILTERS: tuple[tuple[str, str], ...] = (
    ("all", "Všetky"),
    ("over_limit", "Nad limitom"),
    ("within_limit", "V limite"),
    ("top_10", "Top 10"),
)

DISTRIBUTION_KEY_BY_LABEL: dict[str, str] = {
    label: key for key, label in DISTRIBUTION_LABELS.items()
}


class CncTorqueFeedStudio:
    """Hlavné pracovné prostredie pre výpočty Posuv CNC (vf) a Moment (Mk)."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("CNC Posuv & Moment Studio | Artem Lavrishko – Zadanie 2")

        raw_dpi = self.root.winfo_fpixels("1i") / 96.0
        self.ui_scale = max(1.0, min(raw_dpi, 2.0))

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        init_w = min(int(1380 * self.ui_scale), max(680, screen_w - 60))
        init_h = min(int(880 * self.ui_scale), max(500, screen_h - 80))
        self.root.geometry(f"{init_w}x{init_h}")
        self.root.minsize(640, 460)
        self.root.configure(bg=BG_PAPER)

        # Stav aplikácie
        self.active_mode: str = "vf"
        self.chart_mode: str = "line_compare"
        self.table_filter: str = "all"
        self.order_state: str = "Náhodné"
        self.input_values: list[float] = []
        self.calculated_values: list[float] = []
        self._initial_input_values: list[float] = []
        self.selected_index: int | None = None
        self._last_viewport_size: tuple[int, int] | None = None
        self._suppress_tree_select = False

        # Premenné formulára
        self.count_var = tk.StringVar(value="64")
        self.low_var = tk.StringVar(value=FORMULA_SPECS["vf"].default_low)
        self.high_var = tk.StringVar(value=FORMULA_SPECS["vf"].default_high)
        self.distribution_var = tk.StringVar(value=DISTRIBUTION_LABELS["uniform"])
        self.preset_var = tk.StringVar(value="")
        self.param_a_var = tk.StringVar(value=FORMULA_SPECS["vf"].param_a_default)
        self.param_b_var = tk.StringVar(value=FORMULA_SPECS["vf"].param_b_default)
        self.limit_var = tk.StringVar(value=FORMULA_SPECS["vf"].limit_default)

        # Možnosti grafu
        self.dual_axis_var = tk.BooleanVar(value=True)
        self.normalized_var = tk.BooleanVar(value=False)
        self.moving_avg_var = tk.BooleanVar(value=True)
        self.show_limit_var = tk.BooleanVar(value=True)

        # Premenné karty pre ľubovoľné číslo
        self.single_n_var = tk.StringVar(value=FORMULA_SPECS["vf"].single_n_default)
        self.single_a_var = tk.StringVar(value=FORMULA_SPECS["vf"].param_a_default)
        self.single_b_var = tk.StringVar(value=FORMULA_SPECS["vf"].param_b_default)
        self.single_expr_var = tk.StringVar(value="-")
        self.single_result_var = tk.StringVar(value="-")
        self.single_verdict_var = tk.StringVar(value="Pripravené")

        # Kolekcie widgetov
        self.tab_buttons: dict[str, tk.Button] = {}
        self.tab_indicators: dict[str, tk.Frame] = {}
        self.chart_mode_buttons: dict[str, tk.Button] = {}
        self.filter_buttons: dict[str, tk.Button] = {}
        self._button_palettes: dict[tk.Button, tuple[str, str]] = {}
        self.stat_input_labels: dict[str, tk.Label] = {}
        self.stat_output_labels: dict[str, tk.Label] = {}

        configure_ttk_styles(self.root)
        self._build_scrollable_viewport()
        self._build_ui()
        self._bind_mousewheel()
        self.switch_mode("vf")
        self._sync_viewport_scrollregion()

    # ------------------------------------------------------------------
    # Posuvná pracovná plocha (2D) a pomocné widgety
    # ------------------------------------------------------------------
    def _build_scrollable_viewport(self) -> None:
        container = tk.Frame(self.root, bg=BG_PAPER)
        container.pack(fill=tk.BOTH, expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.viewport_canvas = tk.Canvas(
            container, bg=BG_PAPER, highlightthickness=0, bd=0
        )
        self.v_scrollbar = ttk.Scrollbar(
            container,
            orient=tk.VERTICAL,
            command=self.viewport_canvas.yview,
            style="Studio.Vertical.TScrollbar",
        )
        self.h_scrollbar = ttk.Scrollbar(
            container,
            orient=tk.HORIZONTAL,
            command=self.viewport_canvas.xview,
            style="Studio.Horizontal.TScrollbar",
        )
        self.viewport_canvas.configure(
            yscrollcommand=self.v_scrollbar.set,
            xscrollcommand=self.h_scrollbar.set,
        )

        self.viewport_canvas.grid(row=0, column=0, sticky="nsew")
        self.v_scrollbar.grid(row=0, column=1, sticky="ns")
        self.h_scrollbar.grid(row=1, column=0, sticky="ew")

        self.content_frame = tk.Frame(self.viewport_canvas, bg=BG_PAPER)
        self._canvas_window_id = self.viewport_canvas.create_window(
            (0, 0), window=self.content_frame, anchor="nw"
        )

        self.viewport_canvas.bind(
            "<Configure>", lambda _e: self._sync_viewport_scrollregion()
        )
        self.content_frame.bind(
            "<Configure>", lambda _e: self._sync_viewport_scrollregion()
        )

    def _sync_viewport_scrollregion(self) -> None:
        canvas_w = self.viewport_canvas.winfo_width()
        canvas_h = self.viewport_canvas.winfo_height()
        if canvas_w <= 1:
            canvas_w = self.root.winfo_width() or int(1380 * self.ui_scale)
        if canvas_h <= 1:
            canvas_h = self.root.winfo_height() or int(880 * self.ui_scale)

        min_w = max(int(1140 * self.ui_scale), self.content_frame.winfo_reqwidth())
        min_h = max(int(740 * self.ui_scale), self.content_frame.winfo_reqheight())

        target_w = max(canvas_w, min_w)
        target_h = max(canvas_h, min_h)

        if self._last_viewport_size == (target_w, target_h):
            return
        self._last_viewport_size = (target_w, target_h)

        self.viewport_canvas.itemconfigure(
            self._canvas_window_id, width=target_w, height=target_h
        )
        self.viewport_canvas.configure(scrollregion=(0, 0, target_w, target_h))

    def _is_inside_tree(self, widget: tk.Widget | None) -> bool:
        curr = widget
        while curr is not None:
            if curr is getattr(self, "tree", None):
                return True
            curr = getattr(curr, "master", None)
        return False

    @staticmethod
    def _wheel_step(delta: int) -> int:
        if delta == 0:
            return 0
        steps = int(-delta / 120)
        if steps == 0:
            return -1 if delta > 0 else 1
        return steps

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self._is_inside_tree(event.widget):
            return
        first, last = self.viewport_canvas.yview()
        if first > 0.0 or last < 1.0:
            step = self._wheel_step(event.delta)
            if step:
                self.viewport_canvas.yview_scroll(step, "units")

    def _on_shift_mousewheel(self, event: tk.Event) -> None:
        first, last = self.viewport_canvas.xview()
        if first > 0.0 or last < 1.0:
            step = self._wheel_step(event.delta)
            if step:
                self.viewport_canvas.xview_scroll(step, "units")

    def _bind_mousewheel(self) -> None:
        self.root.bind("<MouseWheel>", self._on_mousewheel, add="+")
        self.root.bind("<Shift-MouseWheel>", self._on_shift_mousewheel, add="+")

    def _set_button_palette(
        self, btn: tk.Button, normal_bg: str, hover_bg: str, fg: str
    ) -> None:
        self._button_palettes[btn] = (normal_bg, hover_bg)
        btn.configure(
            bg=normal_bg, fg=fg, activebackground=hover_bg, activeforeground=fg
        )

    def _make_button(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        bg: str,
        hover_bg: str,
        fg: str,
        font: tuple[Any, ...] = (FONT_FAMILY, 9, "bold"),
        padx: int = 11,
        pady: int = 5,
    ) -> tk.Button:
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground=fg,
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            font=font,
            padx=padx,
            pady=pady,
        )
        self._button_palettes[btn] = (bg, hover_bg)

        def on_enter(_e: tk.Event, b: tk.Button = btn) -> None:
            b.configure(bg=self._button_palettes[b][1])

        def on_leave(_e: tk.Event, b: tk.Button = btn) -> None:
            b.configure(bg=self._button_palettes[b][0])

        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        return btn

    def _make_entry(
        self, parent: tk.Widget, textvariable: tk.StringVar, width: int = 9
    ) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=textvariable,
            width=width,
            font=(FONT_MONO, 9),
            bg=BG_CARD,
            fg=TEXT_INK,
            insertbackground=TEXT_INK,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground=BORDER_INPUT,
            highlightcolor=ACCENT_COPPER,
        )

    def _make_card(self, parent: tk.Widget) -> tk.Frame:
        return tk.Frame(
            parent,
            bg=BG_CARD,
            highlightthickness=1,
            highlightbackground=BORDER_TAUPE,
        )

    # ------------------------------------------------------------------
    # Zostavenie 3 hlavných zón rozhrania
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self._build_top_ribbon()

        body = tk.Frame(self.content_frame, bg=BG_PAPER)
        body.pack(fill=tk.BOTH, expand=True, padx=14, pady=(10, 14))

        self._build_parameter_strip(body)

        workbench = tk.Frame(body, bg=BG_PAPER)
        workbench.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        workbench.grid_columnconfigure(0, weight=62, uniform="wb")
        workbench.grid_columnconfigure(1, weight=38, uniform="wb")
        workbench.grid_rowconfigure(0, weight=1)

        self._build_chart_pane(workbench)
        self._build_right_cards(workbench)

    def _build_top_ribbon(self) -> None:
        ribbon = tk.Frame(self.content_frame, bg=BG_HEADER)
        ribbon.pack(fill=tk.X)

        inner = tk.Frame(ribbon, bg=BG_HEADER)
        inner.pack(fill=tk.X, padx=16, pady=(9, 0))

        # Ľavá časť: identita štúdia
        brand = tk.Frame(inner, bg=BG_HEADER)
        brand.pack(side=tk.LEFT, pady=(0, 9))

        tk.Label(
            brand,
            text="CNC STUDIO",
            bg=ACCENT_COPPER,
            fg=TEXT_LIGHT,
            font=(FONT_FAMILY, 8, "bold"),
            padx=8,
            pady=3,
        ).pack(side=tk.LEFT, padx=(0, 10))

        title_stack = tk.Frame(brand, bg=BG_HEADER)
        title_stack.pack(side=tk.LEFT)
        tk.Label(
            title_stack,
            text="Posuv & Krútiaci moment",
            bg=BG_HEADER,
            fg=TEXT_LIGHT,
            font=(FONT_FAMILY, 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_stack,
            text="Artem Lavrishko · Zadanie 2 – Python (Mendix vzorce)",
            bg=BG_HEADER,
            fg="#CFC7BA",
            font=(FONT_FAMILY, 8),
        ).pack(anchor="w")

        # Stred: záložky vzorcov s medeným spodným prúžkom
        tabs_wrap = tk.Frame(inner, bg=BG_HEADER)
        tabs_wrap.pack(side=tk.LEFT, padx=(28, 16))

        for key, spec in FORMULA_SPECS.items():
            tab_holder = tk.Frame(tabs_wrap, bg=BG_HEADER)
            tab_holder.pack(side=tk.LEFT, padx=4)

            btn = self._make_button(
                tab_holder,
                spec.tab_label,
                lambda k=key: self.switch_mode(k),
                bg=BG_HEADER,
                hover_bg=BG_HEADER_ACTIVE,
                fg=TEXT_LIGHT,
                font=(FONT_FAMILY, 9, "bold"),
                padx=14,
                pady=7,
            )
            btn.pack(fill=tk.X)

            indicator = tk.Frame(tab_holder, bg=BG_HEADER, height=3)
            indicator.pack(fill=tk.X)

            self.tab_buttons[key] = btn
            self.tab_indicators[key] = indicator

        # Pravá časť: rýchle akcie
        actions = tk.Frame(inner, bg=BG_HEADER)
        actions.pack(side=tk.RIGHT, pady=(0, 9))

        self._make_button(
            actions,
            "Nové pole",
            self.generate_and_calculate,
            bg=ACCENT_COPPER,
            hover_bg=ACCENT_COPPER_HOVER,
            fg=TEXT_LIGHT,
            padx=10,
            pady=5,
        ).pack(side=tk.LEFT, padx=(0, 6))

        for label, handler in (
            ("Export TXT", self.export_txt_dialog),
            ("Export JSON", self.export_json_dialog),
            ("Uložiť PNG", self.save_chart_png),
        ):
            self._make_button(
                actions,
                label,
                handler,
                bg=BG_HEADER_ACTIVE,
                hover_bg="#423D36",
                fg=TEXT_LIGHT,
                font=(FONT_FAMILY, 8, "bold"),
                padx=9,
                pady=5,
            ).pack(side=tk.LEFT, padx=(0, 5))

    def _build_parameter_strip(self, parent: tk.Widget) -> None:
        strip = self._make_card(parent)
        strip.pack(fill=tk.X)

        # Riadok A1: vzorec, popis, predvoľba a hlavné akcie
        row_a1 = tk.Frame(strip, bg=BG_CARD)
        row_a1.pack(fill=tk.X, padx=12, pady=(8, 4))

        formula_box = tk.Frame(
            row_a1,
            bg=ACCENT_COPPER_SOFT,
            highlightthickness=1,
            highlightbackground="#F3CBB7",
        )
        formula_box.pack(side=tk.LEFT, padx=(0, 12))

        self.formula_title_lbl = tk.Label(
            formula_box,
            text="",
            bg=ACCENT_COPPER_SOFT,
            fg=ACCENT_COPPER_HOVER,
            font=(FONT_FAMILY, 8, "bold"),
            padx=8,
            pady=1,
        )
        self.formula_title_lbl.pack(anchor="w")

        self.formula_eq_lbl = tk.Label(
            formula_box,
            text="",
            bg=ACCENT_COPPER_SOFT,
            fg=TEXT_INK,
            font=(FONT_MONO, 9, "bold"),
            padx=8,
            pady=2,
        )
        self.formula_eq_lbl.pack(anchor="w")

        self.description_lbl = tk.Label(
            row_a1,
            text="",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 8),
            justify=tk.LEFT,
            wraplength=420,
        )
        self.description_lbl.pack(side=tk.LEFT, padx=(0, 12))

        btn_group = tk.Frame(row_a1, bg=BG_CARD)
        btn_group.pack(side=tk.RIGHT, padx=(8, 0))
        self._make_button(
            btn_group,
            "Generovať & Prepočítať",
            self.generate_and_calculate,
            bg=ACCENT_COPPER,
            hover_bg=ACCENT_COPPER_HOVER,
            fg=TEXT_LIGHT,
            padx=11,
            pady=5,
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(
            btn_group,
            "Prepočítať pole",
            self.recalculate_current,
            bg=ACCENT_PETROL,
            hover_bg=ACCENT_PETROL_HOVER,
            fg=TEXT_LIGHT,
            padx=11,
            pady=5,
        ).pack(side=tk.LEFT)

        # Riadok A2: predvoľba a vstupné parametre poľa
        row_a2 = tk.Frame(strip, bg=BG_CARD)
        row_a2.pack(fill=tk.X, padx=12, pady=(2, 8))

        preset_col = tk.Frame(row_a2, bg=BG_CARD)
        preset_col.pack(side=tk.LEFT, padx=(0, 12))
        self.preset_caption_lbl = tk.Label(
            preset_col,
            text="Predvoľba",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 8, "bold"),
        )
        self.preset_caption_lbl.pack(anchor="w")
        self.preset_combo = ttk.Combobox(
            preset_col,
            textvariable=self.preset_var,
            state="readonly",
            width=33,
            style="Studio.TCombobox",
        )
        self.preset_combo.pack(anchor="w", pady=(2, 0))
        self.preset_combo.bind("<<ComboboxSelected>>", self._on_preset_selected)

        self._add_labeled_entry(row_a2, "Počet (≥50)", self.count_var, width=6)
        self._add_labeled_entry(row_a2, "n min", self.low_var, width=7)
        self._add_labeled_entry(row_a2, "n max", self.high_var, width=7)

        dist_col = tk.Frame(row_a2, bg=BG_CARD)
        dist_col.pack(side=tk.LEFT, padx=(0, 10))
        tk.Label(
            dist_col,
            text="Rozdelenie",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 8, "bold"),
        ).pack(anchor="w")
        self.dist_combo = ttk.Combobox(
            dist_col,
            textvariable=self.distribution_var,
            values=list(DISTRIBUTION_LABELS.values()),
            state="readonly",
            width=12,
            style="Studio.TCombobox",
        )
        self.dist_combo.pack(anchor="w", pady=(2, 0))

        self.param_a_lbl = self._add_labeled_entry(
            row_a2, "Param A", self.param_a_var, width=7
        )
        self.param_b_lbl = self._add_labeled_entry(
            row_a2, "Param B", self.param_b_var, width=7
        )
        self.limit_lbl = self._add_labeled_entry(
            row_a2, "Limit", self.limit_var, width=7
        )

        # Oddeľovač medzi riadkami
        tk.Frame(strip, bg=BORDER_TAUPE, height=1).pack(fill=tk.X)

        # Riadok B: operácie nad poľom a stavové indikátory
        row_b = tk.Frame(strip, bg=BG_SAND)
        row_b.pack(fill=tk.X, padx=0, pady=0)

        ops_wrap = tk.Frame(row_b, bg=BG_SAND)
        ops_wrap.pack(fill=tk.X, padx=12, pady=6)

        tk.Label(
            ops_wrap,
            text="Operácie s poľom:",
            bg=BG_SAND,
            fg=TEXT_INK,
            font=(FONT_FAMILY, 8, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 8))

        for label, handler in (
            ("Zoradiť ↑", lambda: self.apply_sort(descending=False)),
            ("Zoradiť ↓", lambda: self.apply_sort(descending=True)),
            ("Podľa odchýlky", self.apply_sort_by_deviation),
            ("Pôvodné poradie", self.restore_initial_order),
        ):
            self._make_button(
                ops_wrap,
                label,
                handler,
                bg=BG_CARD,
                hover_bg=BORDER_TAUPE,
                fg=TEXT_INK,
                font=(FONT_FAMILY, 8, "bold"),
                padx=9,
                pady=3,
            ).pack(side=tk.LEFT, padx=(0, 6))

        chips = tk.Frame(ops_wrap, bg=BG_SAND)
        chips.pack(side=tk.RIGHT)

        self.order_chip = tk.Label(
            chips,
            text="Poradie: Náhodné",
            bg=BG_CARD,
            fg=TEXT_INK,
            font=(FONT_FAMILY, 8, "bold"),
            padx=8,
            pady=3,
            highlightthickness=1,
            highlightbackground=BORDER_TAUPE,
        )
        self.order_chip.pack(side=tk.LEFT, padx=(0, 6))

        self.count_chip = tk.Label(
            chips,
            text="Vzorky: 64",
            bg=ACCENT_PETROL_SOFT,
            fg=ACCENT_PETROL_HOVER,
            font=(FONT_FAMILY, 8, "bold"),
            padx=8,
            pady=3,
        )
        self.count_chip.pack(side=tk.LEFT, padx=(0, 6))

        self.limit_chip = tk.Label(
            chips,
            text="V limite",
            bg=ACCENT_PETROL_SOFT,
            fg=ACCENT_PETROL_HOVER,
            font=(FONT_FAMILY, 8, "bold"),
            padx=8,
            pady=3,
        )
        self.limit_chip.pack(side=tk.LEFT)

    def _add_labeled_entry(
        self,
        parent: tk.Widget,
        label_text: str,
        var: tk.StringVar,
        width: int = 8,
    ) -> tk.Label:
        col = tk.Frame(parent, bg=BG_CARD)
        col.pack(side=tk.LEFT, padx=(0, 9))
        lbl = tk.Label(
            col,
            text=label_text,
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 8, "bold"),
        )
        lbl.pack(anchor="w")
        entry = self._make_entry(col, var, width=width)
        entry.pack(anchor="w", pady=(2, 0))
        entry.bind("<Return>", lambda _e: self.recalculate_current())
        return lbl

    def _build_chart_pane(self, parent: tk.Widget) -> None:
        chart_card = self._make_card(parent)
        chart_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        # Hlavička grafu s režimami a prepínačmi
        header = tk.Frame(chart_card, bg=BG_SAND)
        header.pack(fill=tk.X)

        mode_row = tk.Frame(header, bg=BG_SAND)
        mode_row.pack(fill=tk.X, padx=10, pady=(7, 5))

        tk.Label(
            mode_row,
            text="Porovnávací graf",
            bg=BG_SAND,
            fg=TEXT_INK,
            font=(FONT_FAMILY, 10, "bold"),
        ).pack(side=tk.LEFT, padx=(0, 10))

        for mode_key, mode_label in CHART_MODES:
            btn = self._make_button(
                mode_row,
                mode_label,
                lambda mk=mode_key: self.set_chart_mode(mk),
                bg=BG_CARD,
                hover_bg=BORDER_TAUPE,
                fg=TEXT_INK,
                font=(FONT_FAMILY, 8, "bold"),
                padx=9,
                pady=3,
            )
            btn.pack(side=tk.LEFT, padx=(0, 5))
            self.chart_mode_buttons[mode_key] = btn

        opt_row = tk.Frame(header, bg=BG_SAND)
        opt_row.pack(fill=tk.X, padx=10, pady=(0, 7))

        for text, var, cmd in (
            ("Dve osi Y", self.dual_axis_var, self._on_dual_axis_toggle),
            ("Normalizovať (%)", self.normalized_var, self._on_normalized_toggle),
            ("Kĺzavý priemer (MA-5)", self.moving_avg_var, self.redraw_chart),
            ("Zobraziť limit", self.show_limit_var, self.redraw_chart),
        ):
            tk.Checkbutton(
                opt_row,
                text=text,
                variable=var,
                command=cmd,
                bg=BG_SAND,
                fg=TEXT_INK,
                activebackground=BG_SAND,
                activeforeground=TEXT_INK,
                selectcolor=BG_CARD,
                font=(FONT_FAMILY, 8, "bold"),
                cursor="hand2",
            ).pack(side=tk.LEFT, padx=(0, 10))

        self.selected_point_lbl = tk.Label(
            opt_row,
            text="Bod: nevybraný (kliknite v tabuľke)",
            bg=BG_SAND,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 8),
        )
        self.selected_point_lbl.pack(side=tk.RIGHT)

        tk.Frame(chart_card, bg=BORDER_TAUPE, height=1).pack(fill=tk.X)

        # Matplotlib plátno
        plot_wrap = tk.Frame(chart_card, bg=BG_CARD)
        plot_wrap.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        self.figure = Figure(figsize=(6.6, 4.0), dpi=100, facecolor=BG_CARD)
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_wrap)
        self.canvas_widget = self.canvas.get_tk_widget()
        self.canvas_widget.pack(fill=tk.BOTH, expand=True)

        toolbar_frame = tk.Frame(chart_card, bg=BG_SAND)
        toolbar_frame.pack(fill=tk.X, padx=6, pady=(0, 6))
        self.toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame)
        self.toolbar.config(background=BG_SAND)
        for child in self.toolbar.winfo_children():
            try:
                child.configure(background=BG_SAND)
            except tk.TclError:
                pass
        self.toolbar.update()

    def _build_right_cards(self, parent: tk.Widget) -> None:
        right = tk.Frame(parent, bg=BG_PAPER)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)

        # Karta A: Výpočet vzorca pre ľubovoľné číslo
        card_a = self._make_card(right)
        card_a.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        head_a = tk.Frame(card_a, bg=BG_SAND)
        head_a.pack(fill=tk.X)
        tk.Label(
            head_a,
            text="Výpočet vzorca pre ľubovoľné číslo",
            bg=BG_SAND,
            fg=TEXT_INK,
            font=(FONT_FAMILY, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side=tk.LEFT)
        self.single_hint_lbl = tk.Label(
            head_a,
            text="",
            bg=BG_SAND,
            fg=ACCENT_COPPER_HOVER,
            font=(FONT_MONO, 8, "bold"),
            padx=10,
        )
        self.single_hint_lbl.pack(side=tk.RIGHT)

        body_a = tk.Frame(card_a, bg=BG_CARD)
        body_a.pack(fill=tk.X, padx=10, pady=8)

        inputs_a = tk.Frame(body_a, bg=BG_CARD)
        inputs_a.pack(fill=tk.X)

        self.single_n_lbl = self._add_labeled_entry(
            inputs_a, "Otáčky n [ot/min]", self.single_n_var, width=9
        )
        self.single_a_lbl = self._add_labeled_entry(
            inputs_a, "Param A", self.single_a_var, width=8
        )
        self.single_b_lbl = self._add_labeled_entry(
            inputs_a, "Param B", self.single_b_var, width=8
        )

        btns_a = tk.Frame(body_a, bg=BG_CARD)
        btns_a.pack(fill=tk.X, pady=(7, 6))
        self._make_button(
            btns_a,
            "Vypočítať",
            self.calculate_single_value,
            bg=ACCENT_COPPER,
            hover_bg=ACCENT_COPPER_HOVER,
            fg=TEXT_LIGHT,
            padx=12,
            pady=4,
        ).pack(side=tk.LEFT, padx=(0, 6))
        self._make_button(
            btns_a,
            "+ Pridať do poľa",
            self.append_single_to_series,
            bg=ACCENT_PETROL,
            hover_bg=ACCENT_PETROL_HOVER,
            fg=TEXT_LIGHT,
            padx=10,
            pady=4,
        ).pack(side=tk.LEFT)

        res_box = tk.Frame(
            body_a,
            bg=BG_ROW_ALT,
            highlightthickness=1,
            highlightbackground=BORDER_TAUPE,
        )
        res_box.pack(fill=tk.X)

        tk.Label(
            res_box,
            textvariable=self.single_expr_var,
            bg=BG_ROW_ALT,
            fg=TEXT_MUTED,
            font=(FONT_MONO, 8),
            anchor="w",
            padx=8,
            pady=3,
        ).pack(fill=tk.X)

        res_bottom = tk.Frame(res_box, bg=BG_ROW_ALT)
        res_bottom.pack(fill=tk.X, padx=8, pady=(0, 5))

        tk.Label(
            res_bottom,
            textvariable=self.single_result_var,
            bg=BG_ROW_ALT,
            fg=ACCENT_COPPER_HOVER,
            font=(FONT_FAMILY, 13, "bold"),
        ).pack(side=tk.LEFT)

        self.single_verdict_lbl = tk.Label(
            res_bottom,
            textvariable=self.single_verdict_var,
            bg=ACCENT_PETROL_SOFT,
            fg=ACCENT_PETROL_HOVER,
            font=(FONT_FAMILY, 8, "bold"),
            padx=7,
            pady=2,
        )
        self.single_verdict_lbl.pack(side=tk.RIGHT)

        # Karta B: Štatistické porovnanie
        card_b = self._make_card(right)
        card_b.grid(row=1, column=0, sticky="ew", pady=(0, 8))

        head_b = tk.Frame(card_b, bg=BG_SAND)
        head_b.pack(fill=tk.X)
        tk.Label(
            head_b,
            text="Štatistické porovnanie (Pôvodné vs. Vypočítané)",
            bg=BG_SAND,
            fg=TEXT_INK,
            font=(FONT_FAMILY, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(anchor="w")

        matrix = tk.Frame(card_b, bg=BG_CARD)
        matrix.pack(fill=tk.X, padx=10, pady=7)
        matrix.grid_columnconfigure(0, weight=1)
        matrix.grid_columnconfigure(1, weight=1)
        matrix.grid_columnconfigure(2, weight=1)

        tk.Label(
            matrix,
            text="Ukazovateľ",
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 8, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 3))
        self.stat_in_header = tk.Label(
            matrix,
            text="Otáčky n",
            bg=BG_CARD,
            fg=ACCENT_PETROL,
            font=(FONT_FAMILY, 8, "bold"),
            anchor="e",
        )
        self.stat_in_header.grid(row=0, column=1, sticky="ew", padx=(4, 6), pady=(0, 3))
        self.stat_out_header = tk.Label(
            matrix,
            text="Výsledok",
            bg=BG_CARD,
            fg=ACCENT_COPPER,
            font=(FONT_FAMILY, 8, "bold"),
            anchor="e",
        )
        self.stat_out_header.grid(row=0, column=2, sticky="ew", pady=(0, 3))

        metrics = (
            ("minimum", "Minimum"),
            ("maximum", "Maximum"),
            ("mean", "Priemer"),
            ("median", "Medián"),
            ("std_dev", "Std. odch. (σ)"),
            ("quartiles", "Q1 / Q3"),
        )
        for row_idx, (metric_key, metric_title) in enumerate(metrics, start=1):
            row_bg = BG_ROW_ALT if row_idx % 2 == 1 else BG_CARD
            tk.Label(
                matrix,
                text=metric_title,
                bg=row_bg,
                fg=TEXT_INK,
                font=(FONT_FAMILY, 8, "bold"),
                anchor="w",
                padx=4,
                pady=2,
            ).grid(row=row_idx, column=0, sticky="ew")

            in_lbl = tk.Label(
                matrix,
                text="-",
                bg=row_bg,
                fg=TEXT_INK,
                font=(FONT_MONO, 8),
                anchor="e",
                padx=6,
                pady=2,
            )
            in_lbl.grid(row=row_idx, column=1, sticky="ew")

            out_lbl = tk.Label(
                matrix,
                text="-",
                bg=row_bg,
                fg=TEXT_INK,
                font=(FONT_MONO, 8, "bold"),
                anchor="e",
                padx=4,
                pady=2,
            )
            out_lbl.grid(row=row_idx, column=2, sticky="ew")

            self.stat_input_labels[metric_key] = in_lbl
            self.stat_output_labels[metric_key] = out_lbl

        # Karta C: Interaktívna tabuľka hodnôt
        card_c = self._make_card(right)
        card_c.grid(row=2, column=0, sticky="nsew")
        card_c.grid_rowconfigure(1, weight=1)
        card_c.grid_columnconfigure(0, weight=1)

        head_c = tk.Frame(card_c, bg=BG_SAND)
        head_c.grid(row=0, column=0, columnspan=2, sticky="ew")

        tk.Label(
            head_c,
            text="Tabuľka hodnôt",
            bg=BG_SAND,
            fg=TEXT_INK,
            font=(FONT_FAMILY, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side=tk.LEFT)

        for fkey, flabel in TABLE_FILTERS:
            fbtn = self._make_button(
                head_c,
                flabel,
                lambda fk=fkey: self.set_table_filter(fk),
                bg=BG_CARD,
                hover_bg=BORDER_TAUPE,
                fg=TEXT_INK,
                font=(FONT_FAMILY, 7, "bold"),
                padx=7,
                pady=2,
            )
            fbtn.pack(side=tk.LEFT, padx=(0, 3), pady=4)
            self.filter_buttons[fkey] = fbtn

        self.table_count_lbl = tk.Label(
            head_c,
            text="0",
            bg=BG_SAND,
            fg=TEXT_MUTED,
            font=(FONT_FAMILY, 8, "bold"),
            padx=8,
        )
        self.table_count_lbl.pack(side=tk.RIGHT)

        columns = ("idx", "input_n", "output_val", "pct_limit", "status")
        self.tree = ttk.Treeview(
            card_c,
            columns=columns,
            show="headings",
            style="Studio.Treeview",
            height=5,
            selectmode="browse",
        )
        self.tree.heading("idx", text="#")
        self.tree.heading("input_n", text="Otáčky n [ot/min]")
        self.tree.heading("output_val", text="Výsledok")
        self.tree.heading("pct_limit", text="% limitu")
        self.tree.heading("status", text="Stav")

        self.tree.column("idx", width=42, anchor="center", stretch=False)
        self.tree.column("input_n", width=110, anchor="e")
        self.tree.column("output_val", width=115, anchor="e")
        self.tree.column("pct_limit", width=72, anchor="e")
        self.tree.column("status", width=88, anchor="center")

        self.tree.tag_configure("odd", background=BG_CARD)
        self.tree.tag_configure("even", background=BG_ROW_ALT)
        self.tree.tag_configure("over", background=ACCENT_DANGER_SOFT, foreground=ACCENT_DANGER)

        tree_scroll = ttk.Scrollbar(
            card_c,
            orient=tk.VERTICAL,
            command=self.tree.yview,
            style="Studio.Vertical.TScrollbar",
        )
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.grid(row=1, column=0, sticky="nsew")
        tree_scroll.grid(row=1, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

    # ------------------------------------------------------------------
    # Prepínanie vzorcov, predvoľby a validácia vstupov
    # ------------------------------------------------------------------
    def switch_mode(self, mode_key: str) -> None:
        if mode_key not in FORMULA_SPECS:
            return
        self.active_mode = mode_key
        spec = FORMULA_SPECS[mode_key]

        for key, btn in self.tab_buttons.items():
            if key == mode_key:
                self._set_button_palette(btn, BG_HEADER_ACTIVE, BG_HEADER_ACTIVE, TEXT_LIGHT)
                self.tab_indicators[key].configure(bg=ACCENT_COPPER)
            else:
                self._set_button_palette(btn, BG_HEADER, BG_HEADER_ACTIVE, "#CFC7BA")
                self.tab_indicators[key].configure(bg=BG_HEADER)

        self.formula_title_lbl.configure(text=spec.title)
        self.formula_eq_lbl.configure(text=spec.equation)
        self.description_lbl.configure(text=spec.description)
        self.single_hint_lbl.configure(text=spec.equation)

        self.low_var.set(spec.default_low)
        self.high_var.set(spec.default_high)
        self.param_a_lbl.configure(text=spec.param_a_label)
        self.param_b_lbl.configure(text=spec.param_b_label)
        self.limit_lbl.configure(text=f"Limit [{spec.output_unit}]")

        self.param_a_var.set(spec.param_a_default)
        self.param_b_var.set(spec.param_b_default)
        self.limit_var.set(spec.limit_default)

        self.preset_caption_lbl.configure(text=spec.preset_label)
        preset_names = list(spec.presets.keys())
        self.preset_combo.configure(values=preset_names)
        self.preset_var.set("Vlastné parametre")

        self.single_n_var.set(spec.single_n_default)
        self.single_a_lbl.configure(text=spec.param_a_label)
        self.single_b_lbl.configure(text=spec.param_b_label)
        self.single_a_var.set(spec.param_a_default)
        self.single_b_var.set(spec.param_b_default)

        self.stat_in_header.configure(text=f"{spec.input_name} [{spec.input_unit}]")
        self.stat_out_header.configure(text=f"{spec.output_name} [{spec.output_unit}]")
        self.tree.heading("output_val", text=f"{spec.output_symbol} [{spec.output_unit}]")

        self._update_chart_mode_buttons()
        self._update_filter_buttons()
        self.generate_and_calculate()
        self.calculate_single_value()

    def _on_preset_selected(self, _event: tk.Event | None = None) -> None:
        spec = FORMULA_SPECS[self.active_mode]
        choice = self.preset_var.get()
        if choice not in spec.presets:
            return
        val_a, val_b = spec.presets[choice]
        self.param_a_var.set(str(val_a))
        self.param_b_var.set(str(val_b))
        self.single_a_var.set(str(val_a))
        self.single_b_var.set(str(val_b))
        self.recalculate_current()
        self.calculate_single_value()

    def _read_fixed_params(
        self, a_var: tk.StringVar, b_var: tk.StringVar
    ) -> tuple[float, float | int]:
        spec = FORMULA_SPECS[self.active_mode]
        val_a = parse_float(a_var.get(), spec.param_a_label)
        if spec.param_b_is_int:
            val_b: float | int = parse_int(b_var.get(), spec.param_b_label, minimum=1)
        else:
            val_b = parse_float(b_var.get(), spec.param_b_label)
        return val_a, val_b

    def _compute_series(
        self, n_values: list[float], val_a: float, val_b: float | int
    ) -> list[float]:
        if self.active_mode == "vf":
            return calc_feed_rate_series(n_values, val_a, int(val_b))
        return calc_shaft_torque_series(n_values, val_a, float(val_b))

    def _compute_single(
        self, n_val: float, val_a: float, val_b: float | int
    ) -> float:
        if self.active_mode == "vf":
            return calc_feed_rate(val_a, int(val_b), n_val)
        return calc_shaft_torque(val_a, float(val_b), n_val)

    def _read_limit(self) -> float:
        spec = FORMULA_SPECS[self.active_mode]
        limit = parse_float(self.limit_var.get(), f"Limit [{spec.output_unit}]")
        if limit <= 0:
            raise ValueError("Bezpečnostný limit musí byť kladné číslo.")
        return limit

    # ------------------------------------------------------------------
    # Generovanie poľa, prepočet a operácie s poľom
    # ------------------------------------------------------------------
    def generate_and_calculate(self) -> None:
        try:
            count = parse_int(
                self.count_var.get(), "Počet prvkov", minimum=MIN_SERIES_COUNT
            )
            low = parse_float(self.low_var.get(), "n min [ot/min]")
            high = parse_float(self.high_var.get(), "n max [ot/min]")
            dist_key = DISTRIBUTION_KEY_BY_LABEL.get(
                self.distribution_var.get(), "uniform"
            )
            val_a, val_b = self._read_fixed_params(self.param_a_var, self.param_b_var)
            limit = self._read_limit()

            inputs = generate_speed_series(
                count=count, low=low, high=high, distribution=dist_key
            )
            outputs = self._compute_series(inputs, val_a, val_b)
        except ValueError as exc:
            messagebox.showerror("Chyba vstupu", str(exc), parent=self.root)
            return

        self._initial_input_values = list(inputs)
        self.input_values = inputs
        self.calculated_values = outputs
        self.order_state = "Náhodné"
        self.selected_index = None
        self._refresh_all(limit)

    def recalculate_current(self) -> None:
        if not self.input_values:
            self.generate_and_calculate()
            return
        try:
            val_a, val_b = self._read_fixed_params(self.param_a_var, self.param_b_var)
            limit = self._read_limit()
            outputs = self._compute_series(self.input_values, val_a, val_b)
        except ValueError as exc:
            messagebox.showerror("Chyba vstupu", str(exc), parent=self.root)
            return

        self.calculated_values = outputs
        self.single_a_var.set(self.param_a_var.get())
        self.single_b_var.set(self.param_b_var.get())
        self._refresh_all(limit)
        self.calculate_single_value()

    def apply_sort(self, descending: bool = False) -> None:
        if not self.input_values:
            return
        try:
            val_a, val_b = self._read_fixed_params(self.param_a_var, self.param_b_var)
            limit = self._read_limit()
            sorted_inputs = sort_series(self.input_values, descending=descending)
            outputs = self._compute_series(sorted_inputs, val_a, val_b)
        except ValueError as exc:
            messagebox.showerror("Chyba vstupu", str(exc), parent=self.root)
            return

        self.input_values = sorted_inputs
        self.calculated_values = outputs
        self.order_state = "Zoradené ↓" if descending else "Zoradené ↑"
        self.selected_index = None
        self._refresh_all(limit)

    def apply_sort_by_deviation(self) -> None:
        if not self.input_values:
            return
        try:
            val_a, val_b = self._read_fixed_params(self.param_a_var, self.param_b_var)
            limit = self._read_limit()
            reordered = sort_by_deviation_from_mean(self.input_values)
            outputs = self._compute_series(reordered, val_a, val_b)
        except ValueError as exc:
            messagebox.showerror("Chyba vstupu", str(exc), parent=self.root)
            return

        self.input_values = reordered
        self.calculated_values = outputs
        self.order_state = "Podľa odchýlky"
        self.selected_index = None
        self._refresh_all(limit)

    def restore_initial_order(self) -> None:
        if not self._initial_input_values:
            return
        try:
            val_a, val_b = self._read_fixed_params(self.param_a_var, self.param_b_var)
            limit = self._read_limit()
            restored = list(self._initial_input_values)
            outputs = self._compute_series(restored, val_a, val_b)
        except ValueError as exc:
            messagebox.showerror("Chyba vstupu", str(exc), parent=self.root)
            return

        self.input_values = restored
        self.calculated_values = outputs
        self.order_state = "Náhodné"
        self.selected_index = None
        self._refresh_all(limit)

    # ------------------------------------------------------------------
    # Výpočet pre ľubovoľné číslo (Karta A)
    # ------------------------------------------------------------------
    def _evaluate_single_inputs(
        self,
    ) -> tuple[float, float, float | int, float, float, str]:
        spec = FORMULA_SPECS[self.active_mode]
        n_val = parse_float(self.single_n_var.get(), "Otáčky n [ot/min]")
        val_a, val_b = self._read_fixed_params(self.single_a_var, self.single_b_var)
        limit = self._read_limit()
        result = self._compute_single(n_val, val_a, val_b)

        if self.active_mode == "vf":
            expr = (
                f"vf = {val_a:.3g} × {int(val_b)} × {n_val:.2f} "
                f"= {result:.2f} {spec.output_unit}"
            )
        else:
            expr = (
                f"Mk = (9550 × {val_a:.3g} × {float(val_b):.1f} / 100) / {n_val:.2f} "
                f"= {result:.2f} {spec.output_unit}"
            )
        return n_val, val_a, val_b, result, limit, expr

    def _apply_single_result(self, result: float, limit: float, expr: str) -> None:
        spec = FORMULA_SPECS[self.active_mode]
        self.single_expr_var.set(expr)
        self.single_result_var.set(f"{result:.2f} {spec.output_unit}")

        if result > limit:
            self.single_verdict_var.set(f"POZOR – nad limitom ({limit:.1f})")
            self.single_verdict_lbl.configure(
                bg=ACCENT_DANGER_SOFT, fg=ACCENT_DANGER
            )
        else:
            self.single_verdict_var.set("OK – v limite")
            self.single_verdict_lbl.configure(
                bg=ACCENT_PETROL_SOFT, fg=ACCENT_PETROL_HOVER
            )

    def calculate_single_value(self) -> None:
        try:
            _, _, _, result, limit, expr = self._evaluate_single_inputs()
        except ValueError as exc:
            messagebox.showerror("Chyba výpočtu", str(exc), parent=self.root)
            return
        self._apply_single_result(result, limit, expr)

    def append_single_to_series(self) -> None:
        spec = FORMULA_SPECS[self.active_mode]
        try:
            n_val, _, _, result, limit, expr = self._evaluate_single_inputs()
        except ValueError as exc:
            messagebox.showerror("Chyba pridania", str(exc), parent=self.root)
            return

        self._apply_single_result(result, limit, expr)
        self.input_values.append(round(n_val, 2))
        self.calculated_values.append(result)
        self._initial_input_values.append(round(n_val, 2))
        self.count_var.set(str(len(self.input_values)))
        self.selected_index = len(self.input_values) - 1
        self._refresh_all(limit)

        # Vyberieme novo pridaný riadok v tabuľke, ak je vo filtri viditeľný
        target_iid = str(self.selected_index)
        if self.tree.exists(target_iid):
            self._suppress_tree_select = True
            self.tree.selection_set(target_iid)
            self.tree.see(target_iid)
            self._suppress_tree_select = False

        self.selected_point_lbl.configure(
            text=(
                f"Pridaný bod #{self.selected_index + 1}: "
                f"n = {n_val:.2f}, {spec.output_symbol} = {result:.2f} {spec.output_unit}"
            )
        )

    # ------------------------------------------------------------------
    # Obnovenie štatistík, tabuľky a grafu
    # ------------------------------------------------------------------
    def _refresh_all(self, limit: float | None = None) -> None:
        if not self.input_values or not self.calculated_values:
            return
        if limit is None:
            try:
                limit = self._read_limit()
            except ValueError:
                limit = float(FORMULA_SPECS[self.active_mode].limit_default)

        in_stats = compute_series_stats(self.input_values)
        out_stats = compute_series_stats(self.calculated_values)
        _, exceed_count, exceed_pct = evaluate_threshold(self.calculated_values, limit)

        # Stavové čipy
        self.order_chip.configure(text=f"Poradie: {self.order_state}")
        self.count_chip.configure(text=f"Vzorky: {len(self.input_values)}")
        if exceed_count > 0:
            self.limit_chip.configure(
                text=f"Prekročenia: {exceed_count} ({exceed_pct:.1f} %)",
                bg=ACCENT_DANGER_SOFT,
                fg=ACCENT_DANGER,
            )
        else:
            self.limit_chip.configure(
                text=f"V limite (0 / {len(self.calculated_values)})",
                bg=ACCENT_PETROL_SOFT,
                fg=ACCENT_PETROL_HOVER,
            )

        # Štatistická matica
        for key in ("minimum", "maximum", "mean", "median", "std_dev"):
            self.stat_input_labels[key].configure(
                text=f"{getattr(in_stats, key):.2f}"
            )
            self.stat_output_labels[key].configure(
                text=f"{getattr(out_stats, key):.2f}"
            )
        self.stat_input_labels["quartiles"].configure(
            text=f"{in_stats.q1:.1f} / {in_stats.q3:.1f}"
        )
        self.stat_output_labels["quartiles"].configure(
            text=f"{out_stats.q1:.1f} / {out_stats.q3:.1f}"
        )

        self._populate_table(limit)
        self.redraw_chart(limit)

    def _populate_table(self, limit: float) -> None:
        self._suppress_tree_select = True
        for item in self.tree.get_children():
            self.tree.delete(item)

        rows: list[tuple[int, float, float, float, bool]] = []
        for idx, (inp, out) in enumerate(zip(self.input_values, self.calculated_values)):
            pct = (out / limit) * 100.0
            over = out > limit
            rows.append((idx, inp, out, pct, over))

        if self.table_filter == "over_limit":
            filtered = [r for r in rows if r[4]]
        elif self.table_filter == "within_limit":
            filtered = [r for r in rows if not r[4]]
        elif self.table_filter == "top_10":
            filtered = sorted(rows, key=lambda r: r[2], reverse=True)[:10]
        else:
            filtered = rows

        for pos, (orig_idx, inp, out, pct, over) in enumerate(filtered):
            tag = "over" if over else ("even" if pos % 2 == 0 else "odd")
            status_text = "Nad limitom" if over else "V limite"
            self.tree.insert(
                "",
                tk.END,
                iid=str(orig_idx),
                values=(
                    orig_idx + 1,
                    f"{inp:.2f}",
                    f"{out:.2f}",
                    f"{pct:.1f}%",
                    status_text,
                ),
                tags=(tag,),
            )

        self.table_count_lbl.configure(text=f"{len(filtered)} / {len(rows)}")
        if self.selected_index is not None and self.tree.exists(str(self.selected_index)):
            self.tree.selection_set(str(self.selected_index))
        self._suppress_tree_select = False

    def _on_tree_select(self, _event: tk.Event) -> None:
        if self._suppress_tree_select:
            return
        selection = self.tree.selection()
        if not selection:
            return
        orig_idx = int(selection[0])
        if 0 <= orig_idx < len(self.input_values):
            self.selected_index = orig_idx
            spec = FORMULA_SPECS[self.active_mode]
            inp = self.input_values[orig_idx]
            out = self.calculated_values[orig_idx]
            self.selected_point_lbl.configure(
                text=(
                    f"Vybraný bod #{orig_idx + 1}: "
                    f"n = {inp:.2f} {spec.input_unit}, "
                    f"{spec.output_symbol} = {out:.2f} {spec.output_unit}"
                )
            )
            self.redraw_chart()

    # ------------------------------------------------------------------
    # Ovládanie grafu a vykresľovanie
    # ------------------------------------------------------------------
    def _update_chart_mode_buttons(self) -> None:
        for key, btn in self.chart_mode_buttons.items():
            if key == self.chart_mode:
                self._set_button_palette(
                    btn, ACCENT_COPPER, ACCENT_COPPER_HOVER, TEXT_LIGHT
                )
            else:
                self._set_button_palette(btn, BG_CARD, BORDER_TAUPE, TEXT_INK)

    def _update_filter_buttons(self) -> None:
        for key, btn in self.filter_buttons.items():
            if key == self.table_filter:
                self._set_button_palette(
                    btn, ACCENT_PETROL, ACCENT_PETROL_HOVER, TEXT_LIGHT
                )
            else:
                self._set_button_palette(btn, BG_CARD, BORDER_TAUPE, TEXT_INK)

    def set_chart_mode(self, mode_key: str) -> None:
        self.chart_mode = mode_key
        self._update_chart_mode_buttons()
        self.redraw_chart()

    def set_table_filter(self, filter_key: str) -> None:
        self.table_filter = filter_key
        self._update_filter_buttons()
        try:
            limit = self._read_limit()
        except ValueError:
            limit = float(FORMULA_SPECS[self.active_mode].limit_default)
        self._populate_table(limit)

    def _on_dual_axis_toggle(self) -> None:
        if self.dual_axis_var.get():
            self.normalized_var.set(False)
        self.redraw_chart()

    def _on_normalized_toggle(self) -> None:
        if self.normalized_var.get():
            self.dual_axis_var.set(False)
        self.redraw_chart()

    @staticmethod
    def _normalize_to_percent(values: list[float]) -> list[float]:
        if not values:
            return []
        vmin = min(values)
        vmax = max(values)
        span = vmax - vmin
        if span <= 1e-12:
            return [50.0 for _ in values]
        return [((v - vmin) / span) * 100.0 for v in values]

    @staticmethod
    def _style_axis(ax: Any) -> None:
        ax.set_facecolor(BG_CARD)
        ax.tick_params(colors=TEXT_INK, labelsize=8)
        for spine in ("top", "right", "bottom", "left"):
            ax.spines[spine].set_color(BORDER_TAUPE)

    def redraw_chart(self, limit_override: float | None = None) -> None:
        if not self.input_values or not self.calculated_values:
            return
        spec = FORMULA_SPECS[self.active_mode]

        if limit_override is not None:
            limit = limit_override
        else:
            try:
                limit = self._read_limit()
            except ValueError:
                limit = float(spec.limit_default)

        x_idx = list(range(1, len(self.input_values) + 1))
        in_vals = self.input_values
        out_vals = self.calculated_values
        flags, _, _ = evaluate_threshold(out_vals, limit)
        normalized = self.normalized_var.get()
        dual_axis = self.dual_axis_var.get() and not normalized

        self.figure.clear()
        ax = self.figure.add_subplot(111)
        self._style_axis(ax)

        if self.chart_mode == "scatter_relation":
            self._draw_scatter_relation(ax, spec, in_vals, out_vals, flags, limit)
        elif self.chart_mode == "bar_curve":
            self._draw_bar_curve(
                ax, spec, x_idx, in_vals, out_vals, flags, limit, dual_axis, normalized
            )
        else:
            self._draw_line_compare(
                ax, spec, x_idx, in_vals, out_vals, flags, limit, dual_axis, normalized
            )

        self.figure.tight_layout(pad=1.6)
        self.canvas.draw_idle()

    def _create_comparison_target_axis(self, ax: Any, dual_axis: bool) -> Any:
        target_ax = ax.twinx() if dual_axis else ax
        if dual_axis:
            target_ax.tick_params(axis="y", colors=ACCENT_COPPER_HOVER, labelsize=8)
            target_ax.spines["top"].set_visible(False)
            target_ax.spines["right"].set_color(ACCENT_COPPER)
            target_ax.spines["left"].set_color(ACCENT_PETROL)
            ax.tick_params(axis="y", colors=ACCENT_PETROL_HOVER)
        return target_ax

    def _finalize_comparison_axes(
        self,
        ax: Any,
        target_ax: Any,
        spec: FormulaSpec,
        x_idx: list[int],
        plot_out: list[float],
        flags: list[bool],
        limit: float,
        dual_axis: bool,
        normalized: bool,
        handles: list[Any],
        title: str,
    ) -> None:
        if self.moving_avg_var.get():
            ma_vals = compute_moving_average(plot_out, window=5)
            handles.extend(
                target_ax.plot(
                    x_idx,
                    ma_vals,
                    color="#7C2D12",
                    linestyle="--",
                    linewidth=1.5,
                    label="Kĺzavý priemer (MA-5)",
                )
            )

        if self.show_limit_var.get() and not normalized:
            handles.append(
                target_ax.axhline(
                    limit,
                    color=ACCENT_DANGER,
                    linestyle=":",
                    linewidth=1.6,
                    label=f"Limit ({limit:.1f} {spec.output_unit})",
                )
            )

        over_x = [x for x, f in zip(x_idx, flags) if f]
        over_y = [y for y, f in zip(plot_out, flags) if f]
        if over_x:
            handles.append(
                target_ax.scatter(
                    over_x,
                    over_y,
                    color=ACCENT_DANGER,
                    s=38,
                    zorder=5,
                    label="Nad limitom",
                )
            )

        if self.selected_index is not None and 0 <= self.selected_index < len(x_idx):
            sx = x_idx[self.selected_index]
            sy = plot_out[self.selected_index]
            ax.axvline(sx, color=TEXT_INK, linestyle="-.", linewidth=1.0, alpha=0.6)
            target_ax.scatter(
                [sx],
                [sy],
                s=115,
                facecolors="none",
                edgecolors=TEXT_INK,
                linewidths=2.0,
                zorder=6,
            )

        ax.grid(True, linestyle="--", alpha=0.35, color=BORDER_TAUPE)
        ax.set_xlabel("Poradové číslo merania (#)", fontsize=9, color=TEXT_INK)
        if normalized:
            ax.set_ylabel("Normalizovaná hodnota [0–100 %]", fontsize=9, color=TEXT_INK)
        elif dual_axis:
            ax.set_ylabel(
                f"{spec.input_name} [{spec.input_unit}]",
                fontsize=9,
                color=ACCENT_PETROL_HOVER,
            )
            target_ax.set_ylabel(
                f"{spec.output_name} [{spec.output_unit}]",
                fontsize=9,
                color=ACCENT_COPPER_HOVER,
            )
        else:
            ax.set_ylabel(
                f"{spec.input_name} / {spec.output_name}", fontsize=9, color=TEXT_INK
            )

        ax.set_title(title, fontsize=10.5, fontweight="bold", color=TEXT_INK, pad=10)
        ax.legend(
            handles,
            [h.get_label() for h in handles],
            loc="upper left",
            fontsize=7.5,
            frameon=True,
            facecolor=BG_CARD,
            edgecolor=BORDER_TAUPE,
        )

    def _draw_line_compare(
        self,
        ax: Any,
        spec: FormulaSpec,
        x_idx: list[int],
        in_vals: list[float],
        out_vals: list[float],
        flags: list[bool],
        limit: float,
        dual_axis: bool,
        normalized: bool,
    ) -> None:
        plot_in = self._normalize_to_percent(in_vals) if normalized else in_vals
        plot_out = self._normalize_to_percent(out_vals) if normalized else out_vals
        in_unit = "%" if normalized else spec.input_unit
        out_unit = "%" if normalized else spec.output_unit

        l1 = ax.plot(
            x_idx,
            plot_in,
            color=ACCENT_PETROL,
            linewidth=1.8,
            marker="o",
            markersize=3.3,
            alpha=0.85,
            label=f"Pôvodné: {spec.input_name} [{in_unit}]",
        )

        target_ax = self._create_comparison_target_axis(ax, dual_axis)
        l2 = target_ax.plot(
            x_idx,
            plot_out,
            color=ACCENT_COPPER,
            linewidth=2.1,
            marker="s",
            markersize=3.4,
            label=f"Vypočítané: {spec.output_name} [{out_unit}]",
        )

        max_idx = int(np.argmax(plot_out))
        min_idx = int(np.argmin(plot_out))
        target_ax.annotate(
            f"Max: {out_vals[max_idx]:.1f}",
            xy=(x_idx[max_idx], plot_out[max_idx]),
            xytext=(0, 7),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
            fontweight="bold",
            color=ACCENT_COPPER_HOVER,
        )
        target_ax.annotate(
            f"Min: {out_vals[min_idx]:.1f}",
            xy=(x_idx[min_idx], plot_out[min_idx]),
            xytext=(0, -12),
            textcoords="offset points",
            ha="center",
            fontsize=7.5,
            fontweight="bold",
            color=TEXT_MUTED,
        )

        mode_suffix = (
            "normalizované 0–100 %"
            if normalized
            else ("dve osi Y" if dual_axis else "spoločná os Y")
        )
        self._finalize_comparison_axes(
            ax=ax,
            target_ax=target_ax,
            spec=spec,
            x_idx=x_idx,
            plot_out=plot_out,
            flags=flags,
            limit=limit,
            dual_axis=dual_axis,
            normalized=normalized,
            handles=list(l1) + list(l2),
            title=f"Porovnanie: {spec.input_name} vs. {spec.output_name} ({mode_suffix})",
        )

    def _draw_bar_curve(
        self,
        ax: Any,
        spec: FormulaSpec,
        x_idx: list[int],
        in_vals: list[float],
        out_vals: list[float],
        flags: list[bool],
        limit: float,
        dual_axis: bool,
        normalized: bool,
    ) -> None:
        plot_in = self._normalize_to_percent(in_vals) if normalized else in_vals
        plot_out = self._normalize_to_percent(out_vals) if normalized else out_vals
        in_unit = "%" if normalized else spec.input_unit
        out_unit = "%" if normalized else spec.output_unit

        bars = ax.bar(
            x_idx,
            plot_in,
            width=0.65,
            color=ACCENT_PETROL,
            alpha=0.32,
            edgecolor=ACCENT_PETROL,
            linewidth=0.6,
            label=f"Pôvodné: {spec.input_name} [{in_unit}]",
        )

        target_ax = self._create_comparison_target_axis(ax, dual_axis)
        curve = target_ax.plot(
            x_idx,
            plot_out,
            color=ACCENT_COPPER,
            linewidth=2.2,
            marker="o",
            markersize=3.6,
            label=f"Vypočítané: {spec.output_name} [{out_unit}]",
        )

        self._finalize_comparison_axes(
            ax=ax,
            target_ax=target_ax,
            spec=spec,
            x_idx=x_idx,
            plot_out=plot_out,
            flags=flags,
            limit=limit,
            dual_axis=dual_axis,
            normalized=normalized,
            handles=[bars, *curve],
            title=f"Stĺpcovo-krivkové porovnanie: {spec.input_name} a {spec.output_name}",
        )

    def _draw_scatter_relation(
        self,
        ax: Any,
        spec: FormulaSpec,
        in_vals: list[float],
        out_vals: list[float],
        flags: list[bool],
        limit: float,
    ) -> None:
        ok_x = [x for x, f in zip(in_vals, flags) if not f]
        ok_y = [y for y, f in zip(out_vals, flags) if not f]
        over_x = [x for x, f in zip(in_vals, flags) if f]
        over_y = [y for y, f in zip(out_vals, flags) if f]

        if ok_x:
            ax.scatter(
                ok_x,
                ok_y,
                color=ACCENT_PETROL,
                s=36,
                alpha=0.85,
                label=f"V limite: {spec.output_symbol}(n)",
            )
        if over_x:
            ax.scatter(
                over_x,
                over_y,
                color=ACCENT_DANGER,
                s=44,
                marker="D",
                label=f"Nad limitom (> {limit:.1f})",
            )

        # Teoretická krivka zoradená podľa n
        paired = sorted(zip(in_vals, out_vals), key=lambda p: p[0])
        ax.plot(
            [p[0] for p in paired],
            [p[1] for p in paired],
            color=ACCENT_COPPER,
            linewidth=1.9,
            alpha=0.9,
            label=f"Funkčná krivka {spec.equation.split('  ')[0]}",
        )

        if self.show_limit_var.get():
            ax.axhline(
                limit,
                color=ACCENT_DANGER,
                linestyle=":",
                linewidth=1.6,
                label=f"Limit ({limit:.1f} {spec.output_unit})",
            )

        if self.selected_index is not None and 0 <= self.selected_index < len(in_vals):
            sx = in_vals[self.selected_index]
            sy = out_vals[self.selected_index]
            ax.axvline(sx, color=TEXT_INK, linestyle="-.", linewidth=1.0, alpha=0.6)
            ax.axhline(sy, color=TEXT_INK, linestyle="-.", linewidth=1.0, alpha=0.45)
            ax.scatter(
                [sx],
                [sy],
                s=125,
                facecolors="none",
                edgecolors=TEXT_INK,
                linewidths=2.1,
                zorder=6,
                label=f"Vybraný bod #{self.selected_index + 1}",
            )

        ax.grid(True, linestyle="--", alpha=0.35, color=BORDER_TAUPE)
        ax.set_xlabel(
            f"Pôvodné hodnoty: {spec.input_name} [{spec.input_unit}]",
            fontsize=9,
            color=ACCENT_PETROL_HOVER,
        )
        ax.set_ylabel(
            f"Vypočítané hodnoty: {spec.output_name} [{spec.output_unit}]",
            fontsize=9,
            color=ACCENT_COPPER_HOVER,
        )
        ax.set_title(
            f"Závislosť {spec.output_symbol} = f({spec.input_name}) — pôvodné vs. vypočítané",
            fontsize=10.5,
            fontweight="bold",
            color=TEXT_INK,
            pad=10,
        )
        ax.legend(
            loc="best",
            fontsize=7.5,
            frameon=True,
            facecolor=BG_CARD,
            edgecolor=BORDER_TAUPE,
        )

    # ------------------------------------------------------------------
    # Export dát a grafu
    # ------------------------------------------------------------------
    def _build_params_summary(self) -> str:
        spec = FORMULA_SPECS[self.active_mode]
        return (
            f"{spec.param_a_label}={self.param_a_var.get()}, "
            f"{spec.param_b_label}={self.param_b_var.get()}, "
            f"Poradie={self.order_state}"
        )

    def export_txt_dialog(self) -> None:
        if not self.input_values or not self.calculated_values:
            return
        spec = FORMULA_SPECS[self.active_mode]
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportovať technickú správu (TXT)",
            defaultextension=".txt",
            initialfile=f"sprava_{spec.key}.txt",
            filetypes=[("Textový súbor", "*.txt"), ("Všetky súbory", "*.*")],
        )
        if not path:
            return
        try:
            limit = self._read_limit()
            export_report_text(
                path=path,
                formula_title=spec.title,
                formula_expr=spec.equation,
                params_summary=self._build_params_summary(),
                inputs=self.input_values,
                outputs=self.calculated_values,
                input_label=f"{spec.input_name} [{spec.input_unit}]",
                output_label=f"{spec.output_symbol} [{spec.output_unit}]",
                limit=limit,
            )
        except Exception as exc:
            messagebox.showerror("Chyba exportu TXT", str(exc), parent=self.root)
            return
        messagebox.showinfo(
            "Export dokončený",
            f"Technická správa bola uložená do:\n{path}",
            parent=self.root,
        )

    def export_json_dialog(self) -> None:
        if not self.input_values or not self.calculated_values:
            return
        spec = FORMULA_SPECS[self.active_mode]
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportovať dáta a štatistiku (JSON)",
            defaultextension=".json",
            initialfile=f"data_{spec.key}.json",
            filetypes=[("JSON súbor", "*.json"), ("Všetky súbory", "*.*")],
        )
        if not path:
            return
        try:
            limit = self._read_limit()
            in_stats = compute_series_stats(self.input_values)
            out_stats = compute_series_stats(self.calculated_values)
            metadata = {
                "author": "Artem Lavrishko",
                "formula_key": spec.key,
                "formula_title": spec.title,
                "equation": spec.equation,
                "param_a": self.param_a_var.get(),
                "param_b": self.param_b_var.get(),
                "limit": limit,
                "order_state": self.order_state,
            }
            export_report_json(
                path=path,
                metadata=metadata,
                inputs=self.input_values,
                outputs=self.calculated_values,
                input_stats=in_stats,
                output_stats=out_stats,
            )
        except Exception as exc:
            messagebox.showerror("Chyba exportu JSON", str(exc), parent=self.root)
            return
        messagebox.showinfo(
            "Export dokončený",
            f"JSON dáta boli uložené do:\n{path}",
            parent=self.root,
        )

    def save_chart_png(self) -> None:
        spec = FORMULA_SPECS[self.active_mode]
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Uložiť porovnávací graf (PNG)",
            defaultextension=".png",
            initialfile=f"graf_{spec.key}.png",
            filetypes=[("PNG obrázok", "*.png"), ("Všetky súbory", "*.*")],
        )
        if not path:
            return
        try:
            self.figure.savefig(path, dpi=180, facecolor=BG_CARD)
        except Exception as exc:
            messagebox.showerror("Chyba uloženia PNG", str(exc), parent=self.root)
            return
        messagebox.showinfo(
            "Graf uložený",
            f"Obrázok grafu bol uložený do:\n{path}",
            parent=self.root,
        )
