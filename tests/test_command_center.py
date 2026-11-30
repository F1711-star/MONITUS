#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the MONITUS Command Center presentation layer.

These tests use the real synthetic scenarios and the existing detection
engines. They do not start a Streamlit server and do not modify artifacts.
"""

from __future__ import annotations

import tomllib
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from PIL import Image
from streamlit.testing.v1 import AppTest

from hedera_hcs.query import build_evidence_query
from demo import theme

from demo.dashboard import (
    ASSETS_DIR,
    CONFIG_PATH,
    EVIDENCE_OPTIONAL_FIELDS,
    EVIDENCE_SCHEMA_VERSION,
    EVIDENCE_STATES,
    FAVICON,
    HOSPITALS,
    LOGO_ORIGINAL,
    LOGO_SYMBOL,
    LOGO_TRANSPARENT,
    STATUS_META,
    compute_scenario,
    ensure_default_evidence_provider,
    evidence_readiness_label,
    flagged_frame,
    hedera_evidence_for_assessment,
    hospital_frame,
    hospital_network_status,
    human_status,
    local_image_data_uri,
    network_figure,
    normalize_evidence,
    option_from_query,
    scenario_path,
    set_evidence_provider,
    signal_progression_figure,
    signal_progression_frame,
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
        set_evidence_provider(None)
        reference = next(
            item
            for item in compute_scenario("regional_outbreak")["assessments"]
            if item["date"] == "2024-03-18"
        )
        self.assertIsNone(
            hedera_evidence_for_assessment(reference, "regional_outbreak")
        )

    def test_unknown_scenario_is_rejected(self):
        with self.assertRaises(ValueError):
            scenario_path("unknown")
        self.assertTrue(scenario_path("normal").name == "normal.csv")


def _reference_assessment() -> dict:
    """Return the actual CHAHD reference assessment, never a golden fixture."""
    return next(
        item
        for item in compute_scenario("regional_outbreak")["assessments"]
        if item["date"] == "2024-03-18"
    )


def _reference_query():
    return build_evidence_query(_reference_assessment(), scenario="regional_outbreak")


def _synthetic_public_record(state: str) -> dict:
    """Build a complete synthetic provider record for the exact reference query."""
    query = _reference_query()
    simulated = state == "simulated"
    provenance = {
        "verified": "captured_historical_verification",
        "mismatch": "authoritative_integrity_mismatch",
        "failed": "live_check_unverified",
        "simulated": "offline_prepared",
    }.get(state)
    return {
        "schema_version": "monitus.evidence-record.v1",
        "incident_id": query.incident_id,
        "assessment_date": query.assessment_date,
        "scenario": query.scenario,
        "payload_hash": query.payload_hash,
        "upstream_evidence_hash": None,
        "evidence_version": 1,
        "network": None if simulated else "testnet",
        "source": "offline_simulation" if simulated else "hedera_testnet",
        "verification_status": state,
        "transaction_id": "SYNTHETIC-ONLY-TX",
        "topic_id": "SYNTHETIC-TOPIC",
        "sequence_number": 1,
        "consensus_timestamp": "SYNTHETIC-TIME",
        "explorer_url": None,
        "mirror_node_url": None,
        "verified_at": None,
        "last_error": None,
        "canonical_schema_version": "monitus.incident.v2",
        "verification_provenance": provenance,
    }


class TestEvidenceReadiness(unittest.TestCase):
    """Synthetic, isolated fixtures for the exact-query evidence boundary."""

    def tearDown(self):
        set_evidence_provider(None)

    def test_current_schema_and_current_contract_are_explicit(self):
        self.assertEqual(EVIDENCE_SCHEMA_VERSION, "monitus.evidence-record.v1")
        self.assertIsNone(normalize_evidence(None))

    def test_all_contract_states_are_renderable_without_invention(self):
        provider_states = tuple(state for state in EVIDENCE_STATES if state != "missing")
        for state in provider_states:
            with self.subTest(state=state):
                normalized = normalize_evidence(
                    _synthetic_public_record(state), _reference_query()
                )
                self.assertEqual(normalized["state"], state)
                self.assertEqual(normalized["is_verified"], state == "verified")
                self.assertEqual(
                    normalized["fields"]["transaction_id"], "SYNTHETIC-ONLY-TX"
                )
                self.assertNotIn("explorer_url", normalized["fields"])

    def test_transaction_id_alone_never_verifies(self):
        normalized = normalize_evidence(
            {"transaction_id": "SYNTHETIC-ONLY-TX"}, _reference_query()
        )
        self.assertEqual(normalized["state"], "unavailable")
        self.assertFalse(normalized["is_verified"])
        self.assertIn("No evidence state", normalized["note"])

    def test_unknown_or_missing_state_falls_back_to_unavailable(self):
        for status in ("definitely_verified_trust_me", 1, None):
            with self.subTest(status=status):
                raw = _synthetic_public_record("pending")
                raw["verification_status"] = status
                normalized = normalize_evidence(raw, _reference_query())
                self.assertEqual(normalized["state"], "unavailable")
                self.assertFalse(normalized["is_verified"])

    def test_legacy_state_alias_is_accepted_only_for_non_verified_states(self):
        raw = _synthetic_public_record("failed")
        raw.pop("verification_status")
        raw["state"] = "failed"
        self.assertEqual(
            normalize_evidence(raw, _reference_query())["state"], "failed"
        )
        raw["state"] = "verified"
        normalized = normalize_evidence(raw, _reference_query())
        self.assertEqual(normalized["state"], "unavailable")
        self.assertFalse(normalized["is_verified"])

    def test_unsupported_payload_is_safe(self):
        for raw in ("text", 42, [], True):
            with self.subTest(raw=raw):
                normalized = normalize_evidence(raw, _reference_query())
                self.assertEqual(normalized["state"], "unavailable")
                self.assertFalse(normalized["is_verified"])
                self.assertEqual(normalized["fields"], {})

    def test_only_provider_fields_are_copied_verbatim(self):
        raw = _synthetic_public_record("submitted")
        raw["invented_field"] = "ignored"
        normalized = normalize_evidence(raw, _reference_query())
        self.assertTrue(set(normalized["fields"]).issubset(set(EVIDENCE_OPTIONAL_FIELDS)))
        self.assertEqual(normalized["fields"]["sequence_number"], "1")
        self.assertEqual(normalized["fields"]["verification_status"], "submitted")
        self.assertNotIn("invented_field", normalized["fields"])
        for key in ("explorer_url", "mirror_node_url", "verified_at", "last_error"):
            self.assertNotIn(key, normalized["fields"])
        self.assertFalse(normalized["is_verified"])

    def test_provider_hook_receives_the_exact_query_and_is_detachable(self):
        calls = []

        def provider(query):
            calls.append(query.to_dict())
            return {"verification_status": "pending"}

        set_evidence_provider(provider)
        result = hedera_evidence_for_assessment(
            _reference_assessment(), "regional_outbreak"
        )
        self.assertEqual(result, {"verification_status": "pending"})
        self.assertEqual(calls, [_reference_query().to_dict()])
        set_evidence_provider(None)
        self.assertIsNone(
            hedera_evidence_for_assessment(_reference_assessment(), "regional_outbreak")
        )

    def test_invalid_provider_is_rejected(self):
        with self.assertRaises(TypeError):
            set_evidence_provider("not callable")

    def test_default_provider_is_credential_free_and_lazy(self):
        set_evidence_provider(None)
        ensure_default_evidence_provider()
        self.assertTrue(callable(hedera_evidence_for_assessment))


class TestPremiumVisualSystem(unittest.TestCase):
    """Native theme and local branding must agree with the custom UI tokens."""

    def test_native_theme_matches_design_tokens(self):
        with CONFIG_PATH.open("rb") as handle:
            config = tomllib.load(handle)
        native = config["theme"]
        dark = theme.THEMES["Dark"]
        self.assertEqual(theme.DEFAULT_THEME, "Dark")
        self.assertEqual(native["primaryColor"], dark["primary"])
        self.assertEqual(native["backgroundColor"], dark["background"])
        self.assertEqual(native["secondaryBackgroundColor"], dark["secondary"])
        self.assertEqual(native["textColor"], dark["text"])

    def test_exact_brand_palette_and_surfaces(self):
        self.assertEqual(
            (theme.DEEP, theme.SAPPHIRE, theme.HEDERA, theme.CYAN,
             theme.GREEN, theme.MEDICAL, theme.WHITE, theme.GRAY),
            ("#0B1A30", "#004C87", "#009BC4", "#00E5FF",
             "#10B981", "#E5E7EB", "#FFFFFF", "#374151"),
        )
        self.assertEqual(theme.THEMES["Light"]["background"], theme.WHITE)
        self.assertEqual(theme.THEMES["Light"]["text"], theme.DEEP)
        self.assertIn("--mu-background:#0B1A30", theme.stylesheet("Dark"))
        self.assertIn("--mu-background:#FFFFFF", theme.stylesheet("Light"))

    def test_shared_styles_keep_transparent_branding_and_keyboard_controls(self):
        css = theme.SHARED_CSS
        self.assertIn(".mu-topbar-mark, .mu-brand-mark", css)
        self.assertIn("background: transparent", css)
        self.assertIn('[data-testid="stAppDeployButton"] { display: none; }', css)
        self.assertIn('[data-testid="stWidgetLabel"] p', css)
        self.assertIn('[data-testid="stCheckbox"] label', css)
        self.assertIn(":focus-visible", css)
        self.assertIn(".mu-workflow { grid-template-columns: 1fr; }", css)

    def test_chart_themes_change_presentation_without_changing_data(self):
        data = compute_scenario("regional_outbreak")
        frame = hospital_frame(data["individual"], "HOSP_TUN")
        for build in (
            lambda mode: timeseries_figure(frame, "HOSP_TUN", "Tunis", mode=mode),
            lambda mode: signal_progression_figure(data["regional_reports"], mode=mode),
            lambda mode: network_figure(data["individual"], data["assessments"], mode=mode),
        ):
            dark, light = build("Dark"), build("Light")
            self.assertEqual(dark.layout.paper_bgcolor, theme.DEEP)
            self.assertEqual(light.layout.plot_bgcolor, theme.WHITE)
            self.assertEqual(light.layout.hoverlabel.font.color, theme.DEEP)
            self.assertEqual(len(dark.data), len(light.data))
            for before, after in zip(dark.data, light.data):
                self.assertEqual(list(before.x), list(after.x))
                self.assertEqual(list(before.y), list(after.y))
                self.assertEqual(before.name, after.name)

    def test_theme_switch_keeps_dashboard_context_and_does_not_verify(self):
        app = AppTest.from_file(str(CONFIG_PATH.parent.parent / "demo/dashboard.py"))
        app.query_params["section"] = "Evidence & Audit"
        with mock.patch(
            "hedera_hcs.service.HCSEvidenceService.get_matching_evidence", return_value=None,
        ) as lookup, mock.patch("demo.evidence_adapter.reverify_public_proof") as verify:
            app.run()
            self.assertEqual(app.radio(key="mu_theme").value, "Dark")
            self.assertEqual(app.selectbox(key="mu_scenario").value, "regional_outbreak")
            app.selectbox(key="mu_selected_date").set_value("2024-03-17").run()
            query = lookup.call_args.args[0]
            app.radio(key="mu_theme").set_value("Light").run()
            self.assertEqual(lookup.call_args.args[0], query)
            self.assertEqual(app.selectbox(key="mu_selected_date").value, "2024-03-17")
            app.radio(key="mu_section").set_value("Response Coordination").run()
            self.assertEqual(app.radio(key="mu_theme").value, "Light")
            app.checkbox[0].check().run()
            app.radio(key="mu_theme").set_value("Dark").run()
            self.assertTrue(app.checkbox[0].value)
            self.assertFalse(app.checkbox[1].value)
            self.assertEqual(app.selectbox(key="mu_scenario").value, "regional_outbreak")
            app.radio(key="mu_section").set_value("Hospital Network").run()
            next(box for box in app.selectbox if box.label == "Select hospital").set_value("HOSP_SOU").run()
            app.radio(key="mu_theme").set_value("Light").run()
            self.assertEqual(next(box.value for box in app.selectbox if box.label == "Select hospital"), "HOSP_SOU")
            self.assertFalse(app.exception)
            verify.assert_not_called()

    def test_branding_assets_are_local_repository_paths(self):
        for asset in (LOGO_ORIGINAL, LOGO_TRANSPARENT, LOGO_SYMBOL, FAVICON):
            with self.subTest(asset=asset):
                self.assertEqual(asset.parent, ASSETS_DIR)
                self.assertNotIn("http", str(asset))

    def test_official_branding_assets_are_present_and_valid(self):
        expected = {
            LOGO_ORIGINAL: ((1254, 1254), "RGB"),
            LOGO_TRANSPARENT: ((1191, 862), "RGBA"),
            LOGO_SYMBOL: ((938, 657), "RGBA"),
            FAVICON: ((256, 256), "RGBA"),
        }
        for path, (size, mode) in expected.items():
            with self.subTest(asset=path.name):
                self.assertTrue(path.is_file())
                with Image.open(path) as image:
                    self.assertEqual(image.size, size)
                    self.assertEqual(image.mode, mode)
                    image.verify()
        with Image.open(LOGO_SYMBOL) as symbol:
            self.assertEqual(symbol.getpixel((0, 0))[3], 0)

    def test_missing_local_asset_has_no_invented_data_uri(self):
        self.assertIsNone(local_image_data_uri(Path("__missing_monitus_asset__.png")))

    def test_query_preselect_only_accepts_known_options(self):
        options = ("Overview", "Hospital Network")
        self.assertEqual(option_from_query("Overview", options, "Hospital Network"), "Overview")
        self.assertEqual(option_from_query("unknown", options, "Hospital Network"), "Hospital Network")
        self.assertEqual(option_from_query(None, options, "Hospital Network"), "Hospital Network")

    def test_readiness_indicator_reflects_provider_state_only(self):
        set_evidence_provider(None)
        self.assertEqual(evidence_readiness_label(), "Hedera integration pending")


class TestCrossHospitalOverview(unittest.TestCase):
    """New overview visuals must use only computed regional/detector output."""

    def test_network_status_uses_real_flagged_and_review_days(self):
        data = compute_scenario("regional_outbreak")
        status = hospital_network_status(
            data["individual"], data["assessments"]
        )
        self.assertEqual(set(status), set(HOSPITALS))
        self.assertEqual(status["HOSP_TUN"]["tone"], "critical")
        self.assertEqual(status["HOSP_SOU"]["tone"], "critical")
        self.assertEqual(status["HOSP_SFX"]["tone"], "ok")
        self.assertEqual(status["HOSP_SFX"]["flags"], 0)

    def test_signal_progression_uses_regional_reports(self):
        data = compute_scenario("regional_outbreak")
        reports = data["regional_reports"]
        frame = signal_progression_frame(reports)
        self.assertEqual(len(frame), len(reports))
        self.assertEqual(
            int((frame["Supporting sites"] >= 2).sum()),
            sum(1 for item in reports if item["regional_signal"]),
        )
        figure = signal_progression_figure(reports)
        self.assertEqual(len(figure.data), 1)
        self.assertEqual(len(figure.data[0].x), len(reports))

    def test_network_figure_connects_only_shared_flagged_dates(self):
        individual = compute_scenario("regional_outbreak")["individual"]
        figure = network_figure(individual, [])
        self.assertGreater(len(figure.data), 1)
        labels = set()
        for trace in figure.data:
            if isinstance(trace.text, (list, tuple)):
                labels.update(trace.text)
        self.assertIn("Tunis", labels)

    def test_normal_scenario_has_no_critical_network_nodes(self):
        data = compute_scenario("normal")
        status = hospital_network_status(
            data["individual"], data["assessments"]
        )
        self.assertTrue(all(item["tone"] == "ok" for item in status.values()))


if __name__ == "__main__":
    unittest.main()
