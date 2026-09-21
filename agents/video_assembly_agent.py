"""Assemble the first complete video from existing production assets.

Local FFmpeg only. Does not call Leonardo, Runway, OpenAI, or ElevenLabs.
Does not generate new stills or motion clips.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from services.production_plan import load_production_plan
from services.video_assembly import assemble_production_video


PRODUCTION_PLAN_FILE = Path(
    os.getenv(
        "VIDEO_PRODUCTION_PLAN_FILE",
        "content/output/video/miracles_supernatural_production_plan.json",
    )
)
AUDIO_FILE = Path(
    os.getenv(
        "VIDEO_AUDIO_FILE",
        os.getenv(
            "VIDEO_ASSEMBLY_AUDIO_FILE",
            "content/output/audio/miracles_supernatural_hi_v3.mp3",
        ),
    )
)
ASSETS_DIR = Path(os.getenv("VIDEO_ASSETS_DIR", "content/output/video/assets"))
OUTPUT_FILE = Path(
    os.getenv("VIDEO_OUTPUT_FILE", "content/output/video/miracles_supernatural_v1.mp4")
)
WORK_DIR = Path(os.getenv("VIDEO_ASSEMBLY_WORK_DIR", "content/output/video/_assembly_work"))


if __name__ == "__main__":
    print("Video assembly agent started...")
    print("Using existing assets only. No Leonardo, Runway, or other paid APIs.")

    alt_audio = ROOT / "content/output/video/audio/miracles_supernatural_hi_v3.mp3"
    audio_path = AUDIO_FILE if AUDIO_FILE.exists() else alt_audio

    plan = load_production_plan(PRODUCTION_PLAN_FILE)
    output = assemble_production_video(
        plan,
        audio_path=audio_path,
        output_path=OUTPUT_FILE,
        assets_dir=ASSETS_DIR,
        work_dir=WORK_DIR,
    )
    print(f"Assembled: {output}")
