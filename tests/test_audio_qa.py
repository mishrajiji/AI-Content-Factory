import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import AudioQAConfig, ScriptRuntimeConfig, default_audio_qa_config
from services.audio_qa import (
    evaluate_audio_qa,
    format_audio_qa_report,
    probe_audio,
    require_audio_qa_pass,
    AudioQAError,
)


V1_AUDIO = ROOT / "content/output/audio/miracles_supernatural_hi.mp3"
V2_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v2.md"
V2_AUDIO = ROOT / "content/output/audio/miracles_supernatural_hi_v2.mp3"


def _write_wav(
    path: Path,
    samples,
    sample_rate: int = 44100,
    channels: int = 1,
) -> None:
    frames = []
    for sample in samples:
        value = max(-32768, min(32767, int(sample)))
        frames.append(struct.pack("<" + "h" * channels, *([value] * channels)))
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"".join(frames))


def _sine(seconds: float, sample_rate: int = 44100, amp: float = 0.4, freq: float = 440.0):
    count = int(sample_rate * seconds)
    full = 32767.0
    return [
        full * amp * math.sin(2 * math.pi * freq * index / sample_rate)
        for index in range(count)
    ]


def _silence(seconds: float, sample_rate: int = 44100):
    return [0] * int(sample_rate * seconds)


def _tone_config(**overrides) -> AudioQAConfig:
    values = default_audio_qa_config().__dict__.copy()
    values.update(overrides)
    return AudioQAConfig(**values)


def _runtime_for_seconds(seconds: float) -> ScriptRuntimeConfig:
    minutes = seconds / 60.0
    return ScriptRuntimeConfig(
        target_duration_minutes=minutes,
        min_duration_minutes=minutes * 0.9,
        max_duration_minutes=minutes * 1.1,
        words_per_minute=140.0,
    )


def _script_for_seconds(seconds: float) -> str:
    words = max(1, int(round((seconds / 60.0) * 140)))
    return "word " * words


class AudioQAFileTests(unittest.TestCase):
    def test_missing_file_fails(self):
        missing = ROOT / "content/output/audio/does_not_exist.mp3"
        report = evaluate_audio_qa(missing, script_text=None)
        self.assertEqual(report.status, "FAIL")
        self.assertFalse(report.probe.exists)
        self.assertIn("file_exists", [item.name for item in report.checks if item.status == "FAIL"])

    def test_empty_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.wav"
            path.write_bytes(b"")
            report = evaluate_audio_qa(path, script_text=None, config=_tone_config())
            self.assertEqual(report.status, "FAIL")
            self.assertFalse(report.probe.readable)

    def test_invalid_bytes_fail_readable_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "not-audio.mp3"
            path.write_bytes(b"this is not an audio bitstream")
            report = evaluate_audio_qa(path, script_text=None, config=_tone_config())
            self.assertEqual(report.status, "FAIL")
            self.assertFalse(report.probe.readable)
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertIn("file_readable", failed)
            self.assertIn("valid_audio", failed)


class AudioQAWavTests(unittest.TestCase):
    def test_valid_short_wav_passes_technical_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ok.wav"
            _write_wav(path, _sine(1.0))
            report = evaluate_audio_qa(
                path,
                script_text=_script_for_seconds(1.0),
                config=_tone_config(min_file_bytes=100),
                runtime_config=_runtime_for_seconds(1.0),
            )
            self.assertEqual(report.probe.sample_rate, 44100)
            self.assertEqual(report.probe.channels, 1)
            self.assertTrue(report.probe.readable)
            self.assertAlmostEqual(report.probe.duration_seconds, 1.0, places=2)
            self.assertTrue(report.waveform.available)
            self.assertEqual(report.status, "PASS")
            markdown = format_audio_qa_report(report)
            self.assertIn("# Overall Status", markdown)
            self.assertIn("PASS", markdown)
            self.assertIn("Sample rate:", markdown)

    def test_wrong_sample_rate_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rate.wav"
            _write_wav(path, _sine(0.5, sample_rate=22050), sample_rate=22050)
            report = evaluate_audio_qa(
                path,
                script_text=None,
                config=_tone_config(min_file_bytes=100, min_duration_seconds=0.1),
            )
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertIn("sample_rate", failed)

    def test_zero_length_wav_fails_valid_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "zero.wav"
            _write_wav(path, [])
            report = evaluate_audio_qa(path, script_text=None, config=_tone_config(min_file_bytes=1))
            self.assertEqual(report.status, "FAIL")
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertTrue("duration" in failed or "valid_audio" in failed)

    def test_silent_wav_fails_valid_audio_and_silence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "silent.wav"
            _write_wav(path, _silence(1.0))
            report = evaluate_audio_qa(
                path,
                script_text=None,
                config=_tone_config(min_file_bytes=100),
            )
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertIn("valid_audio", failed)
            self.assertIn("silence_gaps", failed)

    def test_clipped_wav_fails_clipping_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.wav"
            samples = [32767 if (index // 20) % 2 == 0 else -32768 for index in range(44100)]
            _write_wav(path, samples)
            report = evaluate_audio_qa(
                path,
                script_text=None,
                config=_tone_config(min_file_bytes=100),
            )
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertIn("clipping", failed)
            self.assertGreater(report.waveform.clipped_sample_ratio, 0.5)

    def test_long_interior_gap_fails_silence_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gap.wav"
            samples = _sine(0.4) + _silence(3.0) + _sine(0.4)
            _write_wav(path, samples)
            report = evaluate_audio_qa(
                path,
                script_text=None,
                config=_tone_config(min_file_bytes=100, max_interior_silence_seconds=2.5),
            )
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertIn("silence_gaps", failed)
            self.assertGreater(report.waveform.longest_interior_silence_seconds, 2.5)

    def test_stereo_wav_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stereo.wav"
            _write_wav(path, _sine(0.5), channels=2)
            report = evaluate_audio_qa(
                path,
                script_text=None,
                config=_tone_config(min_file_bytes=100, min_duration_seconds=0.1),
            )
            self.assertEqual(report.probe.channels, 2)
            channel_check = next(item for item in report.checks if item.name == "channel_count")
            self.assertEqual(channel_check.status, "PASS")

    def test_tiny_file_fails_size_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tiny.wav"
            _write_wav(path, _sine(0.05), sample_rate=44100)
            report = evaluate_audio_qa(
                path,
                script_text=None,
                config=_tone_config(min_file_bytes=200_000, min_duration_seconds=0.01),
            )
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertIn("file_size", failed)


class AudioQADurationVsScriptTests(unittest.TestCase):
    def test_duration_matches_script_runtime_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "match.wav"
            _write_wav(path, _sine(1.0))
            report = evaluate_audio_qa(
                path,
                script_text=_script_for_seconds(1.0),
                config=_tone_config(min_file_bytes=100, duration_tolerance_ratio=0.2),
                runtime_config=_runtime_for_seconds(1.0),
            )
            check = next(item for item in report.checks if item.name == "duration_vs_script_runtime")
            self.assertEqual(check.status, "PASS")
            self.assertEqual(report.status, "PASS")

    def test_duration_mismatch_against_script_runtime_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mismatch.wav"
            _write_wav(path, _sine(1.0))
            report = evaluate_audio_qa(
                path,
                script_text=_script_for_seconds(6.0),
                config=_tone_config(min_file_bytes=100, duration_tolerance_ratio=0.05),
                runtime_config=_runtime_for_seconds(6.0),
            )
            check = next(item for item in report.checks if item.name == "duration_vs_script_runtime")
            self.assertEqual(check.status, "FAIL")
            self.assertEqual(report.status, "FAIL")

    def test_empty_script_fails_runtime_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ok.wav"
            _write_wav(path, _sine(0.5))
            report = evaluate_audio_qa(
                path,
                script_text="   ",
                config=_tone_config(min_file_bytes=100, min_duration_seconds=0.1),
            )
            check = next(item for item in report.checks if item.name == "duration_vs_script_runtime")
            self.assertEqual(check.status, "FAIL")

    def test_require_audio_qa_pass_raises_on_failure(self):
        missing = ROOT / "content/output/audio/does_not_exist.mp3"
        with self.assertRaises(AudioQAError) as ctx:
            require_audio_qa_pass(missing, script_text="word " * 140)
        self.assertEqual(ctx.exception.report.status, "FAIL")


class AudioQAFactoryWiringTests(unittest.TestCase):
    def test_agent_defaults_to_v2_audio_script_and_report_paths(self):
        source = (ROOT / "agents/audio_qa_agent.py").read_text(encoding="utf-8")
        self.assertIn("miracles_supernatural_hi_v2.mp3", source)
        self.assertIn("miracles_supernatural_script_hi_v2.md", source)
        self.assertIn("miracles_supernatural_audio_qa_v2.md", source)
        self.assertIn("No ElevenLabs, OpenAI, Runway", source)

    def test_v2_script_is_the_runtime_reference_and_is_unchanged(self):
        script = V2_SCRIPT.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(script.split()), 850)
        self.assertLessEqual(len(script.split()), 950)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "placeholder.wav"
            _write_wav(path, _sine(0.5))
            before = V2_SCRIPT.read_text(encoding="utf-8")
            evaluate_audio_qa(path, script_text=script, config=_tone_config(min_file_bytes=100))
            after = V2_SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(before, after)


class ExistingLocalAudioTests(unittest.TestCase):
    @unittest.skipUnless(V1_AUDIO.exists(), "V1 MP3 is not present locally")
    def test_existing_v1_mp3_is_readable_but_fails_v2_runtime_window(self):
        script = V2_SCRIPT.read_text(encoding="utf-8")
        probe = probe_audio(V1_AUDIO)
        self.assertTrue(probe.exists)
        self.assertTrue(probe.readable)
        self.assertEqual(probe.sample_rate, 44100)
        self.assertGreater(probe.duration_seconds, 500)

        report = evaluate_audio_qa(V1_AUDIO, script_text=script)
        check = next(item for item in report.checks if item.name == "duration_vs_script_runtime")
        self.assertEqual(check.status, "FAIL")
        self.assertEqual(report.status, "FAIL")
        self.assertGreater(report.actual_duration_seconds, report.acceptable_max_seconds)

    @unittest.skipUnless(V2_AUDIO.exists(), "V2 MP3 has not been generated")
    def test_existing_v2_mp3_uses_v2_runtime_reference(self):
        script = V2_SCRIPT.read_text(encoding="utf-8")
        report = evaluate_audio_qa(V2_AUDIO, script_text=script)
        self.assertTrue(report.probe.readable)
        self.assertEqual(report.probe.sample_rate, 44100)
        markdown = format_audio_qa_report(report)
        self.assertIn("Duration vs Script Runtime", markdown)


if __name__ == "__main__":
    unittest.main()
