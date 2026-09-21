import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import ScriptRuntimeConfig, default_script_runtime_config
from services.script_runtime import (
    ScriptRuntimeQAError,
    count_words,
    estimate_duration_minutes,
    evaluate_script_runtime,
    format_runtime_report,
    require_runtime_pass,
)


V1_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi.md"
V2_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v2.md"
V3_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v3.md"


class ScriptRuntimeCalculationTests(unittest.TestCase):
    def test_count_words_splits_on_whitespace(self):
        text = "Kya har anokhi ghatna chamatkar hoti hai?\n\nYa phir dimaag."
        self.assertEqual(count_words(text), 10)

    def test_count_words_splits_devanagari_on_whitespace(self):
        text = "क्या हर अनोखी घटना चमत्कार होती है?\n\nया फिर दिमाग."
        self.assertEqual(count_words(text), 10)

    def test_empty_text_has_zero_words(self):
        self.assertEqual(count_words(""), 0)
        self.assertEqual(count_words("   \n\n  "), 0)

    def test_estimated_duration_uses_configured_wpm(self):
        self.assertAlmostEqual(estimate_duration_minutes(840, 140), 6.0)
        self.assertAlmostEqual(estimate_duration_minutes(850, 140), 850 / 140)
        self.assertAlmostEqual(estimate_duration_minutes(950, 140), 950 / 140)


class ScriptRuntimeThresholdTests(unittest.TestCase):
    def setUp(self):
        self.config = default_script_runtime_config()

    def test_default_config_targets_six_minutes_at_140_wpm(self):
        self.assertEqual(self.config.target_duration_minutes, 6.0)
        self.assertEqual(self.config.words_per_minute, 140.0)
        self.assertEqual(self.config.recommended_min_words, 850)
        self.assertEqual(self.config.recommended_max_words, 950)

    def test_pass_inside_recommended_word_range(self):
        script = "word " * 900
        report = evaluate_script_runtime(script, config=self.config)
        self.assertEqual(report.status, "PASS")
        self.assertEqual(report.word_count, 900)
        self.assertIsNone(report.reason)
        self.assertAlmostEqual(report.estimated_duration_minutes, 900 / 140)
        self.assertAlmostEqual(report.difference_from_target_minutes, (900 / 140) - 6.0)

    def test_pass_at_lower_and_upper_word_bounds(self):
        lower = evaluate_script_runtime("word " * 850, config=self.config)
        upper = evaluate_script_runtime("word " * 950, config=self.config)
        self.assertEqual(lower.status, "PASS")
        self.assertEqual(upper.status, "PASS")

    def test_fail_below_minimum_duration(self):
        report = evaluate_script_runtime("word " * 849, config=self.config)
        self.assertEqual(report.status, "FAIL")
        self.assertIn("below the minimum", report.reason)

    def test_fail_above_maximum_duration(self):
        report = evaluate_script_runtime("word " * 951, config=self.config)
        self.assertEqual(report.status, "FAIL")
        self.assertIn("exceeds the maximum", report.reason)
        self.assertIn("850–950", report.reason)

    def test_fail_empty_script(self):
        report = evaluate_script_runtime("   ", config=self.config)
        self.assertEqual(report.status, "FAIL")
        self.assertEqual(report.word_count, 0)
        self.assertIn("empty", report.reason)

    def test_custom_config_is_reusable(self):
        config = ScriptRuntimeConfig(
            target_duration_minutes=10.0,
            min_duration_minutes=9.0,
            max_duration_minutes=11.0,
            words_per_minute=140.0,
        )
        report = evaluate_script_runtime("word " * 1400, config=config)
        self.assertEqual(report.status, "PASS")
        self.assertEqual(report.recommended_min_words, 1260)
        self.assertEqual(report.recommended_max_words, 1540)

    def test_require_runtime_pass_blocks_overlong_scripts(self):
        with self.assertRaises(ScriptRuntimeQAError) as ctx:
            require_runtime_pass("word " * 1406, config=self.config)
        self.assertEqual(ctx.exception.report.status, "FAIL")

    def test_report_includes_required_fields(self):
        report = evaluate_script_runtime("word " * 900, config=self.config)
        markdown = format_runtime_report(report)
        self.assertIn("# Overall Status", markdown)
        self.assertIn("PASS", markdown)
        self.assertIn("Word count: 900", markdown)
        self.assertIn("Estimated duration:", markdown)
        self.assertIn("Target duration:", markdown)
        self.assertIn("Recommended word-count range: 850–950 words", markdown)
        self.assertIn("# Reason", markdown)


class CurrentScriptRuntimeTests(unittest.TestCase):
    def test_v1_hindi_script_fails_six_minute_gate(self):
        script = V1_SCRIPT.read_text(encoding="utf-8")
        report = evaluate_script_runtime(script, config=default_script_runtime_config())
        self.assertGreater(report.word_count, 950)
        self.assertEqual(report.status, "FAIL")
        self.assertGreater(report.estimated_duration_minutes, report.max_duration_minutes)

    def test_v2_hindi_script_passes_six_minute_gate(self):
        script = V2_SCRIPT.read_text(encoding="utf-8")
        report = evaluate_script_runtime(script, config=default_script_runtime_config())
        self.assertGreaterEqual(report.word_count, 850)
        self.assertLessEqual(report.word_count, 950)
        self.assertEqual(report.status, "PASS")
        self.assertTrue(report.passed)
        require_runtime_pass(script, config=default_script_runtime_config())

    def test_v3_devanagari_script_passes_six_minute_gate(self):
        script = V3_SCRIPT.read_text(encoding="utf-8")
        report = evaluate_script_runtime(script, config=default_script_runtime_config())
        self.assertGreaterEqual(report.word_count, 850)
        self.assertLessEqual(report.word_count, 950)
        self.assertEqual(report.status, "PASS")
        self.assertTrue(report.passed)
        require_runtime_pass(script, config=default_script_runtime_config())

    def test_v3_matches_v2_word_count(self):
        v2 = count_words(V2_SCRIPT.read_text(encoding="utf-8"))
        v3 = count_words(V3_SCRIPT.read_text(encoding="utf-8"))
        self.assertEqual(v2, v3)


if __name__ == "__main__":
    unittest.main()
