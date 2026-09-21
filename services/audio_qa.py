"""Local audio QA for generated TTS files. No network or paid APIs."""

from __future__ import annotations

import array
import json
import math
import re
import shutil
import struct
import subprocess
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

from config.settings import AudioQAConfig, ScriptRuntimeConfig, load_audio_qa_config
from services.script_runtime import (
    ScriptRuntimeReport,
    evaluate_script_runtime,
    format_duration_minutes,
)


class AudioQAError(ValueError):
    """Raised when generated audio fails the local QA gate."""

    def __init__(self, report: "AudioQAReport") -> None:
        self.report = report
        super().__init__(report.reason or "Audio failed QA.")


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str
    detail: str

    @property
    def passed(self) -> bool:
        return self.status != "FAIL"


@dataclass(frozen=True)
class AudioProbe:
    path: Path
    exists: bool
    size_bytes: int
    readable: bool
    duration_seconds: Optional[float]
    sample_rate: Optional[int]
    channels: Optional[int]
    bit_rate: Optional[int]
    format_name: Optional[str]
    tool: Optional[str]
    error: Optional[str] = None


@dataclass(frozen=True)
class WaveformAnalysis:
    available: bool
    peak_ratio: Optional[float] = None
    clipped_sample_ratio: Optional[float] = None
    longest_interior_silence_seconds: Optional[float] = None
    leading_silence_seconds: Optional[float] = None
    trailing_silence_seconds: Optional[float] = None
    is_all_silence: bool = False
    decoder: Optional[str] = None
    reason: Optional[str] = None


@dataclass(frozen=True)
class AudioQAReport:
    status: str
    audio_path: Path
    checks: tuple[CheckResult, ...]
    probe: AudioProbe
    waveform: WaveformAnalysis
    runtime: Optional[ScriptRuntimeReport] = None
    actual_duration_seconds: Optional[float] = None
    expected_duration_seconds: Optional[float] = None
    acceptable_min_seconds: Optional[float] = None
    acceptable_max_seconds: Optional[float] = None
    limitations: tuple[str, ...] = field(default_factory=tuple)
    reason: Optional[str] = None

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


# MPEG-1 Layer III bitrate (kbps) and sample-rate tables.
_MP3_BITRATE_KBS = {
    (3, 1): [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
    (3, 2): [0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384],
    (3, 3): [0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448],
    (2, 1): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],
    (2, 2): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],
    (2, 3): [0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256],
}
_MP3_SAMPLE_RATES = {
    3: [44100, 48000, 32000],
    2: [22050, 24000, 16000],
    0: [11025, 12000, 8000],
}


def format_duration_seconds(seconds: Optional[float]) -> str:
    if seconds is None:
        return "unknown"
    if seconds < 0:
        seconds = 0.0
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    return f"{seconds:.2f} seconds ({mins}m {secs:02d}s)"


def evaluate_audio_qa(
    audio_path: Path,
    script_text: Optional[str] = None,
    config: Optional[AudioQAConfig] = None,
    runtime_config: Optional[ScriptRuntimeConfig] = None,
) -> AudioQAReport:
    """Score a local MP3/WAV file against technical and runtime expectations."""
    qa = config or load_audio_qa_config()
    qa.validate()

    path = Path(audio_path)
    probe = probe_audio(path)
    waveform = analyze_waveform(path, probe, qa)

    runtime = None
    if script_text is not None:
        runtime = evaluate_script_runtime(script_text, config=runtime_config)

    checks, limitations, reason = _run_checks(probe, waveform, runtime, qa)
    failed = [item for item in checks if item.status == "FAIL"]
    status = "FAIL" if failed else "PASS"
    if status == "PASS":
        reason = None

    expected = None
    actual = probe.duration_seconds
    acceptable_min = None
    acceptable_max = None
    if runtime is not None and runtime.word_count > 0:
        expected = runtime.estimated_duration_minutes * 60.0
        acceptable_min, acceptable_max = _acceptable_duration_window(runtime, qa)

    return AudioQAReport(
        status=status,
        audio_path=path,
        checks=tuple(checks),
        probe=probe,
        waveform=waveform,
        runtime=runtime,
        actual_duration_seconds=actual,
        expected_duration_seconds=expected,
        acceptable_min_seconds=acceptable_min,
        acceptable_max_seconds=acceptable_max,
        limitations=tuple(limitations),
        reason=reason,
    )


def require_audio_qa_pass(
    audio_path: Path,
    script_text: Optional[str] = None,
    config: Optional[AudioQAConfig] = None,
    runtime_config: Optional[ScriptRuntimeConfig] = None,
) -> AudioQAReport:
    """Return the report if it passes; otherwise raise AudioQAError."""
    report = evaluate_audio_qa(
        audio_path,
        script_text=script_text,
        config=config,
        runtime_config=runtime_config,
    )
    if not report.passed:
        raise AudioQAError(report)
    return report


def format_audio_qa_report(report: AudioQAReport) -> str:
    findings = [item for item in report.checks if item.status == "FAIL"]
    skipped = [item for item in report.checks if item.status == "SKIPPED"]
    finding_block = (
        "\n".join(f"- {item.name}: {item.detail}" for item in findings)
        if findings
        else "None."
    )
    skipped_block = (
        "\n".join(f"- {item.name}: {item.detail}" for item in skipped)
        if skipped
        else "None."
    )
    limitations_block = (
        "\n".join(f"- {item}" for item in report.limitations)
        if report.limitations
        else "None."
    )
    runtime_lines = _format_runtime_section(report)
    check_lines = [f"- {item.name}: {item.status} — {item.detail}" for item in report.checks]
    probe = report.probe
    waveform = report.waveform

    return "\n".join(
        [
            "# Overall Status",
            "",
            report.status,
            "",
            "# Audio File",
            "",
            f"- Path: {probe.path}",
            f"- Exists: {'yes' if probe.exists else 'no'}",
            f"- Readable/playable: {'yes' if probe.readable else 'no'}",
            f"- Size: {probe.size_bytes} bytes",
            f"- Format: {probe.format_name or 'unknown'}",
            f"- Probe tool: {probe.tool or 'none'}",
            "",
            "# Technical Metrics",
            "",
            f"- Duration: {format_duration_seconds(probe.duration_seconds)}",
            f"- Sample rate: {probe.sample_rate if probe.sample_rate else 'unknown'} Hz",
            f"- Channel count: {probe.channels if probe.channels else 'unknown'}",
            f"- Bit rate: {probe.bit_rate if probe.bit_rate else 'unknown'} bps",
            f"- Waveform decoder: {waveform.decoder or 'unavailable'}",
            "",
            "# Checks",
            "",
            *check_lines,
            "",
            "# Duration vs Script Runtime",
            "",
            *runtime_lines,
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


def probe_audio(path: Path) -> AudioProbe:
    """Inspect a local audio file without calling a cloud API."""
    path = Path(path)
    if not path.exists():
        return AudioProbe(
            path=path,
            exists=False,
            size_bytes=0,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name=None,
            tool=None,
            error="File does not exist.",
        )

    size_bytes = path.stat().st_size
    if size_bytes <= 0:
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=0,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name=None,
            tool=None,
            error="File is empty.",
        )

    suffix = path.suffix.lower()
    errors = []

    if suffix in {".wav", ".wave"}:
        wav_probe = _probe_wav(path, size_bytes)
        if wav_probe.readable:
            return wav_probe
        if wav_probe.error:
            errors.append(wav_probe.error)

    afinfo_probe = _probe_afinfo(path, size_bytes)
    if afinfo_probe is not None:
        if afinfo_probe.readable:
            return afinfo_probe
        if afinfo_probe.error:
            errors.append(afinfo_probe.error)

    ffprobe_probe = _probe_ffprobe(path, size_bytes)
    if ffprobe_probe is not None:
        if ffprobe_probe.readable:
            return ffprobe_probe
        if ffprobe_probe.error:
            errors.append(ffprobe_probe.error)

    if suffix in {".mp3", ".mpg", ".mpeg"}:
        mp3_probe = _probe_mp3_frames(path, size_bytes)
        if mp3_probe.readable:
            return mp3_probe
        if mp3_probe.error:
            errors.append(mp3_probe.error)

    return AudioProbe(
        path=path,
        exists=True,
        size_bytes=size_bytes,
        readable=False,
        duration_seconds=None,
        sample_rate=None,
        channels=None,
        bit_rate=None,
        format_name=suffix.lstrip(".") or None,
        tool=None,
        error="; ".join(errors) if errors else "Could not parse audio metadata.",
    )


def analyze_waveform(path: Path, probe: AudioProbe, config: AudioQAConfig) -> WaveformAnalysis:
    """Decode PCM when a local decoder exists; otherwise skip quality checks."""
    if not probe.exists or not probe.readable:
        return WaveformAnalysis(
            available=False,
            reason="Audio is missing or not readable, so waveform checks were skipped.",
        )

    path = Path(path)
    try:
        if path.suffix.lower() in {".wav", ".wave"} and _wav_is_pcm(path):
            return _analyze_wav_pcm(path, config, decoder="wave")
    except Exception as exc:
        wav_error = str(exc)
    else:
        wav_error = None

    decoder = _select_decoder()
    if decoder is None:
        reason = (
            "Clipping and silence checks need a local decoder "
            "(macOS afconvert or ffmpeg). Neither was found."
        )
        if wav_error:
            reason = f"{reason} Direct WAV analysis failed: {wav_error}"
        return WaveformAnalysis(available=False, reason=reason)

    try:
        with tempfile.TemporaryDirectory(prefix="audio-qa-") as tmp:
            decoded = Path(tmp) / "decoded.wav"
            _decode_to_wav(path, decoded, decoder)
            return _analyze_wav_pcm(decoded, config, decoder=decoder)
    except Exception as exc:
        return WaveformAnalysis(
            available=False,
            decoder=decoder,
            reason=f"Local decode failed ({decoder}): {exc}",
        )


def _run_checks(
    probe: AudioProbe,
    waveform: WaveformAnalysis,
    runtime: Optional[ScriptRuntimeReport],
    config: AudioQAConfig,
) -> tuple[list[CheckResult], list[str], Optional[str]]:
    checks: list[CheckResult] = []
    limitations: list[str] = []

    checks.append(_check_exists(probe))
    checks.append(_check_readable(probe))
    checks.append(_check_file_size(probe, config))
    checks.append(_check_duration(probe, config))
    checks.append(_check_sample_rate(probe, config))
    checks.append(_check_channels(probe, config))
    checks.append(_check_valid_audio(probe, waveform, config))
    clip_check, clip_limit = _check_clipping(waveform, config)
    checks.append(clip_check)
    if clip_limit:
        limitations.append(clip_limit)
    silence_check, silence_limit = _check_silence(waveform, config)
    checks.append(silence_check)
    if silence_limit:
        limitations.append(silence_limit)
    checks.append(_check_duration_vs_script(probe, runtime, config))

    failed = [item for item in checks if item.status == "FAIL"]
    reason = None
    if failed:
        reason = "; ".join(f"{item.name}: {item.detail}" for item in failed)
    return checks, limitations, reason


def _check_exists(probe: AudioProbe) -> CheckResult:
    if probe.exists:
        return CheckResult("file_exists", "PASS", f"Found {probe.path}")
    return CheckResult("file_exists", "FAIL", f"Audio file does not exist: {probe.path}")


def _check_readable(probe: AudioProbe) -> CheckResult:
    if probe.readable:
        tool = f" via {probe.tool}" if probe.tool else ""
        return CheckResult(
            "file_readable",
            "PASS",
            f"File parsed as playable {probe.format_name or 'audio'}{tool}.",
        )
    return CheckResult(
        "file_readable",
        "FAIL",
        probe.error or "File exists but could not be parsed as playable audio.",
    )


def _check_file_size(probe: AudioProbe, config: AudioQAConfig) -> CheckResult:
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


def _check_duration(probe: AudioProbe, config: AudioQAConfig) -> CheckResult:
    if probe.duration_seconds is None:
        return CheckResult(
            "duration",
            "FAIL",
            probe.error or "Could not measure duration.",
        )
    if probe.duration_seconds < config.min_duration_seconds:
        return CheckResult(
            "duration",
            "FAIL",
            f"{format_duration_seconds(probe.duration_seconds)} is below the "
            f"minimum of {config.min_duration_seconds:.2f} seconds.",
        )
    return CheckResult(
        "duration",
        "PASS",
        format_duration_seconds(probe.duration_seconds),
    )


def _check_sample_rate(probe: AudioProbe, config: AudioQAConfig) -> CheckResult:
    if probe.sample_rate is None:
        return CheckResult("sample_rate", "FAIL", "Could not determine sample rate.")
    if probe.sample_rate < 16000:
        return CheckResult(
            "sample_rate",
            "FAIL",
            f"{probe.sample_rate} Hz is too low for voice-over output.",
        )
    if config.expected_sample_rate and probe.sample_rate != config.expected_sample_rate:
        return CheckResult(
            "sample_rate",
            "FAIL",
            f"{probe.sample_rate} Hz does not match expected {config.expected_sample_rate} Hz.",
        )
    return CheckResult("sample_rate", "PASS", f"{probe.sample_rate} Hz")


def _check_channels(probe: AudioProbe, config: AudioQAConfig) -> CheckResult:
    if probe.channels is None:
        return CheckResult("channel_count", "FAIL", "Could not determine channel count.")
    if probe.channels not in config.allowed_channel_counts:
        allowed = ", ".join(str(item) for item in config.allowed_channel_counts)
        return CheckResult(
            "channel_count",
            "FAIL",
            f"{probe.channels} channels is not in the allowed set ({allowed}).",
        )
    return CheckResult("channel_count", "PASS", f"{probe.channels} channel(s)")


def _check_valid_audio(
    probe: AudioProbe, waveform: WaveformAnalysis, config: AudioQAConfig
) -> CheckResult:
    if not probe.exists or not probe.readable:
        return CheckResult(
            "valid_audio",
            "FAIL",
            probe.error or "Audio is missing or unreadable.",
        )
    if probe.duration_seconds is not None and probe.duration_seconds < config.min_duration_seconds:
        return CheckResult(
            "valid_audio",
            "FAIL",
            "Duration is effectively zero or too short to be valid narration.",
        )
    if waveform.available and waveform.is_all_silence:
        return CheckResult(
            "valid_audio",
            "FAIL",
            "Decoded PCM is silent throughout; the file has no usable audio energy.",
        )
    return CheckResult("valid_audio", "PASS", "File contains a non-empty, parseable audio stream.")


def _check_clipping(
    waveform: WaveformAnalysis, config: AudioQAConfig
) -> tuple[CheckResult, Optional[str]]:
    if not waveform.available:
        detail = waveform.reason or "Clipping check skipped; no local PCM decoder."
        return CheckResult("clipping", "SKIPPED", detail), detail
    ratio = waveform.clipped_sample_ratio or 0.0
    peak = waveform.peak_ratio or 0.0
    if ratio >= config.clipping_sample_ratio_fail:
        return (
            CheckResult(
                "clipping",
                "FAIL",
                (
                    f"Clipping detected: {ratio:.4%} of samples are at or above "
                    f"{config.clipping_peak_ratio:.0%} full scale "
                    f"(peak {peak:.3f})."
                ),
            ),
            None,
        )
    return (
        CheckResult(
            "clipping",
            "PASS",
            f"No significant clipping (peak {peak:.3f}, clipped samples {ratio:.4%}).",
        ),
        None,
    )


def _check_silence(
    waveform: WaveformAnalysis, config: AudioQAConfig
) -> tuple[CheckResult, Optional[str]]:
    if not waveform.available:
        detail = waveform.reason or "Silence check skipped; no local PCM decoder."
        return CheckResult("silence_gaps", "SKIPPED", detail), detail
    if waveform.is_all_silence:
        return (
            CheckResult("silence_gaps", "FAIL", "The decoded audio is silent throughout."),
            None,
        )
    interior = waveform.longest_interior_silence_seconds or 0.0
    leading = waveform.leading_silence_seconds or 0.0
    trailing = waveform.trailing_silence_seconds or 0.0
    problems = []
    if interior > config.max_interior_silence_seconds:
        problems.append(
            f"interior gap {interior:.2f}s exceeds {config.max_interior_silence_seconds:.2f}s"
        )
    if leading > config.max_edge_silence_seconds:
        problems.append(
            f"leading silence {leading:.2f}s exceeds {config.max_edge_silence_seconds:.2f}s"
        )
    if trailing > config.max_edge_silence_seconds:
        problems.append(
            f"trailing silence {trailing:.2f}s exceeds {config.max_edge_silence_seconds:.2f}s"
        )
    if problems:
        return CheckResult("silence_gaps", "FAIL", "; ".join(problems) + "."), None
    return (
        CheckResult(
            "silence_gaps",
            "PASS",
            (
                f"Longest interior gap {interior:.2f}s; "
                f"leading {leading:.2f}s; trailing {trailing:.2f}s."
            ),
        ),
        None,
    )


def _check_duration_vs_script(
    probe: AudioProbe,
    runtime: Optional[ScriptRuntimeReport],
    config: AudioQAConfig,
) -> CheckResult:
    if runtime is None:
        return CheckResult(
            "duration_vs_script_runtime",
            "SKIPPED",
            "No script was provided, so actual duration was not compared to runtime QA.",
        )
    if runtime.word_count == 0:
        return CheckResult(
            "duration_vs_script_runtime",
            "FAIL",
            "Script is empty, so there is no runtime expectation to compare against.",
        )
    if probe.duration_seconds is None:
        return CheckResult(
            "duration_vs_script_runtime",
            "FAIL",
            "Cannot compare duration because the audio duration is unknown.",
        )

    expected = runtime.estimated_duration_minutes * 60.0
    low, high = _acceptable_duration_window(runtime, config)
    actual = probe.duration_seconds
    delta = actual - expected
    if actual < low or actual > high:
        return CheckResult(
            "duration_vs_script_runtime",
            "FAIL",
            (
                f"Actual {format_duration_seconds(actual)} is outside the expected window "
                f"{format_duration_seconds(low)} to {format_duration_seconds(high)} "
                f"based on script runtime {format_duration_minutes(runtime.estimated_duration_minutes)} "
                f"(target {format_duration_minutes(runtime.target_duration_minutes)}, "
                f"difference {delta:+.2f}s)."
            ),
        )
    return CheckResult(
        "duration_vs_script_runtime",
        "PASS",
        (
            f"Actual {format_duration_seconds(actual)} matches script runtime estimate "
            f"{format_duration_minutes(runtime.estimated_duration_minutes)} "
            f"(difference {delta:+.2f}s; window {format_duration_seconds(low)} to "
            f"{format_duration_seconds(high)})."
        ),
    )


def _acceptable_duration_window(
    runtime: ScriptRuntimeReport, config: AudioQAConfig
) -> tuple[float, float]:
    low = runtime.min_duration_minutes * 60.0
    high = runtime.max_duration_minutes * 60.0
    slack = max(runtime.estimated_duration_minutes * 60.0 * config.duration_tolerance_ratio, 0.0)
    return max(config.min_duration_seconds, low - slack), high + slack


def _format_runtime_section(report: AudioQAReport) -> list[str]:
    if report.runtime is None:
        return ["No script runtime reference was provided."]
    runtime = report.runtime
    return [
        f"- Script runtime status: {runtime.status}",
        f"- Script word count: {runtime.word_count}",
        f"- Estimated duration: {format_duration_minutes(runtime.estimated_duration_minutes)}",
        f"- Target duration: {format_duration_minutes(runtime.target_duration_minutes)}",
        (
            "- Script acceptable range: "
            f"{format_duration_minutes(runtime.min_duration_minutes)} to "
            f"{format_duration_minutes(runtime.max_duration_minutes)}"
        ),
        f"- Actual audio duration: {format_duration_seconds(report.actual_duration_seconds)}",
        f"- Audio acceptable window: "
        f"{format_duration_seconds(report.acceptable_min_seconds)} to "
        f"{format_duration_seconds(report.acceptable_max_seconds)}",
        (
            "- Difference from estimate: "
            + (
                f"{(report.actual_duration_seconds or 0) - (report.expected_duration_seconds or 0):+.2f} seconds"
                if report.actual_duration_seconds is not None
                and report.expected_duration_seconds is not None
                else "unknown"
            )
        ),
    ]


def _probe_wav(path: Path, size_bytes: int) -> AudioProbe:
    try:
        with wave.open(str(path), "rb") as handle:
            channels = handle.getnchannels()
            sample_rate = handle.getframerate()
            frames = handle.getnframes()
            duration = frames / float(sample_rate) if sample_rate else 0.0
            sample_width = handle.getsampwidth()
        readable = channels > 0 and sample_rate > 0 and frames > 0
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=size_bytes,
            readable=readable,
            duration_seconds=duration if readable else 0.0,
            sample_rate=sample_rate,
            channels=channels,
            bit_rate=sample_rate * channels * sample_width * 8 if readable else None,
            format_name="wav",
            tool="wave",
            error=None if readable else "WAV header is present but contains no audio frames.",
        )
    except wave.Error as exc:
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=size_bytes,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name="wav",
            tool="wave",
            error=f"Invalid WAV file: {exc}",
        )


def _probe_afinfo(path: Path, size_bytes: int) -> Optional[AudioProbe]:
    binary = shutil.which("afinfo")
    if not binary:
        return None
    try:
        completed = subprocess.run(
            [binary, str(path)],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=size_bytes,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name=path.suffix.lstrip(".") or None,
            tool="afinfo",
            error=str(exc),
        )
    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    if completed.returncode != 0:
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=size_bytes,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name=path.suffix.lstrip(".") or None,
            tool="afinfo",
            error=(completed.stderr or completed.stdout or "afinfo failed").strip()[:300],
        )

    duration = _first_float(
        output,
        r"estimated duration:\s*([0-9.]+)\s*sec",
        r"duration:\s*([0-9.]+)\s*sec",
    )
    channels = _first_int(output, r"([0-9]+)\s*ch\b")
    sample_rate = _first_int(output, r"([0-9]+)\s*Hz")
    bit_rate = _first_int(output, r"bit rate:\s*([0-9]+)")
    format_match = re.search(r"File type ID:\s*(\S+)", output)
    format_name = (format_match.group(1).lower() if format_match else path.suffix.lstrip("."))
    readable = duration is not None and duration > 0 and sample_rate is not None
    return AudioProbe(
        path=path,
        exists=True,
        size_bytes=size_bytes,
        readable=bool(readable),
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        bit_rate=bit_rate,
        format_name=format_name,
        tool="afinfo",
        error=None if readable else "afinfo did not report a usable duration and sample rate.",
    )


def _probe_ffprobe(path: Path, size_bytes: int) -> Optional[AudioProbe]:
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
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=size_bytes,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name=path.suffix.lstrip(".") or None,
            tool="ffprobe",
            error=str(exc),
        )
    if completed.returncode != 0:
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=size_bytes,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name=path.suffix.lstrip(".") or None,
            tool="ffprobe",
            error=(completed.stderr or "ffprobe failed").strip()[:300],
        )
    try:
        payload = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        return AudioProbe(
            path=path,
            exists=True,
            size_bytes=size_bytes,
            readable=False,
            duration_seconds=None,
            sample_rate=None,
            channels=None,
            bit_rate=None,
            format_name=path.suffix.lstrip(".") or None,
            tool="ffprobe",
            error=f"ffprobe JSON was invalid: {exc}",
        )
    streams = [
        stream
        for stream in payload.get("streams", [])
        if stream.get("codec_type") == "audio"
    ]
    stream = streams[0] if streams else {}
    fmt = payload.get("format") or {}
    duration = _maybe_float(stream.get("duration")) or _maybe_float(fmt.get("duration"))
    sample_rate = _maybe_int(stream.get("sample_rate"))
    channels = _maybe_int(stream.get("channels"))
    bit_rate = _maybe_int(stream.get("bit_rate")) or _maybe_int(fmt.get("bit_rate"))
    format_name = stream.get("codec_name") or fmt.get("format_name")
    readable = duration is not None and duration > 0 and sample_rate is not None
    return AudioProbe(
        path=path,
        exists=True,
        size_bytes=size_bytes,
        readable=bool(readable),
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        bit_rate=bit_rate,
        format_name=format_name,
        tool="ffprobe",
        error=None if readable else "ffprobe did not report a usable duration and sample rate.",
    )


def _probe_mp3_frames(path: Path, size_bytes: int) -> AudioProbe:
    """Estimate MP3 duration from MPEG frame headers. No decoder required."""
    data = path.read_bytes()
    offset = _skip_id3v2(data)
    duration = 0.0
    frames = 0
    sample_rate = None
    channels = None
    bit_rate_sum = 0
    index = offset
    while index + 4 <= len(data):
        if data[index] != 0xFF or (data[index + 1] & 0xE0) != 0xE0:
            index += 1
            continue
        header = struct.unpack(">I", data[index : index + 4])[0]
        parsed = _parse_mp3_header(header)
        if parsed is None:
            index += 1
            continue
        frame_len, frame_duration, frame_rate, frame_channels, frame_bitrate = parsed
        if frame_len <= 0 or index + frame_len > len(data) + 64:
            index += 1
            continue
        duration += frame_duration
        frames += 1
        sample_rate = frame_rate
        channels = frame_channels
        bit_rate_sum += frame_bitrate
        index += frame_len

    readable = frames > 0 and duration > 0 and sample_rate is not None
    return AudioProbe(
        path=path,
        exists=True,
        size_bytes=size_bytes,
        readable=readable,
        duration_seconds=duration if readable else None,
        sample_rate=sample_rate,
        channels=channels,
        bit_rate=int(bit_rate_sum / frames) if frames else None,
        format_name="mp3",
        tool="mp3-frames",
        error=None if readable else "No valid MPEG audio frames were found.",
    )


def _skip_id3v2(data: bytes) -> int:
    if len(data) < 10 or data[:3] != b"ID3":
        return 0
    size = (
        (data[6] & 0x7F) << 21
        | (data[7] & 0x7F) << 14
        | (data[8] & 0x7F) << 7
        | (data[9] & 0x7F)
    )
    return min(len(data), 10 + size)


def _parse_mp3_header(header: int) -> Optional[tuple[int, float, int, int, int]]:
    version_id = (header >> 19) & 0x3
    layer_id = (header >> 17) & 0x3
    bitrate_index = (header >> 12) & 0xF
    sample_index = (header >> 10) & 0x3
    padding = (header >> 9) & 0x1
    channel_mode = (header >> 6) & 0x3
    if version_id == 1 or layer_id == 0 or bitrate_index in {0, 15} or sample_index == 3:
        return None

    mpeg_version = {3: 1, 2: 2, 0: 2.5}[version_id]
    layer = {3: 1, 2: 2, 1: 3}[layer_id]
    table_version = 3 if mpeg_version == 1 else 2
    bitrates = _MP3_BITRATE_KBS.get((table_version, layer))
    rates = _MP3_SAMPLE_RATES.get(version_id)
    if not bitrates or not rates:
        return None
    bitrate = bitrates[bitrate_index] * 1000
    sample_rate = rates[sample_index]
    channels = 1 if channel_mode == 3 else 2
    samples_per_frame = 384 if layer == 1 else 1152
    if mpeg_version != 1 and layer == 3:
        samples_per_frame = 576
    if layer == 1:
        frame_len = int(((12 * bitrate) / sample_rate + padding) * 4)
    else:
        frame_len = int((144 * bitrate) / sample_rate + padding)
        if mpeg_version != 1 and layer == 3:
            frame_len = int((72 * bitrate) / sample_rate + padding)
    if frame_len < 4:
        return None
    duration = samples_per_frame / float(sample_rate)
    return frame_len, duration, sample_rate, channels, bitrate


def _wav_is_pcm(path: Path) -> bool:
    with wave.open(str(path), "rb") as handle:
        return handle.getsampwidth() > 0 and handle.getnchannels() > 0 and handle.getnframes() >= 0


def _select_decoder() -> Optional[str]:
    if shutil.which("afconvert"):
        return "afconvert"
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    return None


def _decode_to_wav(source: Path, dest: Path, decoder: str) -> None:
    if decoder == "afconvert":
        command = ["afconvert", "-f", "WAVE", "-d", "LEI16", str(source), str(dest)]
    elif decoder == "ffmpeg":
        command = [
            "ffmpeg",
            "-y",
            "-i",
            str(source),
            "-acodec",
            "pcm_s16le",
            str(dest),
        ]
    else:
        raise RuntimeError(f"Unsupported decoder: {decoder}")
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if completed.returncode != 0 or not dest.exists() or dest.stat().st_size <= 0:
        detail = (completed.stderr or completed.stdout or "decode failed").strip()[:300]
        raise RuntimeError(detail)


def _analyze_wav_pcm(path: Path, config: AudioQAConfig, decoder: str) -> WaveformAnalysis:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_width = handle.getsampwidth()
        sample_rate = handle.getframerate()
        frame_count = handle.getnframes()
        raw = handle.readframes(frame_count)

    if sample_width != 2:
        converted = _promote_to_s16le(raw, sample_width)
        sample_width = 2
        raw = converted

    samples = _to_mono_s16(raw, channels)
    if not samples:
        return WaveformAnalysis(
            available=True,
            peak_ratio=0.0,
            clipped_sample_ratio=0.0,
            longest_interior_silence_seconds=0.0,
            leading_silence_seconds=0.0,
            trailing_silence_seconds=0.0,
            is_all_silence=True,
            decoder=decoder,
        )

    full_scale = 32767.0
    clip_threshold = int(full_scale * config.clipping_peak_ratio)
    peak = 0
    clipped = 0
    for sample in samples:
        magnitude = sample if sample >= 0 else -sample
        if magnitude > peak:
            peak = magnitude
        if magnitude >= clip_threshold:
            clipped += 1

    window = max(1, int(sample_rate * config.silence_window_seconds))
    rms_threshold = config.silence_rms_ratio * full_scale
    silent_windows = []
    for start in range(0, len(samples), window):
        chunk = samples[start : start + window]
        silent_windows.append(_rms(chunk) < rms_threshold)

    runs = _silence_runs(silent_windows, window / float(sample_rate))
    leading = 0.0
    trailing = 0.0
    interior = 0.0
    if runs:
        if silent_windows and silent_windows[0]:
            leading = runs[0]
        if silent_windows and silent_windows[-1]:
            trailing = runs[-1]
        interior_runs = runs[:]
        if silent_windows and silent_windows[0] and interior_runs:
            interior_runs = interior_runs[1:]
        if silent_windows and silent_windows[-1] and interior_runs:
            interior_runs = interior_runs[:-1]
        interior = max(interior_runs) if interior_runs else 0.0

    is_all_silence = bool(silent_windows) and all(silent_windows)
    return WaveformAnalysis(
        available=True,
        peak_ratio=peak / full_scale,
        clipped_sample_ratio=clipped / float(len(samples)),
        longest_interior_silence_seconds=interior,
        leading_silence_seconds=leading,
        trailing_silence_seconds=trailing,
        is_all_silence=is_all_silence,
        decoder=decoder,
    )


def _promote_to_s16le(raw: bytes, sample_width: int) -> bytes:
    if sample_width == 2:
        return raw
    if sample_width == 1:
        # WAV 8-bit is unsigned.
        out = array.array("h")
        for value in raw:
            out.append((value - 128) << 8)
        return out.tobytes()
    if sample_width == 4:
        count = len(raw) // 4
        ints = struct.unpack("<" + "i" * count, raw[: count * 4])
        out = array.array("h")
        for value in ints:
            out.append(max(-32768, min(32767, value >> 16)))
        return out.tobytes()
    raise RuntimeError(f"Unsupported PCM sample width: {sample_width}")


def _to_mono_s16(raw: bytes, channels: int) -> array.array:
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if channels <= 1:
        return samples
    mono = array.array("h")
    usable = len(samples) - (len(samples) % channels)
    for index in range(0, usable, channels):
        total = 0
        for channel in range(channels):
            total += samples[index + channel]
        mono.append(int(total / channels))
    return mono


def _rms(samples: Sequence[int]) -> float:
    if not samples:
        return 0.0
    total = 0
    for sample in samples:
        total += sample * sample
    return math.sqrt(total / float(len(samples)))


def _silence_runs(flags: Sequence[bool], window_seconds: float) -> list[float]:
    runs: list[float] = []
    current = 0
    for flag in flags:
        if flag:
            current += 1
        elif current:
            runs.append(current * window_seconds)
            current = 0
    if current:
        runs.append(current * window_seconds)
    return runs


def _first_float(text: str, *patterns: str) -> Optional[float]:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


def _first_int(text: str, *patterns: str) -> Optional[int]:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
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
