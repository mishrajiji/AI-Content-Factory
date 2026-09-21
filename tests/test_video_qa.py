import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import default_video_qa_config
from services.video_qa import (
    VideoQAError,
    VideoProbe,
    analyze_black_frames,
    evaluate_video_qa,
    format_video_qa_report,
    require_video_qa_pass,
)


def _qa(**overrides):
    values = default_video_qa_config().__dict__.copy()
    values.update(overrides)
    from config.settings import VideoQAConfig

    return VideoQAConfig(**values)


class VideoQAFileTests(unittest.TestCase):
    def test_missing_file_fails(self):
        missing = ROOT / "content/output/video/does_not_exist.mp4"
        report = evaluate_video_qa(missing, expected_duration_seconds=519.60, config=_qa())
        self.assertEqual(report.status, "FAIL")
        failed = {item.name for item in report.checks if item.status == "FAIL"}
        self.assertIn("file_exists", failed)
        self.assertIn("video_stream", failed)
        self.assertIn("audio_stream", failed)

    def test_empty_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.mp4"
            path.write_bytes(b"")
            report = evaluate_video_qa(path, config=_qa(min_file_bytes=1))
            self.assertEqual(report.status, "FAIL")
            self.assertFalse(report.probe.readable)

    def test_invalid_bytes_fail_readable_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "not-video.mp4"
            path.write_bytes(b"this is not a media container")
            report = evaluate_video_qa(path, config=_qa(min_file_bytes=10))
            self.assertEqual(report.status, "FAIL")
            failed = {item.name: item for item in report.checks if item.status == "FAIL"}
            self.assertIn("file_readable", failed)
            self.assertIn("video_stream", failed)
            self.assertIn("audio_stream", failed)

    def test_require_video_qa_pass_raises_on_failure(self):
        missing = ROOT / "content/output/video/does_not_exist.mp4"
        with self.assertRaises(VideoQAError) as ctx:
            require_video_qa_pass(missing, expected_duration_seconds=10, config=_qa())
        self.assertEqual(ctx.exception.report.status, "FAIL")

    def test_report_includes_required_sections(self):
        missing = ROOT / "content/output/video/does_not_exist.mp4"
        report = evaluate_video_qa(missing, config=_qa())
        markdown = format_video_qa_report(report)
        self.assertIn("# Overall Status", markdown)
        self.assertIn("FAIL", markdown)
        self.assertIn("Resolution:", markdown)
        self.assertIn("Frame rate:", markdown)
        self.assertIn("Audio stream:", markdown)


class VideoQAMetricTests(unittest.TestCase):
    def test_duration_mismatch_against_narration_fails(self):
        from services.video_qa import _check_duration_match

        probe = VideoProbe(
            path=Path("out.mp4"),
            exists=True,
            size_bytes=1000,
            readable=True,
            duration_seconds=10.0,
            width=1280,
            height=720,
            fps=24.0,
            has_video=True,
            has_audio=True,
            video_codec="h264",
            audio_codec="aac",
            audio_duration_seconds=10.0,
            video_duration_seconds=10.0,
            tool="test",
        )
        check = _check_duration_match(probe, 519.60, _qa(duration_tolerance_seconds=0.35))
        self.assertEqual(check.status, "FAIL")

    def test_audio_video_alignment_uses_tolerance(self):
        from services.video_qa import _check_av_alignment

        probe = VideoProbe(
            path=Path("out.mp4"),
            exists=True,
            size_bytes=1000,
            readable=True,
            duration_seconds=10.0,
            width=1280,
            height=720,
            fps=24.0,
            has_video=True,
            has_audio=True,
            video_codec="h264",
            audio_codec="aac",
            audio_duration_seconds=10.0,
            video_duration_seconds=10.2,
            tool="test",
        )
        check = _check_av_alignment(probe, _qa(duration_tolerance_seconds=0.35))
        self.assertEqual(check.status, "PASS")
        fail_check = _check_av_alignment(probe, _qa(duration_tolerance_seconds=0.05))
        self.assertEqual(fail_check.status, "FAIL")

    def test_black_frame_check_skips_without_ffmpeg(self):
        probe = VideoProbe(
            path=Path("out.mp4"),
            exists=True,
            size_bytes=1000,
            readable=True,
            duration_seconds=10.0,
            width=1280,
            height=720,
            fps=24.0,
            has_video=True,
            has_audio=True,
            video_codec="h264",
            audio_codec="aac",
            audio_duration_seconds=10.0,
            video_duration_seconds=10.0,
            tool="test",
        )
        analysis = analyze_black_frames(Path("out.mp4"), probe)
        if analysis.available:
            self.assertIsNotNone(analysis.black_ratio)
        else:
            self.assertIn("ffmpeg", (analysis.reason or "").lower())


class VideoQAAgentWiringTests(unittest.TestCase):
    def test_agent_defaults_to_v1_output_and_stays_local(self):
        source = (ROOT / "agents/video_qa_agent.py").read_text(encoding="utf-8")
        self.assertIn("miracles_supernatural_v1.mp4", source)
        self.assertIn("No ElevenLabs, OpenAI, Runway", source)
        self.assertIn("miracles_supernatural_hi_v3.mp3", source)


if __name__ == "__main__":
    unittest.main()
