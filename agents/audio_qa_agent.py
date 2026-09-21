"""Audio QA gate. Local only — no OpenAI, ElevenLabs, or other paid APIs."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from services.audio_qa import evaluate_audio_qa, format_audio_qa_report


AUDIO_FILE = Path(
    os.getenv(
        "AUDIO_QA_AUDIO_FILE",
        os.getenv("VOICE_OUTPUT_FILE", "content/output/audio/miracles_supernatural_hi_v2.mp3"),
    )
)
SCRIPT_FILE = Path(
    os.getenv(
        "AUDIO_QA_SCRIPT_FILE",
        os.getenv("VOICE_SCRIPT_FILE", "content/scripts/miracles_supernatural_script_hi_v2.md"),
    )
)
OUTPUT_DIR = Path("content/output")
OUTPUT_FILE = Path(
    os.getenv(
        "AUDIO_QA_OUTPUT_FILE",
        str(OUTPUT_DIR / "miracles_supernatural_audio_qa_v2.md"),
    )
)


def review_audio(audio_path: Path, script: str) -> str:
    report = evaluate_audio_qa(audio_path, script_text=script)
    return format_audio_qa_report(report)


if __name__ == "__main__":
    print("Audio QA agent started...")
    print("Local checks only. No ElevenLabs, OpenAI, Runway, or other paid APIs.")

    script = ""
    if SCRIPT_FILE.exists():
        script = SCRIPT_FILE.read_text(encoding="utf-8")
    else:
        print(f"Audio QA warning: script not found at {SCRIPT_FILE}")
        print("Duration will not be compared against script runtime QA.")

    report = evaluate_audio_qa(AUDIO_FILE, script_text=script if script.strip() else None)
    markdown = format_audio_qa_report(report)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(markdown, encoding="utf-8")

    print(markdown)
    print(f"Saved to: {OUTPUT_FILE}")

    if not report.passed:
        sys.exit(1)
