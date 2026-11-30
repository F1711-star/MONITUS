#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Focused tests for the CHAHD-07 demonstration upgrades.

All scenarios and scores come from the real synthetic pipeline. The tests do
not start Streamlit, contact Hedera, read credentials or write any artifact.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from demo import dashboard
from demo.dashboard import (
    ANOMALY_THRESHOLD,
    HOSPITALS,
    MIN_SUPPORTING_HOSPITALS,
    PERSISTENCE_DAYS,
    PERSISTENCE_WINDOW,
    compute_scenario,
    default_inspection_date,
    group_check_counts,
    hedera_evidence_for_assessment,
    incident_investigation,
    normalize_evidence,
    resolve_selected_date,
    response_simulation_state,
    scenario_comparison,
    set_evidence_provider,
    summarize,
)
from hedera_hcs.query import build_evidence_query


def reference_assessment():
    """Return the real 2024-03-18 assessment, never a golden fixture."""
    return next(
        item
        for item in compute_scenario("regional_outbreak")["assessments"]
        if item["date"] == "2024-03-18"
    )


class TestExplainableInvestigation(unittest.TestCase):
    """The explanation must join real detector, corroboration and verifier data."""

    @classmethod
    def setUpClass(cls):
        cls.data = compute_scenario("regional_outbreak")
        cls.reference = incident_investigation(cls.data, "2024-03-18")

    def test_reference_assessment_identity(self):
        self.assertIsNotNone(self.reference)
        self.assertEqual(self.reference["status"], "REGIONAL_SIGNAL_REQUIRES_REVIEW")
        self.assertEqual(
            self.reference["supporting_hospitals"], ["HOSP_SOU", "HOSP_TUN"]
        )
        self.assertEqual(self.reference["supporting_names"], ["Sousse", "Tunis"])

    def test_hospital_scores_thresholds_and_baselines_are_the_detector_values(self):
        by_id = {
            hospital["hospital_id"]: hospital
            for hospital in self.reference["hospitals"]
        }
        self.assertEqual(set(by_id), set(HOSPITALS))
        for hid in HOSPITALS:
            source = next(
                row
                for row in self.data["individual"][hid]
                if row["date"] == "2024-03-18"
            )
            hospital = by_id[hid]
            with self.subTest(hospital=hid):
                self.assertEqual(
                    hospital["anomaly_score"], source["anomaly_score"]
                )
                self.assertEqual(
                    hospital["baseline_median"], source["baseline_median"]
                )
                self.assertEqual(hospital["mad"], source["mad"])
                self.assertEqual(
                    hospital["observed_cases"], source["observed_cases"]
                )
                self.assertEqual(hospital["threshold"], ANOMALY_THRESHOLD)
                self.assertEqual(
                    hospital["exceeded_threshold"],
                    source["anomaly_score"] > ANOMALY_THRESHOLD,
                )

    def test_contributing_and_non_contributing_hospitals(self):
        by_id = {
            hospital["hospital_id"]: hospital
            for hospital in self.reference["hospitals"]
        }
        self.assertTrue(by_id["HOSP_TUN"]["contributing"])
        self.assertTrue(by_id["HOSP_SOU"]["contributing"])
        self.assertFalse(by_id["HOSP_SFX"]["contributing"])
        self.assertEqual(self.reference["non_supporting_names"], ["Sfax"])

    def test_quorum_explanation_matches_configured_requirement(self):
        self.assertEqual(
            self.reference["quorum_required"], MIN_SUPPORTING_HOSPITALS
        )
        self.assertEqual(len(self.reference["supporting_hospitals"]), 2)
        self.assertTrue(self.reference["quorum_met"])

    def test_persistence_explanation_matches_verifier_output(self):
        source = next(
            item
            for item in self.data["assessments"]
            if item["date"] == "2024-03-18"
        )
        self.assertEqual(
            self.reference["evidence_dates"], source["evidence_dates"]
        )
        self.assertEqual(
            self.reference["persistence_dates"],
            ["2024-03-17", "2024-03-18"],
        )
        self.assertEqual(
            self.reference["persistence_required"], PERSISTENCE_DAYS
        )
        self.assertEqual(
            self.reference["persistence_window"], PERSISTENCE_WINDOW
        )
        self.assertEqual(
            self.reference["persistence_window_start"], "2024-03-16"
        )
        self.assertTrue(self.reference["persistence_met"])

    def test_unconfirmed_day_is_not_reported_as_persistent(self):
        unconfirmed = incident_investigation(self.data, "2024-03-17")
        self.assertEqual(
            unconfirmed["status"], "REGIONAL_SIGNAL_UNCONFIRMED"
        )
        self.assertEqual(unconfirmed["persistence_dates"], ["2024-03-17"])
        self.assertFalse(unconfirmed["persistence_met"])

    def test_repeated_checks_keep_an_accurate_count(self):
        self.assertEqual(
            group_check_counts(
                ["no_duplicates", "no_duplicates", "persistence_check"]
            ),
            [("no_duplicates", 2), ("persistence_check", 1)],
        )
        source = next(
            item
            for item in self.data["assessments"]
            if item["date"] == "2024-03-18"
        )
        displayed = sum(
            count for _, count in self.reference["checks_passed"]
        )
        self.assertEqual(displayed, len(source["checks_passed"]))

    def test_missing_metadata_is_labelled_not_invented(self):
        data = {
            "assessments": [
                {
                    "date": "2024-01-01",
                    "status": "ISOLATED_ANOMALY",
                    "supporting_hospitals": ["HOSP_TUN"],
                    "explanation": "Synthetic test assessment.",
                    "evidence_dates": ["2024-01-01"],
                    "checks_passed": [],
                    "checks_failed": [],
                    "data_quality_warnings": [],
                }
            ],
            "individual": {
                "HOSP_TUN": [
                    {
                        "date": "2024-01-01",
                        "observed_cases": 5,
                        "baseline_median": 4.0,
                        "mad": 1.0,
                        "anomaly_flag": False,
                    }
                ]
            },
            "regional_reports": [],
        }
        investigation = incident_investigation(data, "2024-01-01")
        hospital = investigation["hospitals"][0]
        self.assertIsNone(hospital["anomaly_score"])
        self.assertFalse(hospital["exceeded_threshold"])
        self.assertEqual(investigation["persistence_dates"], [])
        self.assertFalse(investigation["persistence_met"])
        self.assertIsNone(incident_investigation(data, "2024-01-02"))

    def test_no_detector_output_is_handled_safely(self):
        data = {
            "assessments": [
                {
                    "date": "2024-01-01",
                    "status": "ISOLATED_ANOMALY",
                    "supporting_hospitals": ["HOSP_TUN"],
                    "explanation": "Synthetic test assessment.",
                    "evidence_dates": [],
                    "checks_passed": [],
                    "checks_failed": [],
                    "data_quality_warnings": [],
                }
            ],
            "individual": {},
            "regional_reports": [],
        }
        investigation = incident_investigation(data, "2024-01-01")
        self.assertEqual(investigation["hospitals"], [])
        self.assertFalse(investigation["quorum_met"])


class TestScenarioComparison(unittest.TestCase):
    """The three-scenario view must match the real pipeline counts."""

    @classmethod
    def setUpClass(cls):
        cls.rows = scenario_comparison()
        cls.by_scenario = {row["scenario"]: row for row in cls.rows}

    def test_comparison_is_limited_to_known_scenarios(self):
        self.assertEqual(
            [row["scenario"] for row in self.rows],
            ["normal", "reporting_error", "regional_outbreak"],
        )

    def test_counts_match_summarize_for_each_scenario(self):
        expected = {
            "normal": (0, 0, 0, 0, 0, "No signal"),
            "reporting_error": (1, 0, 0, 0, 1, "Isolated only"),
            "regional_outbreak": (19, 9, 8, 1, 1, "Review required"),
        }
        for name, values in expected.items():
            with self.subTest(scenario=name):
                row = self.by_scenario[name]
                summary = summarize(compute_scenario(name))
                self.assertEqual(
                    row["flagged_site_days"], summary["total_flags"]
                )
                self.assertEqual(
                    row["regional_signal_days"], summary["regional_days"]
                )
                self.assertEqual(
                    row["review_required"], summary["review_required"]
                )
                self.assertEqual(row["unconfirmed"], summary["unconfirmed"])
                self.assertEqual(row["isolated"], summary["isolated"])
                self.assertEqual(
                    (
                        row["flagged_site_days"],
                        row["regional_signal_days"],
                        row["review_required"],
                        row["unconfirmed"],
                        row["isolated"],
                        row["headline"],
                    ),
                    values,
                )

    def test_representative_dates_and_hospitals_are_real(self):
        self.assertIsNone(self.by_scenario["normal"]["representative_date"])
        reporting = self.by_scenario["reporting_error"]
        self.assertEqual(reporting["representative_date"], "2024-02-28")
        self.assertEqual(
            reporting["representative_hospitals"], ["HOSP_TUN"]
        )
        regional = self.by_scenario["regional_outbreak"]
        self.assertEqual(regional["representative_date"], "2024-03-18")
        self.assertEqual(
            regional["representative_hospitals"], ["HOSP_SOU", "HOSP_TUN"]
        )
        self.assertEqual(regional["representative_status"],
                         "REGIONAL_SIGNAL_REQUIRES_REVIEW")

    def test_headlines_do_not_claim_a_confirmed_outbreak(self):
        for row in self.rows:
            with self.subTest(scenario=row["scenario"]):
                self.assertNotIn("confirmed", row["headline"].lower())
                self.assertNotIn("outbreak", row["headline"].lower())


class TestIncidentContext(unittest.TestCase):
    """Navigation defaults and stale selection handling stay deterministic."""

    def test_default_date_prefers_the_first_review_assessment(self):
        regional = compute_scenario("regional_outbreak")["assessments"]
        self.assertEqual(default_inspection_date(regional), "2024-03-18")
        reporting = compute_scenario("reporting_error")["assessments"]
        self.assertEqual(default_inspection_date(reporting), "2024-02-28")
        self.assertIsNone(default_inspection_date([]))

    def test_selection_survives_only_while_valid(self):
        options = ["2024-03-17", "2024-03-18"]
        self.assertEqual(
            resolve_selected_date(options, "2024-03-17", "2024-03-18"),
            "2024-03-17",
        )
        self.assertEqual(
            resolve_selected_date(options, "2024-03-25", "2024-03-18"),
            "2024-03-18",
        )
        self.assertEqual(
            resolve_selected_date(options, "2024-03-25", None), "2024-03-17"
        )
        self.assertIsNone(resolve_selected_date([], "2024-03-18", "2024-03-18"))


class TestEvidenceAndResponseSafety(unittest.TestCase):
    """Unavailable evidence must not block the investigation or imply action."""

    def tearDown(self):
        set_evidence_provider(None)

    def test_missing_provider_keeps_the_selected_incident_investigable(self):
        set_evidence_provider(None)
        assessment = reference_assessment()
        self.assertIsNone(
            hedera_evidence_for_assessment(assessment, "regional_outbreak")
        )
        investigation = incident_investigation(
            compute_scenario("regional_outbreak"), "2024-03-18"
        )
        self.assertEqual(
            investigation["status"], "REGIONAL_SIGNAL_REQUIRES_REVIEW"
        )

    def test_provider_failure_is_explicit_and_safe(self):
        def failing_provider(query):
            raise RuntimeError("synthetic provider failure")

        set_evidence_provider(failing_provider)
        assessment = reference_assessment()
        raw = hedera_evidence_for_assessment(assessment, "regional_outbreak")
        self.assertEqual(raw["verification_status"], "unavailable")
        self.assertIn("RuntimeError", raw["last_error"])
        query = build_evidence_query(assessment, scenario="regional_outbreak")
        normalized = normalize_evidence(raw, query)
        self.assertEqual(normalized["state"], "unavailable")
        self.assertFalse(normalized["is_verified"])

    def test_response_state_requires_both_human_steps(self):
        for local, network in ((False, False), (True, False), (False, True)):
            with self.subTest(local=local, network=network):
                self.assertEqual(
                    response_simulation_state(local, network),
                    "Awaiting simulated steps",
                )
        self.assertEqual(
            response_simulation_state(True, True),
            "Both simulated steps acknowledged",
        )

    def test_dashboard_has_no_blockchain_write_entrypoint(self):
        source = Path(dashboard.__file__).read_text(encoding="utf-8")
        lowered = source.lower()
        for token in (
            "privatekey",
            "topiccreatetransaction",
            "submit_message",
            "hedera_private_key",
            "allow_hcs_write",
        ):
            with self.subTest(token=token):
                self.assertNotIn(token, lowered)


if __name__ == "__main__":
    unittest.main()
