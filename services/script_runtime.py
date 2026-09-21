"""Local script length / runtime QA. No network or paid APIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from config.settings import ScriptRuntimeConfig, load_script_runtime_config


class ScriptRuntimeQAError(ValueError):
    """Raised when a script is outside the configured narration window."""

    def __init__(self, report: "ScriptRuntimeReport") -> None:
        self.report = report
        super().__init__(report.reason or "Script failed runtime QA.")


@dataclass(frozen=True)
class ScriptRuntimeReport:
    status: str
    word_count: int
    estimated_duration_minutes: float
    target_duration_minutes: float
    min_duration_minutes: float
    max_duration_minutes: float
    words_per_minute: float
    recommended_min_words: int
    recommended_max_words: int
    difference_from_target_minutes: float
    reason: Optional[str] = None

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


def count_words(text: str) -> int:
    """Count spoken words using whitespace (Devanagari or Roman Hindi VO)."""
    return len((text or "").split())


def estimate_duration_minutes(word_count: int, words_per_minute: float) -> float:
    if words_per_minute <= 0:
        raise ValueError("words_per_minute must be greater than 0.")
    return word_count / words_per_minute


def format_duration_minutes(minutes: float) -> str:
    total_seconds = int(round(minutes * 60))
    if total_seconds < 0:
        total_seconds = 0
    mins, secs = divmod(total_seconds, 60)
    return f"{minutes:.2f} minutes ({mins}m {secs:02d}s)"


def evaluate_script_runtime(
    text: str, config: Optional[ScriptRuntimeConfig] = None
) -> ScriptRuntimeReport:
    """Score a script against the configured duration window."""
    runtime = config or load_script_runtime_config()
    runtime.validate()

    word_count = count_words(text)
    estimated = estimate_duration_minutes(word_count, runtime.words_per_minute)
    delta = estimated - runtime.target_duration_minutes
    recommended_min = runtime.recommended_min_words
    recommended_max = runtime.recommended_max_words

    if word_count == 0:
        status = "FAIL"
        reason = "Script is empty, so narration duration cannot be estimated."
    elif estimated < runtime.min_duration_minutes:
        status = "FAIL"
        reason = (
            f"Estimated duration {format_duration_minutes(estimated)} is below the "
            f"minimum acceptable duration of "
            f"{format_duration_minutes(runtime.min_duration_minutes)} "
            f"({recommended_min} words at {runtime.words_per_minute:.0f} WPM). "
            f"Expand the script to approximately {recommended_min}–{recommended_max} words."
        )
    elif estimated > runtime.max_duration_minutes:
        status = "FAIL"
        reason = (
            f"Estimated duration {format_duration_minutes(estimated)} exceeds the "
            f"maximum acceptable duration of "
            f"{format_duration_minutes(runtime.max_duration_minutes)} "
            f"({recommended_max} words at {runtime.words_per_minute:.0f} WPM). "
            f"Shorten the script to approximately {recommended_min}–{recommended_max} words "
            "before sending it to TTS. Do not speed up narration to compensate."
        )
    else:
        status = "PASS"
        reason = None

    return ScriptRuntimeReport(
        status=status,
        word_count=word_count,
        estimated_duration_minutes=estimated,
        target_duration_minutes=runtime.target_duration_minutes,
        min_duration_minutes=runtime.min_duration_minutes,
        max_duration_minutes=runtime.max_duration_minutes,
        words_per_minute=runtime.words_per_minute,
        recommended_min_words=recommended_min,
        recommended_max_words=recommended_max,
        difference_from_target_minutes=delta,
        reason=reason,
    )


def format_runtime_report(report: ScriptRuntimeReport) -> str:
    reason_block = report.reason if report.reason else "None."
    delta = report.difference_from_target_minutes
    delta_label = f"{delta:+.2f} minutes"
    return "\n".join(
        [
            "# Overall Status",
            "",
            report.status,
            "",
            "# Runtime Metrics",
            "",
            f"- Word count: {report.word_count}",
            f"- Estimated duration: {format_duration_minutes(report.estimated_duration_minutes)}",
            f"- Target duration: {format_duration_minutes(report.target_duration_minutes)}",
            (
                "- Acceptable duration range: "
                f"{format_duration_minutes(report.min_duration_minutes)} to "
                f"{format_duration_minutes(report.max_duration_minutes)}"
            ),
            (
                "- Recommended word-count range: "
                f"{report.recommended_min_words}–{report.recommended_max_words} words"
            ),
            f"- Spoken words-per-minute: {report.words_per_minute:.0f}",
            f"- Difference from target: {delta_label}",
            "",
            "# Reason",
            "",
            reason_block,
            "",
        ]
    )


def require_runtime_pass(
    text: str, config: Optional[ScriptRuntimeConfig] = None
) -> ScriptRuntimeReport:
    """Return the report if it passes; otherwise raise ScriptRuntimeQAError."""
    report = evaluate_script_runtime(text, config=config)
    if not report.passed:
        raise ScriptRuntimeQAError(report)
    return report
