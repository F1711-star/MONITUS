#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the MONITUS Command Center presentation layer.

These tests use the real synthetic scenarios and the existing detection
engines. They do not start a Streamlit server and do not modify artifacts.
"""

from __future__ import annotations

import unittest
from collections import Counter

from demo.dashboard import (
    HOSPITALS,
    STATUS_META,
    compute_scenario,
    flagged_frame,
    hedera_evidence_for_date,
    hospital_frame,
    human_status,
    scenario_path,
    summarize,
    timeseries_figure,
)


class TestCommandCenterData(unittest.TestCase):
    """The dashboard must display the real pipeline output unchanged."""

    def test_scenario_counts_match_real_pipeline(self):
        expected = {
            "normal": {
                "flags": {"HOSP_TUN": 0, "HOSP_SOU": 0, "HOSP_SFX": 0},
                "regional": 0,
                "statuses": {},
            },
            "regional_outbreak": {
                "flags": {"HOSP_TUN": 9, "HOSP_SOU": 10, "HOSP_SFX": 0},
                "regional": 9,
                "statuses": {
                    "REGIONAL_SIGNAL_REQUIRES_REVIEW": 8,
                    "REGIONAL_SIGNAL_UNCONFIRMED": 1,
                    "ISOLATED_ANOMALY": 1,
                },
            },
            "reporting_error": {
                "flags": {"HOSP_TUN": 1, "HOSP_SOU": 0, "HOSP_SFX": 0},
                "regional": 0,
                "statuses": {"ISOLATED_ANOMALY": 1},
            },
        }
        for name, values in expected.items():
            with self.subTest(scenario=name):
                data = compute_scenario(name)
                self.assertTrue(data["available"])
                self.assertEqual(set(data["individual"]), set(HOSPITALS))
                for hid in HOSPITALS:
                    self.assertEqual(len(data["individual"][hid]), 69)
                actual_flags = {
                    hid: sum(1 for row in rows if row["anomaly_flag"])
                    for hid, rows in data["individual"].items()
                }
                self.assertEqual(actual_flags, values["flags"])
                actual_regional = sum(
                    1 for item in data["regional_reports"] if item["regional_signal"]
                )
                self.assertEqual(actual_regional, values["regional"])
                self.assertEqual(
                    dict(Counter(a["status"] for a in data["assessments"])),
                    values["statuses"],
                )

    def test_summary_derives_counts_from_assessments(self):
        for name in ("normal", "regional_outbreak", "reporting_error"):
            with self.subTest(scenario=name):
                data = compute_scenario(name)
                summary = summarize(data)
                counts = Counter(a["status"] for a in data["assessments"])
                self.assertEqual(summary["review_required"], counts["REGIONAL_SIGNAL_REQUIRES_REVIEW"])
                self.assertEqual(summary["unconfirmed"], counts["REGIONAL_SIGNAL_UNCONFIRMED"])
                self.assertEqual(summary["isolated"], counts["ISOLATED_ANOMALY"])
                self.assertEqual(summary["evaluated_days"], 69)
                self.assertEqual(summary["sites"], 3)
        normal_summary = summarize(compute_scenario("normal"))
        self.assertIsNone(normal_summary["priority"])
        self.assertEqual(normal_summary["total_flags"], 0)

    def test_flagged_table_excludes_normal_dates(self):
        assessments = compute_scenario("regional_outbreak")["assessments"]
        table = flagged_frame(assessments)
        self.assertEqual(len(table), 10)
        self.assertFalse((table["Status"] == "Normal").any())
        self.assertTrue((table["Status"] == "Review required").any())

    def test_reporting_error_is_isolated_not_regional(self):
        summary = summarize(compute_scenario("reporting_error"))
        self.assertEqual(summary["regional_days"], 0)
        self.assertEqual(summary["isolated"], 1)
        self.assertEqual(summary["review_required"], 0)
        self.assertEqual(summary["priority"]["status"], "ISOLATED_ANOMALY")


class TestCommandCenterPresentation(unittest.TestCase):
    """Presentation helpers must stay faithful to the underlying numbers."""

    def test_hospital_frame_keeps_real_dates_and_counts(self):
        data = compute_scenario("regional_outbreak")
        source = data["individual"]["HOSP_TUN"]
        frame = hospital_frame(data["individual"], "HOSP_TUN")
        self.assertEqual(len(frame), len(source))
        self.assertEqual(
            list(frame["date"].dt.strftime("%Y-%m-%d")),
            [row["date"] for row in source],
        )
        self.assertEqual(
            list(frame["observed_cases"]),
            [row["observed_cases"] for row in source],
        )

    def test_timeseries_markers_match_flag_count(self):
        data = compute_scenario("regional_outbreak")
        frame = hospital_frame(data["individual"], "HOSP_TUN")
        figure = timeseries_figure(frame, "HOSP_TUN", "Tunis")
        self.assertEqual(len(figure.data), 3)
        marker_trace = figure.data[2]
        self.assertEqual(len(marker_trace.x), 9)
        self.assertEqual(
            [str(value)[:10] for value in marker_trace.x],
            list(frame[frame["anomaly_flag"] == True]["date"].dt.strftime("%Y-%m-%d")),  # noqa: E712
        )

    def test_empty_frame_produces_safe_figure(self):
        figure = timeseries_figure(hospital_frame({}, "HOSP_TUN"), "HOSP_TUN", "Tunis")
        self.assertEqual(len(figure.data), 0)
        self.assertTrue(figure.layout.annotations)

    def test_status_labels_are_human_readable(self):
        self.assertEqual(len(STATUS_META), 4)
        for status in STATUS_META:
            label, tone = human_status(status)
            self.assertNotIn("_", label)
            self.assertTrue(label)
            self.assertIn(tone, {"critical", "warning", "info", "ok"})

    def test_hedera_boundary_never_fabricates_evidence(self):
        for date_value in ("2024-01-01", "regional_outbreak", ""):
            self.assertIsNone(hedera_evidence_for_date(date_value))

    def test_unknown_scenario_is_rejected(self):
        with self.assertRaises(ValueError):
            scenario_path("unknown")
        self.assertTrue(scenario_path("normal").name == "normal.csv")


if __name__ == "__main__":
    unittest.main()
