"""Scene-plan schema, validation, timing, and narrative grouping.

Paid visual generation is not performed here. Timing is derived from narration
word counts scaled to the real voice-over duration.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence

from config.settings import (
    DEFAULT_RUNWAY_CLIP_DURATION_SECONDS,
    DEFAULT_RUNWAY_MODEL_ID,
    DEFAULT_VIDEO_FPS,
    DEFAULT_VIDEO_HEIGHT,
    DEFAULT_VIDEO_WIDTH,
)
from services.script_runtime import count_words


SCENE_PLAN_VERSION = 1
VISUAL_TYPES = (
    "generated_video",
    "generated_image",
    "stock_footage",
    "text_motion_graphics",
    "combination",
)
REQUIREMENT_KEYS = (
    "generated_video",
    "generated_image",
    "stock_footage",
    "text_motion_graphics",
)

_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


class ScenePlanError(ValueError):
    """Raised when a scene plan is missing, invalid, or incomplete."""


@dataclass(frozen=True)
class SceneRequirements:
    generated_video: bool = False
    generated_image: bool = False
    stock_footage: bool = False
    text_motion_graphics: bool = False

    def validate(self) -> None:
        if not any(asdict(self).values()):
            raise ScenePlanError("Each scene must require at least one visual asset type.")


@dataclass(frozen=True)
class SceneGenerationHint:
    provider: str = "runway"
    model: str = DEFAULT_RUNWAY_MODEL_ID
    clip_duration_seconds: int = DEFAULT_RUNWAY_CLIP_DURATION_SECONDS
    estimated_clip_count: int = 0
    prompt: str = ""

    def validate(self) -> None:
        if self.clip_duration_seconds < 2 or self.clip_duration_seconds > 10:
            raise ScenePlanError("clip_duration_seconds must be between 2 and 10.")
        if self.estimated_clip_count < 0:
            raise ScenePlanError("estimated_clip_count cannot be negative.")


@dataclass(frozen=True)
class Scene:
    scene_number: int
    id: str
    title: str
    narration_section: str
    narration_text: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    visual_description: str
    visual_type: str
    mood: str
    camera: str
    transition: str
    paragraph_indexes: tuple[int, ...]
    requirements: SceneRequirements
    generation: SceneGenerationHint = field(default_factory=SceneGenerationHint)

    def validate(self) -> None:
        if self.scene_number < 1:
            raise ScenePlanError("scene_number must start at 1.")
        if not self.id.strip():
            raise ScenePlanError("scene id cannot be empty.")
        if not self.title.strip():
            raise ScenePlanError("scene title cannot be empty.")
        if not self.narration_section.strip():
            raise ScenePlanError("narration_section cannot be empty.")
        if not self.narration_text.strip():
            raise ScenePlanError("narration_text cannot be empty.")
        if not self.visual_description.strip():
            raise ScenePlanError("visual_description cannot be empty.")
        if self.visual_type not in VISUAL_TYPES:
            raise ScenePlanError(
                f"visual_type must be one of {', '.join(VISUAL_TYPES)}."
            )
        if self.start_seconds < 0 or self.end_seconds < 0:
            raise ScenePlanError("Scene times cannot be negative.")
        if self.end_seconds < self.start_seconds:
            raise ScenePlanError("end_seconds cannot be before start_seconds.")
        if abs((self.end_seconds - self.start_seconds) - self.duration_seconds) > 0.05:
            raise ScenePlanError("duration_seconds must equal end_seconds - start_seconds.")
        if self.duration_seconds <= 0:
            raise ScenePlanError("duration_seconds must be greater than 0.")
        if not self.paragraph_indexes:
            raise ScenePlanError("Each scene must reference at least one narration paragraph.")
        self.requirements.validate()
        self.generation.validate()

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["paragraph_indexes"] = list(self.paragraph_indexes)
        return payload


@dataclass(frozen=True)
class ScenePlan:
    version: int
    source_script: str
    source_audio: str
    audio_duration_seconds: float
    target_width: int
    target_height: int
    target_fps: int
    planner: str
    scenes: tuple[Scene, ...]
    notes: tuple[str, ...] = ()

    def validate(self) -> None:
        if self.version != SCENE_PLAN_VERSION:
            raise ScenePlanError(f"Unsupported scene plan version: {self.version}")
        if not self.scenes:
            raise ScenePlanError("Scene plan contains no scenes.")
        if self.audio_duration_seconds <= 0:
            raise ScenePlanError("audio_duration_seconds must be greater than 0.")
        if self.target_width <= 0 or self.target_height <= 0:
            raise ScenePlanError("Target resolution must be greater than 0.")
        if self.target_fps <= 0:
            raise ScenePlanError("target_fps must be greater than 0.")

        previous_end = 0.0
        seen_ids: set[str] = set()
        covered: set[int] = set()
        for index, scene in enumerate(self.scenes, start=1):
            scene.validate()
            if scene.scene_number != index:
                raise ScenePlanError("scene_number values must be contiguous starting at 1.")
            if scene.id in seen_ids:
                raise ScenePlanError(f"Duplicate scene id: {scene.id}")
            seen_ids.add(scene.id)
            if index == 1 and scene.start_seconds > 0.05:
                raise ScenePlanError("The first scene must start at 0 seconds.")
            if scene.start_seconds + 0.08 < previous_end:
                raise ScenePlanError("Scenes overlap on the narration timeline.")
            if scene.start_seconds - previous_end > 0.08:
                raise ScenePlanError("Scenes leave a gap on the narration timeline.")
            previous_end = scene.end_seconds
            for paragraph_index in scene.paragraph_indexes:
                if paragraph_index in covered:
                    raise ScenePlanError("Paragraph indexes cannot be reused across scenes.")
                covered.add(paragraph_index)

        if abs(previous_end - self.audio_duration_seconds) > 0.12:
            raise ScenePlanError(
                "Scene timeline does not cover the full audio duration "
                f"({previous_end:.2f}s vs {self.audio_duration_seconds:.2f}s)."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "source_script": self.source_script,
            "source_audio": self.source_audio,
            "audio_duration_seconds": round(self.audio_duration_seconds, 2),
            "target_width": self.target_width,
            "target_height": self.target_height,
            "target_fps": self.target_fps,
            "planner": self.planner,
            "notes": list(self.notes),
            "scenes": [scene.to_dict() for scene in self.scenes],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"


@dataclass(frozen=True)
class SceneDraft:
    """Untimed scene grouping produced by a planner before duration mapping."""

    id: str
    title: str
    narration_section: str
    paragraph_indexes: tuple[int, ...]
    visual_description: str
    visual_type: str
    mood: str
    camera: str
    transition: str
    requirements: SceneRequirements
    prompt: str = ""


def split_spoken_paragraphs(script: str) -> list[str]:
    """Split a voice-over script on blank lines, preserving spoken order."""
    return [part.strip() for part in _PARAGRAPH_SPLIT.split(script or "") if part.strip()]


def allocate_scene_timings(
    drafts: Sequence[SceneDraft],
    paragraphs: Sequence[str],
    audio_duration_seconds: float,
) -> list[tuple[SceneDraft, float, float, float]]:
    """Map narration word counts onto the real audio timeline.

    Scenes are not equal-length. Longer spoken sections receive more time.
    """
    if audio_duration_seconds <= 0:
        raise ScenePlanError("audio_duration_seconds must be greater than 0.")
    if not drafts:
        raise ScenePlanError("Cannot allocate timings without scene drafts.")

    weights: list[int] = []
    for draft in drafts:
        text = " ".join(paragraphs[index] for index in draft.paragraph_indexes)
        weights.append(max(count_words(text), 1))
    total_weight = sum(weights)
    cursor = 0.0
    timed: list[tuple[SceneDraft, float, float, float]] = []
    for index, draft in enumerate(drafts):
        if index == len(drafts) - 1:
            end = audio_duration_seconds
        else:
            share = audio_duration_seconds * (weights[index] / total_weight)
            end = min(audio_duration_seconds, cursor + share)
        start = cursor
        duration = max(end - start, 0.01)
        timed.append((draft, round(start, 3), round(end, 3), round(duration, 3)))
        cursor = end
    if timed:
        last = timed[-1]
        timed[-1] = (
            last[0],
            last[1],
            round(audio_duration_seconds, 3),
            round(audio_duration_seconds - last[1], 3),
        )
    return timed


def estimated_clip_count(duration_seconds: float, clip_duration_seconds: int) -> int:
    if duration_seconds <= 0:
        return 0
    return int(math.ceil(duration_seconds / float(clip_duration_seconds)))


def build_scene_plan(
    drafts: Sequence[SceneDraft],
    paragraphs: Sequence[str],
    *,
    source_script: str,
    source_audio: str,
    audio_duration_seconds: float,
    planner: str,
    notes: Sequence[str] = (),
    width: int = DEFAULT_VIDEO_WIDTH,
    height: int = DEFAULT_VIDEO_HEIGHT,
    fps: int = DEFAULT_VIDEO_FPS,
    clip_duration_seconds: int = DEFAULT_RUNWAY_CLIP_DURATION_SECONDS,
    model_id: str = DEFAULT_RUNWAY_MODEL_ID,
) -> ScenePlan:
    """Stamp timings and generation hints onto planner drafts."""
    audio_duration_seconds = round(float(audio_duration_seconds), 2)
    drafts = _ensure_unique_draft_ids(drafts)
    _assert_paragraph_coverage(drafts, paragraphs)
    timed = allocate_scene_timings(drafts, paragraphs, audio_duration_seconds)
    scenes: list[Scene] = []
    for number, (draft, start, end, duration) in enumerate(timed, start=1):
        narration = "\n\n".join(paragraphs[index] for index in draft.paragraph_indexes)
        needs_video = draft.requirements.generated_video
        clip_count = estimated_clip_count(duration, clip_duration_seconds) if needs_video else 0
        prompt = draft.prompt.strip() or draft.visual_description.strip()
        scene = Scene(
            scene_number=number,
            id=draft.id,
            title=draft.title,
            narration_section=draft.narration_section,
            narration_text=narration,
            start_seconds=start,
            end_seconds=end,
            duration_seconds=duration,
            visual_description=draft.visual_description,
            visual_type=draft.visual_type,
            mood=draft.mood,
            camera=draft.camera,
            transition=draft.transition,
            paragraph_indexes=tuple(draft.paragraph_indexes),
            requirements=draft.requirements,
            generation=SceneGenerationHint(
                provider="runway",
                model=model_id,
                clip_duration_seconds=clip_duration_seconds,
                estimated_clip_count=clip_count,
                prompt=prompt[:1000],
            ),
        )
        scenes.append(scene)

    plan = ScenePlan(
        version=SCENE_PLAN_VERSION,
        source_script=source_script,
        source_audio=source_audio,
        audio_duration_seconds=audio_duration_seconds,
        target_width=width,
        target_height=height,
        target_fps=fps,
        planner=planner,
        scenes=tuple(scenes),
        notes=tuple(notes),
    )
    plan.validate()
    return plan


def parse_scene_plan(payload: Mapping[str, Any]) -> ScenePlan:
    try:
        raw_scenes = payload["scenes"]
        scenes = tuple(_parse_scene(item) for item in raw_scenes)
        plan = ScenePlan(
            version=int(payload.get("version", SCENE_PLAN_VERSION)),
            source_script=str(payload.get("source_script", "")),
            source_audio=str(payload.get("source_audio", "")),
            audio_duration_seconds=float(payload["audio_duration_seconds"]),
            target_width=int(payload.get("target_width", DEFAULT_VIDEO_WIDTH)),
            target_height=int(payload.get("target_height", DEFAULT_VIDEO_HEIGHT)),
            target_fps=int(payload.get("target_fps", DEFAULT_VIDEO_FPS)),
            planner=str(payload.get("planner", "unknown")),
            scenes=scenes,
            notes=tuple(str(item) for item in payload.get("notes", [])),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ScenePlanError(f"Scene plan JSON is invalid: {exc}") from exc
    plan.validate()
    return plan


def load_scene_plan(path: Path) -> ScenePlan:
    path = Path(path)
    if not path.exists():
        raise ScenePlanError(f"Scene plan not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ScenePlanError(f"Scene plan is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ScenePlanError("Scene plan JSON must be an object.")
    return parse_scene_plan(payload)


def save_scene_plan(plan: ScenePlan, path: Path) -> Path:
    plan.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(plan.to_json(), encoding="utf-8")
    return path


def parse_llm_scene_drafts(
    payload: Mapping[str, Any] | Sequence[Any],
    paragraph_count: int,
) -> list[SceneDraft]:
    """Parse model output into untimed drafts. Paragraph indexes are required."""
    if isinstance(payload, Mapping):
        raw_scenes = payload.get("scenes", payload)
    else:
        raw_scenes = payload
    if not isinstance(raw_scenes, Sequence) or isinstance(raw_scenes, (str, bytes)):
        raise ScenePlanError("LLM scene payload must contain a scenes array.")

    drafts: list[SceneDraft] = []
    for item in raw_scenes:
        if not isinstance(item, Mapping):
            raise ScenePlanError("Each LLM scene must be an object.")
        indexes = _parse_indexes(item, paragraph_count)
        visual_type = str(item.get("visual_type", "")).strip()
        requirements = _requirements_from_payload(item.get("requirements"), visual_type)
        drafts.append(
            SceneDraft(
                id=_slug(str(item.get("id") or item.get("title") or f"scene-{len(drafts) + 1}")),
                title=str(item.get("title") or item.get("id") or "").strip(),
                narration_section=str(
                    item.get("narration_section") or item.get("title") or ""
                ).strip(),
                paragraph_indexes=indexes,
                visual_description=str(item.get("visual_description") or "").strip(),
                visual_type=visual_type,
                mood=str(item.get("mood") or "documentary").strip(),
                camera=str(item.get("camera") or "slow push-in").strip(),
                transition=str(item.get("transition") or "crossfade").strip(),
                requirements=requirements,
                prompt=str(item.get("prompt") or item.get("visual_description") or "").strip(),
            )
        )
    return drafts


def plan_scenes_locally(
    script: str,
    *,
    source_script: str,
    source_audio: str,
    audio_duration_seconds: float,
    width: int = DEFAULT_VIDEO_WIDTH,
    height: int = DEFAULT_VIDEO_HEIGHT,
    fps: int = DEFAULT_VIDEO_FPS,
    clip_duration_seconds: int = DEFAULT_RUNWAY_CLIP_DURATION_SECONDS,
    model_id: str = DEFAULT_RUNWAY_MODEL_ID,
) -> ScenePlan:
    """Narrative-aware local planner. Does not split the script into equal slices."""
    paragraphs = split_spoken_paragraphs(script)
    if not paragraphs:
        raise ScenePlanError("Script has no spoken paragraphs to plan.")
    audio_duration_seconds = round(float(audio_duration_seconds), 2)
    drafts = infer_local_scene_drafts(paragraphs)
    notes = (
        "Local narrative planner grouped paragraphs by topic shifts in the script.",
        "Durations follow spoken word counts scaled to the production audio length.",
        "No paid visual generation was performed while creating this plan.",
    )
    return build_scene_plan(
        drafts,
        paragraphs,
        source_script=source_script,
        source_audio=source_audio,
        audio_duration_seconds=audio_duration_seconds,
        planner="local-narrative",
        notes=notes,
        width=width,
        height=height,
        fps=fps,
        clip_duration_seconds=clip_duration_seconds,
        model_id=model_id,
    )


def infer_local_scene_drafts(paragraphs: Sequence[str]) -> list[SceneDraft]:
    labels = [_label_paragraph(text, index, len(paragraphs)) for index, text in enumerate(paragraphs)]
    groups: list[tuple[str, list[int]]] = []
    for index, label in enumerate(labels):
        if not groups or groups[-1][0] != label:
            groups.append((label, [index]))
        else:
            groups[-1][1].append(index)

    drafts = [_draft_for_group(label, indexes, paragraphs) for label, indexes in groups]
    return _merge_tiny_drafts(drafts, paragraphs)


_TOPIC_RULES: tuple[tuple[str, str], ...] = (
    (r"लूर्द|Lourdes", "lourdes"),
    (r"फातिमा|Fatima|Fátima|मिरेकल ऑफ द सन", "fatima"),
    (r"\bSTEP\b|इंटरसेसरी प्रेयर|अमेरिकन हार्ट जर्नल", "step_trial"),
    (r"रिग्रेशन टू द मीन|प्लासिबो|मेडिकल रिकवरी", "medical_recovery"),
    (r"स्केप्टिक्स|आर्ग्यूमेंट फ्रॉम इग्नोरेंस|एक्स्ट्राऑर्डिनरी दाव", "skeptics"),
    (r"धार्मिक दृष्टिकोण", "religious_view"),
    (r"एग्नॉस्टिक", "agnostic"),
    (r"एजेंसी डिटेक्शन", "agency_detection"),
    (r"एपोफेनिया|पैटर्न ढूंढना|बादलों में चेहरे", "apophenia"),
    (r"कन्फर्मेशन बायस", "confirmation_bias"),
    (r"याददाश्त|यादें दोबारा", "memory"),
    (r"माता-पिता|धार्मिक नेताओं|मीडिया से कहानियां", "social_transmission"),
    (r"बीमारी, मौत, शोक|उम्मीद चाहिए", "hope_and_meaning"),
    (r"तीन सवाल अलग हैं|अनोखा अनुभव रिपोर्ट हुआ|अलौकिक कारण साबित नहीं", "three_questions"),
    (r"विज्ञान इन दावों|अलौकिक घटना स्थापित|विज्ञान जांच सकता", "science_standards"),
    (r"हर संस्कृति में चमत्कारों", "culture_and_interpretation"),
    (r"सवाल खुला रहता है|रहस्य सिर्फ घटना में नहीं", "closing"),
)


_SCENE_LIBRARY: dict[str, dict[str, str]] = {
    "hook": {
        "title": "Hook",
        "section": "Opening hook",
        "visual_type": "combination",
        "mood": "curious, cinematic, restrained",
        "camera": "slow push-in across fragmented documentary images",
        "transition": "fade_from_black",
        "visual": (
            "Documentary montage: a hospital-room bedside in soft light, a crowded "
            "night gathering looking upward, and a person pausing after prayer. "
            "No miraculous glow presented as fact. Subtle light flares only as "
            "subjective perception. Overlay a quiet Hindi title card."
        ),
    },
    "central_question": {
        "title": "Central question",
        "section": "Is every unusual event a miracle?",
        "visual_type": "text_motion_graphics",
        "mood": "thoughtful, questioning",
        "camera": "locked-off graphic with slow parallax",
        "transition": "crossfade",
        "visual": (
            "Dark documentary graphic. The question appears in clean Hindi type: "
            "is every unusual event a miracle, or does the mind give ordinary "
            "events a supernatural meaning? Minimal motion, no spectacle."
        ),
    },
    "culture_and_interpretation": {
        "title": "Culture and interpretation",
        "section": "Cultural stories and three questions",
        "visual_type": "stock_footage",
        "mood": "observational, respectful",
        "camera": "gentle documentary pans across archives and crowds",
        "transition": "crossfade",
        "visual": (
            "Respectful archival-style footage of temples, churches, and community "
            "gatherings from a distance. No mocking. Intercut with simple on-screen "
            "labels for three questions: did something unusual happen, is the "
            "report accurate, and was the cause supernatural."
        ),
    },
    "three_questions": {
        "title": "Three questions",
        "section": "Event, report, and cause",
        "visual_type": "text_motion_graphics",
        "mood": "analytical, calm",
        "camera": "static infographic with subtle tracking",
        "transition": "cut",
        "visual": (
            "Three-part infographic distinguishing an unusual event, the accuracy "
            "of a report, and a claimed divine or supernatural cause."
        ),
    },
    "agency_detection": {
        "title": "Agency detection",
        "section": "Psychology: agency detection",
        "visual_type": "generated_video",
        "mood": "quiet, slightly uneasy, naturalistic",
        "camera": "slow handheld drift through a dark corridor",
        "transition": "crossfade",
        "visual": (
            "Night interior: wind against a window, a creak, empty hallway. A "
            "person turns as if someone is there, then the space is empty. "
            "Photoreal documentary lighting, no ghost visible."
        ),
    },
    "apophenia": {
        "title": "Pattern seeking",
        "section": "Psychology: apophenia",
        "visual_type": "generated_video",
        "mood": "introspective, slightly wondrous",
        "camera": "slow tilt through clouds then match-cut to faces in texture",
        "transition": "match_cut",
        "visual": (
            "Time-lapse clouds in which a face-like shape appears and dissolves. "
            "Cut to a person noticing the pattern, then looking unsure. No divine "
            "figure is confirmed; the image remains ambiguous."
        ),
    },
    "confirmation_bias": {
        "title": "Confirmation bias",
        "section": "Psychology: confirmation bias",
        "visual_type": "combination",
        "mood": "clear, slightly ironic but not mocking",
        "camera": "split-screen documentary insert",
        "transition": "wipe_soft",
        "visual": (
            "Split memory collage: one vividly remembered answered prayer on the "
            "left, many faded unanswered moments on the right. Motion graphics "
            "label the remembered case versus forgotten misses."
        ),
    },
    "memory": {
        "title": "Memory is not a camera",
        "section": "Psychology: memory and vivid experience",
        "visual_type": "generated_video",
        "mood": "intimate, slightly unstable",
        "camera": "soft focus pull, memory-like drift",
        "transition": "crossfade",
        "visual": (
            "A remembered scene that subtly restitches itself: details shift, a "
            "face changes, a later explanation overlays the original moment. "
            "Photoreal, not horror. Convey reconstructed memory."
        ),
    },
    "deep_experience": {
        "title": "Vivid experience",
        "section": "Intensity is not evidence",
        "visual_type": "generated_video",
        "mood": "powerful but grounded",
        "camera": "close portrait, slow push-in",
        "transition": "crossfade",
        "visual": (
            "Close-up of a person after an intense personal experience, eyes wet, "
            "room ordinary. The feeling is real; the frame stays earthly. No "
            "supernatural visual proof."
        ),
    },
    "hope_and_meaning": {
        "title": "Hope and meaning",
        "section": "Psychology: hope under uncertainty",
        "visual_type": "generated_image",
        "mood": "tender, sober",
        "camera": "slow Ken Burns over still photographs",
        "transition": "crossfade",
        "visual": (
            "Still documentary photographs of waiting rooms, family hands, and "
            "dawn light on an empty chair. Respectful. No medical miracle staging."
        ),
    },
    "social_transmission": {
        "title": "Stories we inherit",
        "section": "Social transmission of miracle stories",
        "visual_type": "stock_footage",
        "mood": "communal, observational",
        "camera": "over-shoulder in a gathering, then news-screen insert",
        "transition": "crossfade",
        "visual": (
            "A family conversation, a preacher or teacher speaking at a distance, "
            "and a news clip repeating a story. Show repetition, not ridicule."
        ),
    },
    "science_standards": {
        "title": "How science looks at claims",
        "section": "Scientific standards of evidence",
        "visual_type": "combination",
        "mood": "clinical, lucid",
        "camera": "slow dolly through a lab / archive, then graphic overlay",
        "transition": "cut",
        "visual": (
            "Laboratory and medical-archive imagery with on-screen criteria: "
            "clear event, independent evidence, reduced error, and repeatability "
            "where possible. Cool color grade."
        ),
    },
    "step_trial": {
        "title": "STEP prayer study",
        "section": "Case: STEP intercessory prayer trial",
        "visual_type": "combination",
        "mood": "reportorial, precise",
        "camera": "locked journal graphic with subtle paper texture",
        "transition": "cut",
        "visual": (
            "Motion-graphic reconstruction of a randomized medical study: "
            "heart-surgery recovery, blinded groups, 2006 American Heart Journal. "
            "Show a cautious results card: no evidence prayer improved recovery "
            "in this setup; not a final test of all prayer."
        ),
    },
    "medical_recovery": {
        "title": "Medical recovery is complicated",
        "section": "Natural explanations for recovery",
        "visual_type": "stock_footage",
        "mood": "measured, humane",
        "camera": "slow documentary handheld in a clinic corridor",
        "transition": "crossfade",
        "visual": (
            "Hospital corridor, charts, a recovering patient walking slowly. "
            "Overlay brief labels: misdiagnosis, delayed treatment effect, "
            "regression to the mean, placebo, selection of success stories."
        ),
    },
    "lourdes": {
        "title": "Lourdes healings",
        "section": "Case: Lourdes",
        "visual_type": "generated_video",
        "mood": "reverent, evidential, not mocking",
        "camera": "slow wide of a shrine crowd, then archive-style insert",
        "transition": "crossfade",
        "visual": (
            "Cinematic but documentary view of a pilgrimage shrine crowd in rain "
            "and candlelight, then a medical-file still. Do not show a miraculous "
            "instant cure as fact. Atmosphere of hope plus unanswered cases."
        ),
    },
    "fatima": {
        "title": "Fatima sun miracle reports",
        "section": "Case: Fatima, 1917",
        "visual_type": "generated_video",
        "mood": "awe mixed with uncertainty",
        "camera": "crowd looking up, sun-disk optical shimmer, no CGI deity",
        "transition": "crossfade",
        "visual": (
            "1917-styled outdoor crowd looking toward a bright sun. Optical "
            "shimmer, wet ground, conflicting reactions. Avoid a single official "
            "miracle image; keep the event ambiguous."
        ),
    },
    "skeptics": {
        "title": "Extraordinary claims",
        "section": "Skeptical standard of evidence",
        "visual_type": "text_motion_graphics",
        "mood": "sharp, fair",
        "camera": "typographic documentary card",
        "transition": "cut",
        "visual": (
            "Bold type: extraordinary claims need strong evidence. A second card "
            "warns against argument from ignorance: not knowing is not proof of "
            "the supernatural."
        ),
    },
    "religious_view": {
        "title": "Religious counterpoint",
        "section": "Faith, rarity, and personal knowledge",
        "visual_type": "stock_footage",
        "mood": "respectful, quiet",
        "camera": "slow interior pan of a place of worship, no commentary graphics",
        "transition": "crossfade",
        "visual": (
            "Quiet worship interior, dust in light, a closed book, a listener. "
            "Treat the viewpoint with dignity. No caricature."
        ),
    },
    "agnostic": {
        "title": "Honest uncertainty",
        "section": "Agnostic position",
        "visual_type": "text_motion_graphics",
        "mood": "open, humble",
        "camera": "slow fade of a single line of type",
        "transition": "crossfade",
        "visual": (
            "Minimal frame with the line: sometimes the honest answer is that we "
            "do not yet know. Soft grain, night-sky bokeh in the background."
        ),
    },
    "closing": {
        "title": "Closing thought",
        "section": "The mystery may also be the mind",
        "visual_type": "combination",
        "mood": "reflective, unresolved",
        "camera": "slow pull-out from a thinking face to a wider night landscape",
        "transition": "fade_to_black",
        "visual": (
            "A person looking at an unusual sky, then the camera finds the "
            "observer rather than the sky. End on the open question: did we see "
            "a supernatural power, or a mind giving meaning to a strange event? "
            "Final title card in Hindi."
        ),
    },
}


def _label_paragraph(text: str, index: int, total: int) -> str:
    if index == 0:
        return "hook"
    if index in {1, 2}:
        return "central_question"
    if total >= 3 and index >= total - 3:
        if re.search(r"सवाल खुला|रहस्य सिर्फ|अलौकिक शक्ति देखी", text):
            return "closing"
        if index == total - 1:
            return "closing"

    for pattern, label in _TOPIC_RULES:
        if re.search(pattern, text):
            return label

    if index <= 2:
        return "central_question"
    if index <= 6:
        return "culture_and_interpretation"
    if "अनुभव" in text and index < total - 4:
        return "deep_experience"
    if index >= total - 3:
        return "closing"
    return "culture_and_interpretation"


def _draft_for_group(
    label: str, indexes: Sequence[int], paragraphs: Sequence[str]
) -> SceneDraft:
    meta = _SCENE_LIBRARY.get(label, _SCENE_LIBRARY["culture_and_interpretation"])
    visual_type = meta["visual_type"]
    return SceneDraft(
        id=_slug(label),
        title=meta["title"],
        narration_section=meta["section"],
        paragraph_indexes=tuple(indexes),
        visual_description=meta["visual"],
        visual_type=visual_type,
        mood=meta["mood"],
        camera=meta["camera"],
        transition=meta["transition"],
        requirements=_requirements_from_visual_type(visual_type),
        prompt=meta["visual"],
    )


def _merge_tiny_drafts(
    drafts: Sequence[SceneDraft], paragraphs: Sequence[str]
) -> list[SceneDraft]:
    """Keep punchy hooks, but fold one-sentence leftovers into neighbors."""
    items = list(drafts)
    changed = True
    while changed and len(items) > 2:
        changed = False
        rebuilt: list[SceneDraft] = []
        index = 0
        while index < len(items):
            current = items[index]
            word_count = count_words(
                " ".join(paragraphs[i] for i in current.paragraph_indexes)
            )
            is_edge = index == 0 or index == len(items) - 1
            if word_count < 18 and not is_edge and rebuilt:
                previous = rebuilt[-1]
                rebuilt[-1] = SceneDraft(
                    id=previous.id,
                    title=previous.title,
                    narration_section=previous.narration_section,
                    paragraph_indexes=previous.paragraph_indexes + current.paragraph_indexes,
                    visual_description=previous.visual_description,
                    visual_type=previous.visual_type,
                    mood=previous.mood,
                    camera=previous.camera,
                    transition=previous.transition,
                    requirements=previous.requirements,
                    prompt=previous.prompt,
                )
                changed = True
                index += 1
                continue
            rebuilt.append(current)
            index += 1
        items = rebuilt
    return items


def _requirements_from_visual_type(visual_type: str) -> SceneRequirements:
    if visual_type == "generated_video":
        return SceneRequirements(generated_video=True)
    if visual_type == "generated_image":
        return SceneRequirements(generated_image=True)
    if visual_type == "stock_footage":
        return SceneRequirements(stock_footage=True)
    if visual_type == "text_motion_graphics":
        return SceneRequirements(text_motion_graphics=True)
    if visual_type == "combination":
        return SceneRequirements(
            generated_video=True,
            text_motion_graphics=True,
        )
    raise ScenePlanError(f"Unknown visual_type: {visual_type}")


def _requirements_from_payload(payload: Any, visual_type: str) -> SceneRequirements:
    if not payload:
        return _requirements_from_visual_type(visual_type)
    if not isinstance(payload, Mapping):
        raise ScenePlanError("requirements must be an object.")
    values = {key: bool(payload.get(key, False)) for key in REQUIREMENT_KEYS}
    req = SceneRequirements(**values)
    req.validate()
    return req


def _parse_scene(item: Mapping[str, Any]) -> Scene:
    requirements = _requirements_from_payload(
        item.get("requirements"), str(item.get("visual_type", ""))
    )
    generation_raw = item.get("generation") or {}
    generation = SceneGenerationHint(
        provider=str(generation_raw.get("provider", "runway")),
        model=str(generation_raw.get("model", DEFAULT_RUNWAY_MODEL_ID)),
        clip_duration_seconds=int(
            generation_raw.get("clip_duration_seconds", DEFAULT_RUNWAY_CLIP_DURATION_SECONDS)
        ),
        estimated_clip_count=int(generation_raw.get("estimated_clip_count", 0)),
        prompt=str(generation_raw.get("prompt", "")),
    )
    indexes = item.get("paragraph_indexes") or []
    return Scene(
        scene_number=int(item["scene_number"]),
        id=str(item["id"]),
        title=str(item["title"]),
        narration_section=str(item["narration_section"]),
        narration_text=str(item["narration_text"]),
        start_seconds=float(item["start_seconds"]),
        end_seconds=float(item["end_seconds"]),
        duration_seconds=float(item["duration_seconds"]),
        visual_description=str(item["visual_description"]),
        visual_type=str(item["visual_type"]),
        mood=str(item["mood"]),
        camera=str(item["camera"]),
        transition=str(item["transition"]),
        paragraph_indexes=tuple(int(value) for value in indexes),
        requirements=requirements,
        generation=generation,
    )


def _parse_indexes(item: Mapping[str, Any], paragraph_count: int) -> tuple[int, ...]:
    raw = item.get("paragraph_indexes")
    if raw is None and item.get("paragraph_start") is not None:
        start = int(item["paragraph_start"])
        end = int(item.get("paragraph_end", start))
        raw = list(range(start, end + 1))
    if not isinstance(raw, Iterable) or isinstance(raw, (str, bytes)):
        raise ScenePlanError("Each scene needs paragraph_indexes.")
    indexes = tuple(int(value) for value in raw)
    if not indexes:
        raise ScenePlanError("paragraph_indexes cannot be empty.")
    if indexes != tuple(sorted(set(indexes))):
        raise ScenePlanError("paragraph_indexes must be unique and in order.")
    if indexes[0] < 0 or indexes[-1] >= paragraph_count:
        raise ScenePlanError("paragraph_indexes are out of range for the script.")
    expected = tuple(range(indexes[0], indexes[-1] + 1))
    if indexes != expected:
        raise ScenePlanError("paragraph_indexes must be a contiguous range.")
    return indexes


def _ensure_unique_draft_ids(drafts: Sequence[SceneDraft]) -> list[SceneDraft]:
    seen: dict[str, int] = {}
    unique: list[SceneDraft] = []
    for draft in drafts:
        base = draft.id or "scene"
        count = seen.get(base, 0) + 1
        seen[base] = count
        scene_id = base if count == 1 else f"{base}_{count}"
        if scene_id == draft.id:
            unique.append(draft)
            continue
        unique.append(
            SceneDraft(
                id=scene_id,
                title=draft.title,
                narration_section=draft.narration_section,
                paragraph_indexes=draft.paragraph_indexes,
                visual_description=draft.visual_description,
                visual_type=draft.visual_type,
                mood=draft.mood,
                camera=draft.camera,
                transition=draft.transition,
                requirements=draft.requirements,
                prompt=draft.prompt,
            )
        )
    return unique


def _assert_paragraph_coverage(
    drafts: Sequence[SceneDraft], paragraphs: Sequence[str]
) -> None:
    covered: list[int] = []
    for draft in drafts:
        covered.extend(draft.paragraph_indexes)
    if covered != list(range(len(paragraphs))):
        raise ScenePlanError(
            "Scene drafts must cover every script paragraph exactly once, in order."
        )


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return slug or "scene"
