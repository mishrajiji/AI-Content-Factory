"""Video scene planning agent: script + audio duration -> scene plan JSON."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from config.settings import load_video_generation_config
from services.audio_qa import probe_audio
from services.scene_plan import (
    ScenePlan,
    ScenePlanError,
    build_scene_plan,
    parse_llm_scene_drafts,
    plan_scenes_locally,
    save_scene_plan,
    split_spoken_paragraphs,
)


SCRIPT_FILE = Path(
    os.getenv(
        "VIDEO_SCENE_SCRIPT_FILE",
        "content/scripts/miracles_supernatural_script_hi_v3.md",
    )
)
AUDIO_FILE = Path(
    os.getenv(
        "VIDEO_AUDIO_FILE",
        "content/output/audio/miracles_supernatural_hi_v3.mp3",
    )
)
OUTPUT_FILE = Path(
    os.getenv(
        "VIDEO_SCENE_PLAN_FILE",
        "content/output/video/miracles_supernatural_scene_plan.json",
    )
)

_JSON_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)


def resolve_audio_duration_seconds(audio_path: Path) -> float:
    probe = probe_audio(audio_path)
    if probe.readable and probe.duration_seconds:
        return round(float(probe.duration_seconds), 2)
    override = os.getenv("VIDEO_AUDIO_DURATION_SECONDS")
    if override and override.strip():
        return round(float(override.strip()), 2)
    raise ScenePlanError(
        f"Could not measure production audio duration at {audio_path}. "
        "Set VIDEO_AUDIO_DURATION_SECONDS if the file cannot be probed."
    )


def plan_scenes_with_llm(
    script: str,
    *,
    source_script: str,
    source_audio: str,
    audio_duration_seconds: float,
) -> ScenePlan:
    """Ask the script model to group narration by story beats, then apply timings locally."""
    paragraphs = split_spoken_paragraphs(script)
    if not paragraphs:
        raise ScenePlanError("Script has no spoken paragraphs to plan.")

    numbered = "\n\n".join(
        f"[{index}] {paragraph}" for index, paragraph in enumerate(paragraphs)
    )
    prompt = f"""
You are the Scene Planning Agent for an evidence-based Hindi YouTube documentary.

Convert the numbered narration paragraphs into a scene plan for visuals.
Do NOT invent facts, places, people, or studies that are not in the script.
Do NOT add Himalayan, baba, g-tummo, or other extra stories unless they appear in the script.
Do NOT split the script into equal-length time slices.
Group paragraphs by storytelling structure.
Use 10–18 scenes. Prefer a new scene when the narration shifts topic.
Named case studies (for example STEP, Lourdes, Fatima) must be their own scenes.
Distinct psychology mechanisms (agency detection, apophenia, confirmation bias, memory) should be separate scenes when the script treats them separately.
Avoid scenes longer than about 60 seconds unless a single paragraph is longer than that.
Every paragraph index must appear exactly once, in order, with no gaps.

Visual descriptions must be in English (for later generation models).
Tone: curious, cinematic, documentary, non-mocking, not sensational.
Do not depict a miracle as proven fact. Ambiguity is preferred.

Allowed visual_type values:
- generated_video
- generated_image
- stock_footage
- text_motion_graphics
- combination

Return JSON only, with this shape:
{{
  "scenes": [
    {{
      "id": "hook",
      "title": "Hook",
      "narration_section": "Opening hook",
      "paragraph_indexes": [0],
      "visual_type": "combination",
      "visual_description": "...",
      "mood": "...",
      "camera": "...",
      "transition": "fade_from_black",
      "prompt": "...",
      "requirements": {{
        "generated_video": true,
        "generated_image": false,
        "stock_footage": false,
        "text_motion_graphics": true
      }}
    }}
  ]
}}

NUMBERED SCRIPT PARAGRAPHS:
----------------
{numbered}
----------------
"""

    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    response = client.responses.create(
        model=os.getenv("SCENE_PLAN_MODEL", "gpt-5.6-luna"),
        input=prompt,
    )
    payload = _extract_json(response.output_text)
    drafts = parse_llm_scene_drafts(payload, len(paragraphs))
    video = load_video_generation_config()
    return build_scene_plan(
        drafts,
        paragraphs,
        source_script=source_script,
        source_audio=source_audio,
        audio_duration_seconds=audio_duration_seconds,
        planner=f"openai:{os.getenv('SCENE_PLAN_MODEL', 'gpt-5.6-luna')}",
        notes=(
            "Scene boundaries came from the LLM; timings were mapped from narration word counts to the production audio duration.",
            "No paid visual generation was performed while creating this plan.",
        ),
        width=video.width,
        height=video.height,
        fps=video.fps,
        clip_duration_seconds=video.clip_duration_seconds,
        model_id=video.model_id,
    )


def create_scene_plan(
    script: str,
    *,
    source_script: str,
    source_audio: str,
    audio_duration_seconds: float,
    use_llm: bool = True,
) -> ScenePlan:
    video = load_video_generation_config()
    if use_llm:
        try:
            return plan_scenes_with_llm(
                script,
                source_script=source_script,
                source_audio=source_audio,
                audio_duration_seconds=audio_duration_seconds,
            )
        except Exception as exc:
            print(f"LLM scene planning unavailable ({exc}). Using local narrative planner.")
    return plan_scenes_locally(
        script,
        source_script=source_script,
        source_audio=source_audio,
        audio_duration_seconds=audio_duration_seconds,
        width=video.width,
        height=video.height,
        fps=video.fps,
        clip_duration_seconds=video.clip_duration_seconds,
        model_id=video.model_id,
    )


def _extract_json(text: str) -> Any:
    cleaned = (text or "").strip()
    match = _JSON_BLOCK.search(cleaned)
    if match:
        cleaned = match.group(1)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ScenePlanError(f"Scene planner did not return valid JSON: {exc}") from exc


if __name__ == "__main__":
    print("Video scene agent started...")
    print("This agent writes a scene plan only. It does not call Runway or assemble video.")

    if not SCRIPT_FILE.exists():
        print(f"Scene planning blocked: script not found at {SCRIPT_FILE}")
        sys.exit(1)

    script = SCRIPT_FILE.read_text(encoding="utf-8")
    if not script.strip():
        print(f"Scene planning blocked: script file is empty: {SCRIPT_FILE}")
        sys.exit(1)

    try:
        duration = resolve_audio_duration_seconds(AUDIO_FILE)
    except ScenePlanError as exc:
        print("Scene planning blocked: production audio duration is required.")
        print(str(exc))
        sys.exit(1)

    use_llm = os.getenv("SCENE_PLAN_USE_LLM", "true").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }
    plan = create_scene_plan(
        script,
        source_script=str(SCRIPT_FILE),
        source_audio=str(AUDIO_FILE),
        audio_duration_seconds=duration,
        use_llm=use_llm,
    )
    saved = save_scene_plan(plan, OUTPUT_FILE)
    print("Scene plan completed.")
    print(f"Planner: {plan.planner}")
    print(f"Scenes: {len(plan.scenes)}")
    print(f"Audio duration: {plan.audio_duration_seconds:.2f}s")
    print(f"Saved to: {saved}")
    for scene in plan.scenes:
        print(
            f"  {scene.scene_number:02d} {scene.id:24s} "
            f"{scene.start_seconds:7.2f}-{scene.end_seconds:7.2f}s "
            f"({scene.duration_seconds:6.2f}s) {scene.visual_type}"
        )
