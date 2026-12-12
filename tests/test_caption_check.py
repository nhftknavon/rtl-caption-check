"""Behavioral checks using synthetic subtitle content only."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from rtl_caption_check.core import check_srt, normalize_srt


VALID_MIXED = (
    "1\n00:00:01,000 --> 00:00:02,500\nשלום API 2.0\n\n"
    "2\n00:00:02,500 --> 00:00:04,000\nבדיקה באנגלית: hello!\n"
)


def codes(report):
    return {finding.code for finding in report.findings}


class SubtitleChecks(unittest.TestCase):
    def test_mixed_hebrew_english_preserves_visible_content(self):
        report = check_srt(VALID_MIXED)
        self.assertEqual(report.error_count, 0)
        self.assertEqual(report.warning_count, 0)
        self.assertEqual(len(report.cues), 2)
        self.assertEqual(report.cues[0].text, "שלום API 2.0")
        self.assertEqual(report.cues[0].start_ms, 1000)
        self.assertEqual(report.cues[0].end_ms, 2500)

    def test_crlf_and_utf8_bom_are_accepted(self):
        report = check_srt("\ufeff" + VALID_MIXED.replace("\n", "\r\n"))
        self.assertEqual(report.error_count, 0)
        self.assertEqual(len(report.cues), 2)

    def test_equal_boundary_is_not_an_overlap(self):
        self.assertNotIn("OVERLAP", codes(check_srt(VALID_MIXED)))

    def test_overlap_is_detected_with_source_location(self):
        text = VALID_MIXED.replace("00:00:02,500 --> 00:00:04,000", "00:00:02,400 --> 00:00:04,000")
        findings = [finding for finding in check_srt(text).findings if finding.code == "OVERLAP"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].cue_index, 2)
        self.assertGreater(findings[0].line, 1)

    def test_long_cue_overlaps_both_nested_and_later_short_cues(self):
        text = (
            "1\n00:00:00,000 --> 00:00:10,000\nארוך\n\n"
            "2\n00:00:01,000 --> 00:00:02,000\nקצר ראשון\n\n"
            "3\n00:00:03,000 --> 00:00:04,000\nקצר שני\n"
        )
        overlaps = [finding for finding in check_srt(text).findings if finding.code == "OVERLAP"]
        self.assertEqual({finding.cue_index for finding in overlaps}, {2, 3})
        self.assertEqual(len(overlaps), 2)

    def test_overlap_detection_handles_out_of_time_order_cues(self):
        text = (
            "1\n00:00:05,000 --> 00:00:10,000\nמאוחר\n\n"
            "2\n00:00:01,000 --> 00:00:02,000\nמוקדם\n\n"
            "3\n00:00:06,000 --> 00:00:07,000\nחופף למאוחר\n"
        )
        overlaps = [finding for finding in check_srt(text).findings if finding.code == "OVERLAP"]
        self.assertEqual([finding.cue_index for finding in overlaps], [3])

    def test_nonpositive_duration_is_an_error(self):
        for end in ("00:00:01,000", "00:00:00,999"):
            with self.subTest(end=end):
                report = check_srt(f"1\n00:00:01,000 --> {end}\nשלום\n")
                self.assertIn("INVALID_DURATION", codes(report))
                self.assertGreater(report.error_count, 0)

    def test_invalid_timestamp_ranges_are_rejected(self):
        for timestamp in ("00:60:01,000", "00:00:60,000", "00:00:01.000", "00:00:01,00"):
            with self.subTest(timestamp=timestamp):
                report = check_srt(f"1\n{timestamp} --> 00:02:00,000\nשלום\n")
                self.assertIn("INVALID_TIMESTAMP", codes(report))
                self.assertGreater(report.error_count, 0)

    def test_duplicate_index_is_reported(self):
        report = check_srt(VALID_MIXED.replace("\n2\n", "\n1\n"))
        self.assertIn("DUPLICATE_INDEX", codes(report))

    def test_invalid_and_nonpositive_indices_are_rejected(self):
        for index in ("0", "-1", "one", "1.5", "١"):
            with self.subTest(index=index):
                report = check_srt(f"{index}\n00:00:01,000 --> 00:00:02,000\nשלום\n")
                self.assertIn("INVALID_INDEX", codes(report))
                self.assertGreater(report.error_count, 0)
                self.assertEqual(report.cues, ())

    def test_extremely_long_decimal_fields_do_not_raise(self):
        # Interpreter versions differ in their decimal conversion safeguards.
        # Leading zeroes keep the numeric value small on versions that accept it.
        extended_one = "0" * 10_000 + "1"
        cases = (
            (f"{extended_one}\n00:00:01,000 --> 00:00:02,000\nשלום\n", "INVALID_INDEX"),
            (f"1\n{extended_one}:00:00,000 --> {extended_one}:00:01,000\nשלום\n", "INVALID_TIMESTAMP"),
        )
        for text, rejection_code in cases:
            with self.subTest(field=rejection_code):
                report = check_srt(text)
                self.assertTrue(report.cues or rejection_code in codes(report))

    def test_missing_separator_does_not_swallow_the_next_cue(self):
        report = check_srt(VALID_MIXED.replace("API 2.0\n\n2", "API 2.0\n2"))
        self.assertIn("MISSING_SEPARATOR", codes(report))

    def test_missing_separator_before_invalid_timing_does_not_hide_errors(self):
        text = (
            "1\n00:00:00,000 --> 00:00:01,000\nHello\n"
            "2\n00:70:02,000 --> 00:00:03,000\nworld\n"
        )
        report = check_srt(text)
        self.assertIn("MISSING_SEPARATOR", codes(report))
        self.assertIn("INVALID_TIMESTAMP", codes(report))
        self.assertEqual(len(report.cues), 1)
        self.assertEqual(report.cues[0].text, "Hello")
        invalid_timing = [finding for finding in report.findings if finding.code == "INVALID_TIMESTAMP"]
        self.assertEqual(invalid_timing[0].cue_index, 2)

    def test_missing_separator_before_dot_timestamp_does_not_hide_errors(self):
        text = (
            "1\n00:00:00,000 --> 00:00:01,000\nHello\n"
            "2\n00:00:02.000 --> 00:00:03,000\nworld\n"
        )
        report = check_srt(text)
        self.assertIn("MISSING_SEPARATOR", codes(report))
        self.assertIn("INVALID_TIMESTAMP", codes(report))
        self.assertEqual(len(report.cues), 1)
        self.assertEqual(report.cues[0].text, "Hello")

    def test_numeric_line_and_arrow_dialogue_stay_caption_content(self):
        caption = "2026\nwe --> progress"
        report = check_srt(f"1\n00:00:00,000 --> 00:00:01,000\n{caption}\n")
        self.assertEqual(report.findings, ())
        self.assertEqual(len(report.cues), 1)
        self.assertEqual(report.cues[0].text, caption)

    def test_empty_file_is_reported(self):
        report = check_srt("\ufeff\n\n")
        self.assertIn("EMPTY_FILE", codes(report))
        self.assertGreater(report.error_count, 0)

    def test_empty_caption_is_reported(self):
        report = check_srt("1\n00:00:01,000 --> 00:00:02,000\n\n")
        self.assertIn("EMPTY_TEXT", codes(report))

    def test_line_length_limit_is_configurable(self):
        text = "1\n00:00:01,000 --> 00:00:02,000\nשלום world\n"
        self.assertIn("LINE_TOO_LONG", codes(check_srt(text, max_line_length=5)))
        self.assertNotIn("LINE_TOO_LONG", codes(check_srt(text, max_line_length=40)))

    def test_invalid_line_length_configuration_is_rejected(self):
        for limit in (0, -1, 1.5, True, "42", None):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    check_srt(VALID_MIXED, max_line_length=limit)

    def test_bidi_override_is_flagged_without_rewriting_the_caption(self):
        caption = "שלום \u202eAPI\u202c"
        report = check_srt(f"1\n00:00:01,000 --> 00:00:02,000\n{caption}\n")
        self.assertIn("BIDI_CONTROL", codes(report))
        self.assertEqual(report.cues[0].text, caption)

    def test_non_nfc_input_is_flagged(self):
        report = check_srt("1\n00:00:01,000 --> 00:00:02,000\ncafe\u0301 שלום\n")
        self.assertIn("NON_NFC", codes(report))


class SafeNormalization(unittest.TestCase):
    def test_normalizes_newlines_and_nfc_without_losing_words_or_timing(self):
        source = "\ufeff1\r\n00:00:01,000 --> 00:00:02,000\r\nשלום cafe\u0301 API 2.0\r\n"
        expected = "1\n00:00:01,000 --> 00:00:02,000\nשלום café API 2.0\n"
        self.assertEqual(normalize_srt(source), expected)

    def test_default_normalization_preserves_bidi_characters(self):
        source = "1\n00:00:01,000 --> 00:00:02,000\n\u200fשלום \u202eAPI\u202c\n"
        self.assertEqual(normalize_srt(source), source)

    def test_explicit_strip_preserves_directional_marks_and_isolates(self):
        source = "1\n00:00:01,000 --> 00:00:02,000\n\u200fשלום \u2066API\u2069 \u202e123\u202c\u200e\n"
        expected = "1\n00:00:01,000 --> 00:00:02,000\n\u200fשלום \u2066API\u2069 123\u200e\n"
        self.assertEqual(normalize_srt(source, strip_bidi_controls=True), expected)

    def test_normalization_is_idempotent(self):
        source = "\ufeff" + VALID_MIXED.replace("\n", "\r\n")
        first = normalize_srt(source)
        self.assertEqual(normalize_srt(first), first)

    def test_unicode_separators_remain_caption_content(self):
        caption = "שלום\u2028API\u2029test\u0085done\vend\f!"
        source = f"1\r\n00:00:01,000 --> 00:00:02,000\r\n{caption}\r\n"
        expected = f"1\n00:00:01,000 --> 00:00:02,000\n{caption}\n"
        self.assertEqual(normalize_srt(source), expected)
        self.assertEqual(check_srt(expected).cues[0].text, caption)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.directory = Path(self.tempdir.name)
        self.source = self.directory / "mixed.srt"
        self.source.write_text(VALID_MIXED, encoding="utf-8")

    def run_cli(self, *args):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(PROJECT_ROOT / "src")
        return subprocess.run(
            [sys.executable, "-m", "rtl_caption_check", *map(str, args)],
            cwd=self.directory,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )

    def test_json_success_is_machine_readable(self):
        result = self.run_cli("check", self.source, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["cues"], 2)
        self.assertEqual(payload["findings"], [])
        self.assertEqual(payload["summary"], {"errors": 0, "warnings": 0})

    def test_warnings_produce_findings_and_nonzero_status(self):
        result = self.run_cli("check", self.source, "--max-line-length", "5", "--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        payload = json.loads(result.stdout)
        self.assertGreater(payload["summary"]["warnings"], 0)
        self.assertIn("LINE_TOO_LONG", {item["code"] for item in payload["findings"]})

    def test_invalid_utf8_fails_cleanly(self):
        self.source.write_bytes(b"\xff\xfe invalid UTF-8")
        result = self.run_cli("check", self.source, "--json")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_missing_input_fails_cleanly(self):
        result = self.run_cli("check", self.directory / "missing.srt")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_invalid_line_length_argument_is_usage_error(self):
        for limit in ("0", "-1", "1.5", "many"):
            with self.subTest(limit=limit):
                result = self.run_cli("check", self.source, "--max-line-length", limit)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("Traceback", result.stderr)

    def test_normalize_writes_new_file_and_preserves_original_bytes(self):
        before = b"\xef\xbb\xbf" + VALID_MIXED.replace("\n", "\r\n").encode("utf-8")
        self.source.write_bytes(before)
        destination = self.directory / "clean.srt"
        result = self.run_cli("normalize", self.source, "--output", destination)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(destination.read_text(encoding="utf-8"), VALID_MIXED)

    def test_existing_destination_is_never_clobbered(self):
        destination = self.directory / "existing.srt"
        destination.write_bytes(b"keep these bytes")
        result = self.run_cli("normalize", self.source, "--output", destination)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(destination.read_bytes(), b"keep these bytes")

    def test_input_cannot_be_selected_as_output(self):
        before = self.source.read_bytes()
        result = self.run_cli("normalize", self.source, "--output", self.source)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.source.read_bytes(), before)

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks are unavailable")
    def test_symlink_to_input_cannot_be_used_as_output(self):
        alias = self.directory / "alias.srt"
        alias.symlink_to(self.source)
        before = self.source.read_bytes()
        result = self.run_cli("normalize", self.source, "--output", alias)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.source.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
