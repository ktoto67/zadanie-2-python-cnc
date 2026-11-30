"""Jednotkové a integračné GUI testy pre projekt Artema Lavrishka."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import tkinter as tk
import unittest

from cnc_engine import (
    DRIVE_PRESETS,
    MILLING_TOOL_PRESETS,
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
from studio_app import CncTorqueFeedStudio


class TestCncEngine(unittest.TestCase):
    """Testy výpočtového jadra, generovania poľa a exportu."""

    def test_calc_feed_rate_exact_and_series(self) -> None:
        self.assertAlmostEqual(calc_feed_rate(0.08, 4, 2500.0), 800.0, places=6)
        series = calc_feed_rate_series([1000.0, 2000.0, 2500.0], fz=0.08, z=4)
        self.assertEqual(series, [320.0, 640.0, 800.0])

        with self.assertRaises(ValueError):
            calc_feed_rate(0.0, 4, 1000.0)
        with self.assertRaises(ValueError):
            calc_feed_rate(0.08, 0, 1000.0)
        with self.assertRaises(ValueError):
            calc_feed_rate(0.08, 4, -50.0)

    def test_calc_shaft_torque_exact_and_validation(self) -> None:
        expected = (9550.0 * 7.5 * 0.88) / 1500.0
        self.assertAlmostEqual(expected, 42.02, places=6)
        self.assertAlmostEqual(
            calc_shaft_torque(7.5, 88.0, 1500.0), 42.02, places=6
        )
        series = calc_shaft_torque_series([1000.0, 1500.0], 7.5, 88.0)
        self.assertAlmostEqual(series[0], 63.03, places=6)
        self.assertAlmostEqual(series[1], 42.02, places=6)

        with self.assertRaises(ValueError):
            calc_shaft_torque(7.5, 88.0, 0.0)
        with self.assertRaises(ValueError):
            calc_shaft_torque(7.5, 105.0, 1200.0)
        with self.assertRaises(ValueError):
            calc_shaft_torque(-2.0, 88.0, 1200.0)

    def test_generate_speed_series_distributions(self) -> None:
        for dist in ("uniform", "normal", "stepped"):
            values = generate_speed_series(
                count=60, low=300.0, high=3000.0, distribution=dist, seed=42
            )
            self.assertEqual(len(values), 60)
            self.assertTrue(all(300.0 <= v <= 3000.0 for v in values))
            if dist == "stepped":
                self.assertTrue(all(abs(v % 25.0) < 1e-6 for v in values))

        with self.assertRaises(ValueError):
            generate_speed_series(count=49, low=300.0, high=3000.0)
        with self.assertRaises(ValueError):
            generate_speed_series(count=50, low=3000.0, high=300.0)
        with self.assertRaises(ValueError):
            generate_speed_series(count=50, low=300.0, high=3000.0, distribution="bad")

    def test_array_operations_and_statistics(self) -> None:
        raw = [100.0, 400.0, 200.0, 300.0, 500.0]
        self.assertEqual(sort_series(raw, descending=False), [100.0, 200.0, 300.0, 400.0, 500.0])
        self.assertEqual(sort_series(raw, descending=True), [500.0, 400.0, 300.0, 200.0, 100.0])

        by_dev = sort_by_deviation_from_mean(raw)
        self.assertEqual(by_dev[0], 300.0)
        self.assertEqual(len(by_dev), len(raw))

        ma = compute_moving_average(raw, window=3)
        self.assertEqual(len(ma), len(raw))
        self.assertAlmostEqual(ma[0], 250.0, places=6)
        self.assertAlmostEqual(ma[2], 300.0, places=6)

        stats = compute_series_stats(raw)
        self.assertEqual(stats.count, 5)
        self.assertAlmostEqual(stats.minimum, 100.0)
        self.assertAlmostEqual(stats.maximum, 500.0)
        self.assertAlmostEqual(stats.mean, 300.0)
        self.assertAlmostEqual(stats.median, 300.0)
        self.assertAlmostEqual(stats.value_range, 400.0)
        self.assertGreater(stats.std_dev, 0.0)
        self.assertLessEqual(stats.q1, stats.median)
        self.assertGreaterEqual(stats.q3, stats.median)
        self.assertGreaterEqual(stats.p95, stats.q3)

        flags, over_cnt, pct = evaluate_threshold(raw, limit=350.0)
        self.assertEqual(flags, [False, True, False, False, True])
        self.assertEqual(over_cnt, 2)
        self.assertAlmostEqual(pct, 40.0)

    def test_parsers_and_presets(self) -> None:
        self.assertAlmostEqual(parse_float("0,08", "fz"), 0.08)
        self.assertEqual(parse_int("64", "počet", minimum=50), 64)
        self.assertGreaterEqual(len(MILLING_TOOL_PRESETS), 5)
        self.assertGreaterEqual(len(DRIVE_PRESETS), 5)
        with self.assertRaises(ValueError):
            parse_int("49", "počet", minimum=50)

    def test_exports_txt_and_json(self) -> None:
        inputs = generate_speed_series(count=50, low=400.0, high=2400.0, seed=7)
        outputs = calc_feed_rate_series(inputs, 0.08, 4)
        in_stats = compute_series_stats(inputs)
        out_stats = compute_series_stats(outputs)

        with tempfile.TemporaryDirectory() as tmpdir:
            txt_path = Path(tmpdir) / "report.txt"
            json_path = Path(tmpdir) / "report.json"

            export_report_text(
                path=txt_path,
                formula_title="Posuv CNC (vf)",
                formula_expr="vf = fz × z × n [mm/min]",
                params_summary="fz=0.08, z=4",
                inputs=inputs,
                outputs=outputs,
                input_label="n [ot/min]",
                output_label="vf [mm/min]",
                limit=500.0,
            )
            txt_content = txt_path.read_text(encoding="utf-8")
            self.assertIn("Artem Lavrishko", txt_content)
            self.assertIn("TABUĽKA HODNÔT", txt_content)

            export_report_json(
                path=json_path,
                metadata={"author": "Artem Lavrishko", "formula": "vf"},
                inputs=inputs,
                outputs=outputs,
                input_stats=in_stats,
                output_stats=out_stats,
            )
            parsed = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["metadata"]["author"], "Artem Lavrishko")
            self.assertEqual(len(parsed["records"]), 50)
            self.assertAlmostEqual(parsed["statistics"]["output"]["mean"], out_stats.mean)


class TestCncStudioGui(unittest.TestCase):
    """Integračné testy Tkinter aplikácie CncTorqueFeedStudio."""

    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = CncTorqueFeedStudio(self.root)

    def tearDown(self) -> None:
        self.root.destroy()

    def test_initial_state_and_mode_switching(self) -> None:
        self.assertGreaterEqual(len(self.app.input_values), 50)
        self.assertEqual(len(self.app.input_values), len(self.app.calculated_values))
        self.assertEqual(self.app.active_mode, "vf")

        self.app.switch_mode("mk")
        self.assertEqual(self.app.active_mode, "mk")
        self.assertGreaterEqual(len(self.app.input_values), 50)
        self.assertIn("Mk", self.app.formula_eq_lbl.cget("text"))

    def test_sorting_deviation_and_restore(self) -> None:
        initial = list(self.app.input_values)
        self.app.apply_sort(descending=False)
        self.assertEqual(self.app.input_values, sorted(initial))

        self.app.apply_sort(descending=True)
        self.assertEqual(self.app.input_values, sorted(initial, reverse=True))

        self.app.apply_sort_by_deviation()
        self.assertEqual(self.app.order_state, "Podľa odchýlky")
        self.assertEqual(len(self.app.input_values), len(initial))

        self.app.restore_initial_order()
        self.assertEqual(self.app.input_values, initial)
        self.assertEqual(self.app.order_state, "Náhodné")

    def test_single_calculation_and_append_to_series(self) -> None:
        self.app.switch_mode("vf")
        before_len = len(self.app.input_values)
        self.app.single_n_var.set("2500")
        self.app.single_a_var.set("0.08")
        self.app.single_b_var.set("4")
        self.app.calculate_single_value()
        self.assertIn("800.00 mm/min", self.app.single_result_var.get())

        self.app.append_single_to_series()
        self.assertEqual(len(self.app.input_values), before_len + 1)
        self.assertAlmostEqual(self.app.input_values[-1], 2500.0)
        self.assertAlmostEqual(self.app.calculated_values[-1], 800.0)
        self.assertEqual(self.app.selected_index, before_len)

    def test_chart_modes_toggles_and_table_filters(self) -> None:
        for mode_key in ("line_compare", "bar_curve", "scatter_relation"):
            self.app.set_chart_mode(mode_key)
            self.assertEqual(self.app.chart_mode, mode_key)

        self.app.normalized_var.set(True)
        self.app._on_normalized_toggle()
        self.assertFalse(self.app.dual_axis_var.get())

        self.app.dual_axis_var.set(True)
        self.app._on_dual_axis_toggle()
        self.assertFalse(self.app.normalized_var.get())

        self.app.moving_avg_var.set(False)
        self.app.show_limit_var.set(False)
        self.app.redraw_chart()

        for fkey in ("all", "over_limit", "within_limit", "top_10"):
            self.app.set_table_filter(fkey)
            self.assertEqual(self.app.table_filter, fkey)

        # Výber riadka v tabuľke zvýrazní bod na grafe
        self.app.set_table_filter("all")
        first_item = self.app.tree.get_children()[0]
        self.app.tree.selection_set(first_item)
        self.app._on_tree_select(tk.Event())
        self.assertEqual(self.app.selected_index, int(first_item))


if __name__ == "__main__":
    unittest.main()
