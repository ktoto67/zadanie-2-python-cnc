"""Výpočtové jadro pre CNC Posuv & Krútiaci moment Studio (Artem Lavrishko)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np

MIN_SERIES_COUNT = 50

MILLING_TOOL_PRESETS: dict[str, tuple[float, int]] = {
    "Hrubovacia fréza Ø16 (z=4, fz=0.10)": (0.10, 4),
    "Dokončovacia fréza Ø10 (z=6, fz=0.05)": (0.05, 6),
    "Fréza na hliník Ø12 (z=3, fz=0.12)": (0.12, 3),
    "Čelná frézovacia hlava Ø63 (z=8, fz=0.15)": (0.15, 8),
    "Mikrofréza Ø4 (z=2, fz=0.03)": (0.03, 2),
}

DRIVE_PRESETS: dict[str, tuple[float, float]] = {
    "Hlavné CNC vreteno (11 kW, 88 %)": (11.0, 88.0),
    "Elektromotor s prevodovkou (5.5 kW, 85 %)": (5.5, 85.0),
    "Ťažký priemyselný pohon (22 kW, 92 %)": (22.0, 92.0),
    "Kompaktný servopohon (2.2 kW, 94 %)": (2.2, 94.0),
    "Sústružnícky pohon (7.5 kW, 86 %)": (7.5, 86.0),
}

DISTRIBUTION_LABELS: dict[str, str] = {
    "uniform": "Rovnomerné",
    "normal": "Normálne",
    "stepped": "CNC stupne",
}


@dataclass(frozen=True)
class SeriesStats:
    """Štatistický súhrn číselného poľa."""

    count: int
    minimum: float
    maximum: float
    mean: float
    median: float
    std_dev: float
    q1: float
    q3: float
    p95: float
    value_range: float


def parse_float(raw: str, field_name: str) -> float:
    """Prevedie reťazec na konečné reálne číslo s podporou čiarky aj bodky."""
    text = raw.strip().replace(" ", "").replace(",", ".")
    if not text:
        raise ValueError(f"Pole „{field_name}“ nesmie byť prázdne.")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(
            f"Pole „{field_name}“ musí obsahovať platné číslo (zadané: {raw!r})."
        ) from exc
    if not math.isfinite(value):
        raise ValueError(f"Pole „{field_name}“ musí obsahovať konečné číslo.")
    return value


def parse_int(raw: str, field_name: str, minimum: int = 1) -> int:
    """Prevedie reťazec na celé číslo a overí dolnú hranicu."""
    text = raw.strip().replace(" ", "")
    if not text:
        raise ValueError(f"Pole „{field_name}“ nesmie byť prázdne.")
    try:
        value = int(text)
    except ValueError as exc:
        raise ValueError(
            f"Pole „{field_name}“ musí obsahovať celé číslo (zadané: {raw!r})."
        ) from exc
    if value < minimum:
        raise ValueError(f"Pole „{field_name}“ musí byť minimálne {minimum}.")
    return value


def calc_feed_rate(fz: float, z: int, n: float) -> float:
    """Vypočíta posuvovú rýchlosť CNC frézy: vf = fz * z * n [mm/min]."""
    if not math.isfinite(fz) or fz <= 0:
        raise ValueError("Posuv na zub fz [mm/zub] musí byť kladné číslo.")
    if isinstance(z, bool) or not isinstance(z, int) or z < 1:
        raise ValueError("Počet zubov z musí byť celé číslo >= 1.")
    if not math.isfinite(n) or n < 0:
        raise ValueError("Otáčky vretena n [ot/min] nesmú byť záporné.")
    return float(fz * z * n)


def calc_feed_rate_series(
    n_values: Sequence[float], fz: float, z: int
) -> list[float]:
    """Vypočíta posuvovú rýchlosť vf pre celé pole otáčok n."""
    return [calc_feed_rate(fz, z, n) for n in n_values]


def calc_shaft_torque(power_kw: float, efficiency_pct: float, n: float) -> float:
    """Vypočíta krútiaci moment hriadeľa: Mk = (9550 * P * η / 100) / n [N·m]."""
    if not math.isfinite(power_kw) or power_kw <= 0:
        raise ValueError("Výkon P [kW] musí byť kladné číslo.")
    if not math.isfinite(efficiency_pct) or efficiency_pct <= 0 or efficiency_pct > 100:
        raise ValueError("Účinnosť η [%] musí byť v intervale (0, 100].")
    if not math.isfinite(n) or n <= 0:
        raise ValueError("Otáčky hriadeľa n [ot/min] musia byť väčšie ako 0.")
    return float((9550.0 * power_kw * (efficiency_pct / 100.0)) / n)


def calc_shaft_torque_series(
    n_values: Sequence[float], power_kw: float, efficiency_pct: float
) -> list[float]:
    """Vypočíta krútiaci moment Mk pre celé pole otáčok n."""
    return [calc_shaft_torque(power_kw, efficiency_pct, n) for n in n_values]


def generate_speed_series(
    count: int = 64,
    low: float = 500.0,
    high: float = 6000.0,
    distribution: str = "uniform",
    seed: int | None = None,
) -> list[float]:
    """Vygeneruje pole náhodných otáčok s minimálne 50 prvkami."""
    if isinstance(count, bool) or not isinstance(count, int) or count < MIN_SERIES_COUNT:
        raise ValueError(
            f"Počet hodnôt v poli musí byť minimálne {MIN_SERIES_COUNT}."
        )
    if not math.isfinite(low) or not math.isfinite(high) or low <= 0 or high <= low:
        raise ValueError(
            "Dolná hranica n min musí byť > 0 a menšia než horná hranica n max."
        )

    rng = np.random.default_rng(seed)

    if distribution == "uniform":
        raw = rng.uniform(low, high, size=count)
    elif distribution == "normal":
        center = (low + high) / 2.0
        sigma = (high - low) / 5.0
        raw = np.clip(rng.normal(center, sigma, size=count), low, high)
    elif distribution == "stepped":
        first_step = math.ceil(low / 25.0) * 25.0
        last_step = math.floor(high / 25.0) * 25.0
        if first_step <= last_step:
            steps = np.arange(first_step, last_step + 1e-9, 25.0)
            raw = rng.choice(steps, size=count)
        else:
            raw = np.clip(np.round(rng.uniform(low, high, size=count) / 25.0) * 25.0, low, high)
    else:
        raise ValueError(
            f"Neznáme rozdelenie hodnôt: {distribution!r}. "
            "Povolené sú: 'uniform', 'normal', 'stepped'."
        )

    return [round(float(val), 2) for val in raw]


def sort_series(values: Sequence[float], descending: bool = False) -> list[float]:
    """Zoradí číselné pole vzostupne alebo zostupne bez zmeny pôvodného zoznamu."""
    return sorted((float(v) for v in values), reverse=descending)


def sort_by_deviation_from_mean(values: Sequence[float]) -> list[float]:
    """Zoradí hodnoty podľa absolútnej odchýlky od aritmetického priemeru vzostupne."""
    if not values:
        return []
    mean_val = float(np.mean(np.asarray(values, dtype=float)))
    return sorted((float(v) for v in values), key=lambda x: abs(x - mean_val))


def compute_moving_average(values: Sequence[float], window: int = 5) -> list[float]:
    """Vypočíta centrovaný kĺzavý priemer rovnakej dĺžky s okrajovým rozšírením."""
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("Okno kĺzavého priemeru musí byť celé číslo >= 1.")
    if not values:
        return []
    arr = np.asarray(values, dtype=float)
    n = len(arr)
    if window == 1 or n == 1:
        return [float(v) for v in arr]

    half_left = (window - 1) // 2
    half_right = window - 1 - half_left
    result: list[float] = []
    for idx in range(n):
        start = max(0, idx - half_left)
        end = min(n, idx + half_right + 1)
        result.append(float(np.mean(arr[start:end])))
    return result


def compute_series_stats(values: Sequence[float]) -> SeriesStats:
    """Vypočíta detailné štatistické ukazovatele pre neprázdne pole hodnôt."""
    if not values:
        raise ValueError("Štatistiku nemožno vypočítať z prázdneho poľa.")
    arr = np.asarray(values, dtype=float)
    minimum = float(np.min(arr))
    maximum = float(np.max(arr))
    return SeriesStats(
        count=int(arr.size),
        minimum=minimum,
        maximum=maximum,
        mean=float(np.mean(arr)),
        median=float(np.median(arr)),
        std_dev=float(np.std(arr, ddof=0)),
        q1=float(np.percentile(arr, 25)),
        q3=float(np.percentile(arr, 75)),
        p95=float(np.percentile(arr, 95)),
        value_range=maximum - minimum,
    )


def evaluate_threshold(
    values: Sequence[float], limit: float
) -> tuple[list[bool], int, float]:
    """Vyhodnotí prekročenia zadaného bezpečnostného limitu nad každým prvkom."""
    if not math.isfinite(limit) or limit <= 0:
        raise ValueError("Bezpečnostný limit musí byť kladné konečné číslo.")
    flags = [float(v) > limit for v in values]
    exceed_count = sum(1 for flagged in flags if flagged)
    pct = (exceed_count / len(values) * 100.0) if values else 0.0
    return flags, exceed_count, pct


def export_report_text(
    path: str | Path,
    formula_title: str,
    formula_expr: str,
    params_summary: str,
    inputs: Sequence[float],
    outputs: Sequence[float],
    input_label: str,
    output_label: str,
    limit: float,
) -> None:
    """Zapíše štruktúrovanú technickú správu v slovenčine do súboru .txt."""
    if len(inputs) != len(outputs):
        raise ValueError("Vstupné a vypočítané pole musia mať rovnakú dĺžku.")

    in_stats = compute_series_stats(inputs)
    out_stats = compute_series_stats(outputs)
    flags, exceed_count, exceed_pct = evaluate_threshold(outputs, limit)

    lines = [
        "========================================================================",
        "CNC POSUV & KRÚTIACI MOMENT STUDIO — TECHNICKÁ SPRÁVA",
        "Autor riešenia: Artem Lavrishko | Zadanie 2 – Python",
        f"Vygenerované: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "========================================================================",
        f"Vzorec:     {formula_title}",
        f"Rovnica:    {formula_expr}",
        f"Parametre:  {params_summary}",
        f"Limit:      {limit:.2f} (prekročenia: {exceed_count} z {len(outputs)}, {exceed_pct:.1f} %)",
        "",
        "--- ŠTATISTICKÝ SÚHRN ---",
        f"{'Ukazovateľ':<18} {input_label:>22} {output_label:>24}",
        "-" * 68,
        f"{'Počet':<18} {in_stats.count:>22d} {out_stats.count:>24d}",
        f"{'Minimum':<18} {in_stats.minimum:>22.2f} {out_stats.minimum:>24.2f}",
        f"{'Maximum':<18} {in_stats.maximum:>22.2f} {out_stats.maximum:>24.2f}",
        f"{'Priemer':<18} {in_stats.mean:>22.2f} {out_stats.mean:>24.2f}",
        f"{'Medián':<18} {in_stats.median:>22.2f} {out_stats.median:>24.2f}",
        f"{'Std. odch. (σ)':<18} {in_stats.std_dev:>22.2f} {out_stats.std_dev:>24.2f}",
        f"{'Kvartil Q1':<18} {in_stats.q1:>22.2f} {out_stats.q1:>24.2f}",
        f"{'Kvartil Q3':<18} {in_stats.q3:>22.2f} {out_stats.q3:>24.2f}",
        f"{'Percentil P95':<18} {in_stats.p95:>22.2f} {out_stats.p95:>24.2f}",
        "",
        "--- TABUĽKA HODNÔT ---",
        f"{'#':>4}  {input_label:>18}  {output_label:>20}  {'% limitu':>10}  {'Stav':<14}",
        "-" * 72,
    ]

    for idx, (inp, out, over) in enumerate(zip(inputs, outputs, flags), start=1):
        ratio = (out / limit) * 100.0
        status = "NAD LIMITOM" if over else "OK"
        lines.append(
            f"{idx:>4}  {inp:>18.2f}  {out:>20.2f}  {ratio:>9.1f}%  {status:<14}"
        )

    target = Path(path)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_report_json(
    path: str | Path,
    metadata: dict[str, Any],
    inputs: Sequence[float],
    outputs: Sequence[float],
    input_stats: SeriesStats,
    output_stats: SeriesStats,
) -> None:
    """Uloží kompletný dátový súbor, metadáta a štatistiky do formátu JSON."""
    if len(inputs) != len(outputs):
        raise ValueError("Vstupné a vypočítané pole musia mať rovnakú dĺžku.")

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "metadata": metadata,
        "statistics": {
            "input": asdict(input_stats),
            "output": asdict(output_stats),
        },
        "records": [
            {"index": idx, "input": float(inp), "output": float(out)}
            for idx, (inp, out) in enumerate(zip(inputs, outputs), start=1)
        ],
    }

    target = Path(path)
    target.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
