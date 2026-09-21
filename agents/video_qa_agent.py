"""Video QA gate. Local only — no OpenAI, ElevenLabs, Runway, or other paid APIs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from services.audio_qa import probe_audio
from services.scene_plan import ScenePlanError, load_scene_plan
from services.video_qa import evaluate_video_qa, format_video_qa_report


VIDEO_FILE = Path(
    os.getenv(
        "VIDEO_QA_VIDEO_FILE",
        os.getenv("VIDEO_OUTPUT_FILE", "content/output/video/miracles_supernatural_v1.mp4"),
    )
)
AUDIO_FILE = Path(
    os.getenv("VIDEO_AUDIO_FILE", "content/output/audio/miracles_supernatural_hi_v3.mp3")
)
SCENE_PLAN_FILE = Path(
    os.getenv(
        "VIDEO_SCENE_PLAN_FILE",
        "content/output/video/miracles_supernatural_scene_plan.json",
    )
)
OUTPUT_DIR = Path("content/output")
OUTPUT_FILE = Path(
    os.getenv(
        "VIDEO_QA_OUTPUT_FILE",
        str(OUTPUT_DIR / "miracles_supernatural_video_qa.md"),
    )
)


def expected_duration_seconds() -> float | None:
    if SCENE_PLAN_FILE.exists():
        try:
            return load_scene_plan(SCENE_PLAN_FILE).audio_duration_seconds
        except ScenePlanError:
            pass
    if AUDIO_FILE.exists():
        probe = probe_audio(AUDIO_FILE)
        if probe.duration_seconds:
            return probe.duration_seconds
    return None


if __name__ == "__main__":
    print("Video QA agent started...")
    print("Local checks only. No ElevenLabs, OpenAI, Runway, or other paid APIs.")

    expected = expected_duration_seconds()
    report = evaluate_video_qa(VIDEO_FILE, expected_duration_seconds=expected)
    markdown = format_video_qa_report(report)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(markdown, encoding="utf-8")

    print(markdown)
    print(f"Saved to: {OUTPUT_FILE}")

    if not report.passed:
        sys.exit(1)
