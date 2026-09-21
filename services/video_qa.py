"""Local video QA for assembled MP4 files. No network or paid APIs."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from config.settings import VideoQAConfig, load_video_qa_config
from services.audio_qa import format_duration_seconds


class VideoQAError(ValueError):
    """Raised when assembled video fails the local QA gate."""

    def __init__(self, report: "VideoQAReport") -> None:
        self.report = report
        super().__init__(report.reason or "Video failed QA.")


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str
    detail: str

    @property
    def passed(self) -> bool:
        return self.status != "FAIL"


@dataclass(frozen=True)
class VideoProbe:
    path: Path
    exists: bool
    size_bytes: int
    readable: bool
    duration_seconds: Optional[float]
    width: Optional[int]
    height: Optional[int]
    fps: Optional[float]
    has_video: bool
    has_audio: bool
    video_codec: Optional[str]
    audio_codec: Optional[str]
    audio_duration_seconds: Optional[float]
    video_duration_seconds: Optional[float]
    tool: Optional[str]
    error: Optional[str] = None


@dataclass(frozen=True)
class BlackFrameAnalysis:
    available: bool
    black_ratio: Optional[float] = None
    tool: Optional[str] = None
    reason: Optional[str] = None


@dataclass(frozen=True)
class VideoQAReport:
    status: str
    video_path: Path
    checks: tuple[CheckResult, ...]
    probe: VideoProbe
    black_frames: BlackFrameAnalysis
    expected_duration_seconds: Optional[float] = None
    limitations: tuple[str, ...] = field(default_factory=tuple)
    reason: Optional[str] = None

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


def evaluate_video_qa(
    video_path: Path,
    *,
    expected_duration_seconds: Optional[float] = None,
    config: Optional[VideoQAConfig] = None,
) -> VideoQAReport:
    qa = config or load_video_qa_config()
    qa.validate()
    path = Path(video_path)
    probe = probe_video(path)
    black = analyze_black_frames(path, probe)
    checks, limitations, reason = _run_checks(probe, black, expected_duration_seconds, qa)
    failed = [item for item in checks if item.status == "FAIL"]
    status = "FAIL" if failed else "PASS"
    if status == "PASS":
        reason = None
    return VideoQAReport(
        status=status,
        video_path=path,
        checks=tuple(checks),
        probe=probe,
        black_frames=black,
        expected_duration_seconds=expected_duration_seconds,
        limitations=tuple(limitations),
        reason=reason,
    )


def require_video_qa_pass(
    video_path: Path,
    *,
    expected_duration_seconds: Optional[float] = None,
    config: Optional[VideoQAConfig] = None,
) -> VideoQAReport:
    report = evaluate_video_qa(
        video_path,
        expected_duration_seconds=expected_duration_seconds,
        config=config,
    )
    if not report.passed:
        raise VideoQAError(report)
    return report


def format_video_qa_report(report: VideoQAReport) -> str:
    findings = [item for item in report.checks if item.status == "FAIL"]
    skipped = [item for item in report.checks if item.status == "SKIPPED"]
    finding_block = (
        "\n".join(f"- {item.name}: {item.detail}" for item in findings) if findings else "None."
    )
    skipped_block = (
        "\n".join(f"- {item.name}: {item.detail}" for item in skipped) if skipped else "None."
    )
    limitations_block = (
        "\n".join(f"- {item}" for item in report.limitations) if report.limitations else "None."
    )
    check_lines = [f"- {item.name}: {item.status} — {item.detail}" for item in report.checks]
    probe = report.probe
    return "\n".join(
        [
            "# Overall Status",
            "",
            report.status,
            "",
            "# Video File",
            "",
            f"- Path: {probe.path}",
            f"- Exists: {'yes' if probe.exists else 'no'}",
            f"- Readable/playable: {'yes' if probe.readable else 'no'}",
            f"- Size: {probe.size_bytes} bytes",
            f"- Probe tool: {probe.tool or 'none'}",
            "",
            "# Technical Metrics",
            "",
            f"- Duration: {format_duration_seconds(probe.duration_seconds)}",
            f"- Resolution: {_resolution(probe)}",
            f"- Frame rate: {probe.fps if probe.fps is not None else 'unknown'} fps",
            f"- Video stream: {'yes' if probe.has_video else 'no'}",
            f"- Audio stream: {'yes' if probe.has_audio else 'no'}",
            f"- Video codec: {probe.video_codec or 'unknown'}",
            f"- Audio codec: {probe.audio_codec or 'unknown'}",
            "",
            "# Checks",
            "",
            *check_lines,
            "",
            "# Findings",
            "",
            finding_block,
            "",
            "# Skipped Checks",
            "",
            skipped_block,
            "",
            "# Limitations",
            "",
            limitations_block,
            "",
            "# Reason",
            "",
            report.reason if report.reason else "None.",
            "",
        ]
    )


def probe_video(path: Path) -> VideoProbe:
    path = Path(path)
    if not path.exists():
        return _empty_probe(path, exists=False, error="File does not exist.")
    size_bytes = path.stat().st_size
    if size_bytes <= 0:
        return _empty_probe(path, exists=True, error="File is empty.", size_bytes=0)

    errors: list[str] = []
    ffprobe_probe = _probe_ffprobe(path, size_bytes)
    if ffprobe_probe is not None:
        if ffprobe_probe.readable:
            return ffprobe_probe
        if ffprobe_probe.error:
            errors.append(ffprobe_probe.error)

    box_probe = _probe_mp4_boxes(path, size_bytes)
    if box_probe.readable:
        return box_probe
    if box_probe.error:
        errors.append(box_probe.error)

    return _empty_probe(
        path,
        exists=True,
        size_bytes=size_bytes,
        error="; ".join(errors) if errors else "Could not parse video metadata.",
    )


def analyze_black_frames(path: Path, probe: VideoProbe) -> BlackFrameAnalysis:
    if not probe.exists or not probe.readable:
        return BlackFrameAnalysis(
            available=False,
            reason="Video is missing or unreadable, so black-frame detection was skipped.",
        )
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return BlackFrameAnalysis(
            available=False,
            reason="Black-frame detection needs ffmpeg (blackdetect). ffmpeg was not found.",
        )
    try:
        completed = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-i",
                str(path),
                "-vf",
                "blackdetect=d=0.2:pic_th=0.98:pix_th=0.10",
                "-an",
                "-f",
                "null",
                "-",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return BlackFrameAnalysis(available=False, tool="ffmpeg", reason=str(exc))

    output = (completed.stderr or "") + "\n" + (completed.stdout or "")
    black_seconds = 0.0
    for line in output.splitlines():
        if "blackdetect" not in line.lower() and "black_duration" not in line:
            continue
        marker = "black_duration:"
        if marker not in line:
            continue
        try:
            black_seconds += float(line.split(marker, 1)[1].split()[0])
        except (TypeError, ValueError, IndexError):
            continue
    duration = probe.duration_seconds or 0.0
    ratio = (black_seconds / duration) if duration > 0 else 0.0
    return BlackFrameAnalysis(
        available=True,
        black_ratio=ratio,
        tool="ffmpeg",
    )


def _run_checks(
    probe: VideoProbe,
    black: BlackFrameAnalysis,
    expected_duration: Optional[float],
    config: VideoQAConfig,
) -> tuple[list[CheckResult], list[str], Optional[str]]:
    checks: list[CheckResult] = []
    limitations: list[str] = []
    checks.append(_check_exists(probe))
    checks.append(_check_readable(probe))
    checks.append(_check_file_size(probe, config))
    checks.append(_check_video_stream(probe))
    checks.append(_check_audio_stream(probe))
    checks.append(_check_duration(probe, config))
    checks.append(_check_resolution(probe, config))
    checks.append(_check_fps(probe, config))
    checks.append(_check_av_alignment(probe, config))
    checks.append(_check_duration_match(probe, expected_duration, config))
    black_check, black_limit = _check_black_frames(black, config)
    checks.append(black_check)
    if black_limit:
        limitations.append(black_limit)

    failed = [item for item in checks if item.status == "FAIL"]
    reason = None
    if failed:
        reason = "; ".join(f"{item.name}: {item.detail}" for item in failed)
    return checks, limitations, reason


def _check_exists(probe: VideoProbe) -> CheckResult:
    if probe.exists:
        return CheckResult("file_exists", "PASS", f"Found {probe.path}")
    return CheckResult("file_exists", "FAIL", f"Video file does not exist: {probe.path}")


def _check_readable(probe: VideoProbe) -> CheckResult:
    if probe.readable:
        tool = f" via {probe.tool}" if probe.tool else ""
        return CheckResult("file_readable", "PASS", f"File parsed as playable video{tool}.")
    return CheckResult(
        "file_readable",
        "FAIL",
        probe.error or "File exists but could not be parsed as playable video.",
    )


def _check_file_size(probe: VideoProbe, config: VideoQAConfig) -> CheckResult:
    if not probe.exists:
        return CheckResult("file_size", "FAIL", "Cannot measure size because the file is missing.")
    size = probe.size_bytes
    if size < config.min_file_bytes:
        return CheckResult(
            "file_size",
            "FAIL",
            f"{size} bytes is below the minimum of {config.min_file_bytes} bytes.",
        )
    if size > config.max_file_bytes:
        return CheckResult(
            "file_size",
            "FAIL",
            f"{size} bytes exceeds the maximum of {config.max_file_bytes} bytes.",
        )
    return CheckResult("file_size", "PASS", f"{size} bytes is within bounds.")


def _check_video_stream(probe: VideoProbe) -> CheckResult:
    if probe.has_video:
        return CheckResult("video_stream", "PASS", f"Video stream present ({probe.video_codec or 'unknown'}).")
    return CheckResult("video_stream", "FAIL", "No video stream was found.")


def _check_audio_stream(probe: VideoProbe) -> CheckResult:
    if probe.has_audio:
        return CheckResult("audio_stream", "PASS", f"Audio stream present ({probe.audio_codec or 'unknown'}).")
    return CheckResult("audio_stream", "FAIL", "No audio stream was found.")


def _check_duration(probe: VideoProbe, config: VideoQAConfig) -> CheckResult:
    if probe.duration_seconds is None:
        return CheckResult("duration", "FAIL", probe.error or "Could not measure duration.")
    if probe.duration_seconds < config.min_duration_seconds:
        return CheckResult(
            "duration",
            "FAIL",
            f"{format_duration_seconds(probe.duration_seconds)} is below the "
            f"minimum of {config.min_duration_seconds:.2f} seconds.",
        )
    return CheckResult("duration", "PASS", format_duration_seconds(probe.duration_seconds))


def _check_resolution(probe: VideoProbe, config: VideoQAConfig) -> CheckResult:
    if not probe.width or not probe.height:
        return CheckResult("resolution", "FAIL", "Could not determine resolution.")
    if probe.width != config.expected_width or probe.height != config.expected_height:
        return CheckResult(
            "resolution",
            "FAIL",
            f"{probe.width}x{probe.height} does not match expected "
            f"{config.expected_width}x{config.expected_height}.",
        )
    return CheckResult("resolution", "PASS", f"{probe.width}x{probe.height}")


def _check_fps(probe: VideoProbe, config: VideoQAConfig) -> CheckResult:
    if config.expected_fps is None:
        if probe.fps is None:
            return CheckResult("frame_rate", "SKIPPED", "Frame rate was not measured.")
        return CheckResult("frame_rate", "PASS", f"{probe.fps:.3f} fps")
    if probe.fps is None:
        return CheckResult("frame_rate", "FAIL", "Could not determine frame rate.")
    if abs(probe.fps - config.expected_fps) > 0.15:
        return CheckResult(
            "frame_rate",
            "FAIL",
            f"{probe.fps:.3f} fps does not match expected {config.expected_fps:.3f} fps.",
        )
    return CheckResult("frame_rate", "PASS", f"{probe.fps:.3f} fps")


def _check_av_alignment(probe: VideoProbe, config: VideoQAConfig) -> CheckResult:
    if not probe.has_audio or not probe.has_video:
        return CheckResult(
            "audio_video_alignment",
            "FAIL",
            "Cannot compare audio and video durations because a stream is missing.",
        )
    audio_dur = probe.audio_duration_seconds
    video_dur = probe.video_duration_seconds
    if audio_dur is None or video_dur is None:
        return CheckResult(
            "audio_video_alignment",
            "SKIPPED",
            "Stream durations were not reported separately.",
        )
    delta = abs(audio_dur - video_dur)
    if delta > config.duration_tolerance_seconds:
        return CheckResult(
            "audio_video_alignment",
            "FAIL",
            f"Audio {format_duration_seconds(audio_dur)} and video "
            f"{format_duration_seconds(video_dur)} differ by {delta:.2f}s.",
        )
    return CheckResult(
        "audio_video_alignment",
        "PASS",
        f"Audio and video durations differ by {delta:.2f}s.",
    )


def _check_duration_match(
    probe: VideoProbe,
    expected_duration: Optional[float],
    config: VideoQAConfig,
) -> CheckResult:
    if expected_duration is None:
        return CheckResult(
            "duration_vs_narration",
            "SKIPPED",
            "No expected narration duration was provided.",
        )
    if probe.duration_seconds is None:
        return CheckResult(
            "duration_vs_narration",
            "FAIL",
            "Cannot compare duration because the video duration is unknown.",
        )
    delta = abs(probe.duration_seconds - expected_duration)
    if delta > config.duration_tolerance_seconds:
        return CheckResult(
            "duration_vs_narration",
            "FAIL",
            f"Video {format_duration_seconds(probe.duration_seconds)} differs from narration "
            f"{format_duration_seconds(expected_duration)} by {delta:.2f}s.",
        )
    return CheckResult(
        "duration_vs_narration",
        "PASS",
        f"Video duration matches narration within {config.duration_tolerance_seconds:.2f}s.",
    )


def _check_black_frames(
    black: BlackFrameAnalysis, config: VideoQAConfig
) -> tuple[CheckResult, Optional[str]]:
    if not black.available:
        detail = black.reason or "Black-frame check skipped."
        return CheckResult("black_frames", "SKIPPED", detail), detail
    ratio = black.black_ratio or 0.0
    if ratio >= config.black_frame_ratio_fail:
        return (
            CheckResult(
                "black_frames",
                "FAIL",
                f"About {ratio:.1%} of the timeline looks like black/missing visual.",
            ),
            None,
        )
    return (
        CheckResult("black_frames", "PASS", f"Black-frame ratio {ratio:.2%} is within bounds."),
        None,
    )


def _probe_ffprobe(path: Path, size_bytes: int) -> Optional[VideoProbe]:
    binary = shutil.which("ffprobe")
    if not binary:
        return None
    try:
        completed = subprocess.run(
            [
                binary,
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _empty_probe(path, True, size_bytes, str(exc), tool="ffprobe")
    if completed.returncode != 0:
        return _empty_probe(
            path,
            True,
            size_bytes,
            (completed.stderr or "ffprobe failed").strip()[:300],
            tool="ffprobe",
        )
    try:
        payload = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        return _empty_probe(path, True, size_bytes, f"ffprobe JSON was invalid: {exc}", tool="ffprobe")

    streams = payload.get("streams") or []
    fmt = payload.get("format") or {}
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    audio_streams = [item for item in streams if item.get("codec_type") == "audio"]
    video = video_streams[0] if video_streams else {}
    audio = audio_streams[0] if audio_streams else {}
    duration = _maybe_float(fmt.get("duration")) or _maybe_float(video.get("duration"))
    video_duration = _maybe_float(video.get("duration")) or duration
    audio_duration = _maybe_float(audio.get("duration")) or _maybe_float(fmt.get("duration"))
    fps = _parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate"))
    width = _maybe_int(video.get("width"))
    height = _maybe_int(video.get("height"))
    readable = bool(video_streams) and duration is not None and duration > 0
    return VideoProbe(
        path=path,
        exists=True,
        size_bytes=size_bytes,
        readable=readable,
        duration_seconds=duration,
        width=width,
        height=height,
        fps=fps,
        has_video=bool(video_streams),
        has_audio=bool(audio_streams),
        video_codec=video.get("codec_name"),
        audio_codec=audio.get("codec_name"),
        audio_duration_seconds=audio_duration if audio_streams else None,
        video_duration_seconds=video_duration if video_streams else None,
        tool="ffprobe",
        error=None if readable else "ffprobe did not report a usable video duration.",
    )


def _probe_mp4_boxes(path: Path, size_bytes: int) -> VideoProbe:
    data = path.read_bytes()
    try:
        parsed = _parse_mp4(data)
    except Exception as exc:
        return _empty_probe(path, True, size_bytes, f"MP4 parse failed: {exc}", tool="mp4-boxes")
    readable = bool(parsed.get("has_video")) and (parsed.get("duration_seconds") or 0) > 0
    return VideoProbe(
        path=path,
        exists=True,
        size_bytes=size_bytes,
        readable=readable,
        duration_seconds=parsed.get("duration_seconds"),
        width=parsed.get("width"),
        height=parsed.get("height"),
        fps=parsed.get("fps"),
        has_video=bool(parsed.get("has_video")),
        has_audio=bool(parsed.get("has_audio")),
        video_codec=parsed.get("video_codec"),
        audio_codec=parsed.get("audio_codec"),
        audio_duration_seconds=parsed.get("audio_duration_seconds"),
        video_duration_seconds=parsed.get("video_duration_seconds"),
        tool="mp4-boxes",
        error=None if readable else "MP4 boxes did not contain a usable video track.",
    )


def _parse_mp4(data: bytes) -> dict[str, object]:
    result: dict[str, object] = {
        "has_video": False,
        "has_audio": False,
        "duration_seconds": None,
        "width": None,
        "height": None,
        "fps": None,
        "video_codec": None,
        "audio_codec": None,
        "audio_duration_seconds": None,
        "video_duration_seconds": None,
    }
    if len(data) < 8:
        return result

    def walk(start: int, end: int, parents: tuple[bytes, ...]) -> None:
        index = start
        while index + 8 <= end:
            size = struct.unpack(">I", data[index : index + 4])[0]
            box_type = data[index + 4 : index + 8]
            header = 8
            if size == 1 and index + 16 <= end:
                size = struct.unpack(">Q", data[index + 8 : index + 16])[0]
                header = 16
            elif size == 0:
                size = end - index
            if size < header:
                break
            box_end = min(end, index + size)
            payload_start = index + header
            next_parents = parents + (box_type,)
            if box_type == b"mvhd":
                timescale, duration = _mvhd_times(data[payload_start:box_end])
                if timescale:
                    result["duration_seconds"] = duration / float(timescale)
            elif box_type == b"tkhd":
                width, height = _tkhd_size(data[payload_start:box_end])
                if width and height and not result["width"]:
                    result["width"] = width
                    result["height"] = height
            elif box_type == b"hdlr":
                if payload_start + 12 <= box_end:
                    subtype = data[payload_start + 8 : payload_start + 12]
                    if subtype == b"vide":
                        result["has_video"] = True
                    elif subtype == b"soun":
                        result["has_audio"] = True
            elif box_type == b"mdhd":
                timescale, duration = _mdhd_times(data[payload_start:box_end])
                seconds = duration / float(timescale) if timescale else None
                if b"trak" in parents and seconds is not None:
                    if result["has_video"] and result.get("video_duration_seconds") is None:
                        result["video_duration_seconds"] = seconds
                    elif result["has_audio"] and result.get("audio_duration_seconds") is None:
                        result["audio_duration_seconds"] = seconds
            elif box_type in {b"avc1", b"hvc1", b"hev1", b"mp4v", b"vp09"}:
                result["video_codec"] = box_type.decode("ascii", errors="ignore")
            elif box_type in {b"mp4a", b"aac ", b"samr"}:
                result["audio_codec"] = box_type.decode("ascii", errors="ignore")
            if box_type in {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"stsd"} or box_type == b"mdat":
                if box_type != b"mdat":
                    walk(payload_start, box_end, next_parents)
            elif box_type in {b"moov", b"trak", b"mdia", b"minf", b"stbl"}:
                walk(payload_start, box_end, next_parents)
            index += size

    walk(0, len(data), ())
    return result


def _mvhd_times(payload: bytes) -> tuple[int, int]:
    if len(payload) < 20:
        return 0, 0
    version = payload[0]
    if version == 1 and len(payload) >= 32:
        timescale = struct.unpack(">I", payload[20:24])[0]
        duration = struct.unpack(">Q", payload[24:32])[0]
        return timescale, duration
    timescale = struct.unpack(">I", payload[12:16])[0]
    duration = struct.unpack(">I", payload[16:20])[0]
    return timescale, duration


def _mdhd_times(payload: bytes) -> tuple[int, int]:
    return _mvhd_times(payload)


def _tkhd_size(payload: bytes) -> tuple[Optional[int], Optional[int]]:
    if len(payload) < 84:
        return None, None
    version = payload[0]
    offset = 84 if version == 0 else 96
    if len(payload) < offset + 8:
        return None, None
    width = struct.unpack(">I", payload[offset : offset + 4])[0] >> 16
    height = struct.unpack(">I", payload[offset + 4 : offset + 8])[0] >> 16
    if width <= 0 or height <= 0:
        return None, None
    return width, height


def _empty_probe(
    path: Path,
    exists: bool,
    size_bytes: int = 0,
    error: Optional[str] = None,
    tool: Optional[str] = None,
) -> VideoProbe:
    return VideoProbe(
        path=path,
        exists=exists,
        size_bytes=size_bytes,
        readable=False,
        duration_seconds=None,
        width=None,
        height=None,
        fps=None,
        has_video=False,
        has_audio=False,
        video_codec=None,
        audio_codec=None,
        audio_duration_seconds=None,
        video_duration_seconds=None,
        tool=tool,
        error=error,
    )


def _resolution(probe: VideoProbe) -> str:
    if probe.width and probe.height:
        return f"{probe.width}x{probe.height}"
    return "unknown"


def _parse_fps(value: object) -> Optional[float]:
    if not value or value == "0/0":
        return None
    text = str(value)
    if "/" in text:
        num, den = text.split("/", 1)
        try:
            denom = float(den)
            if denom == 0:
                return None
            return float(num) / denom
        except ValueError:
            return None
    try:
        return float(text)
    except ValueError:
        return None


def _maybe_float(value: object) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _maybe_int(value: object) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None
