"""Cost-efficient production visual plan derived from a scene plan.

Does not generate paid visuals. Leonardo/Runway APIs are never called from this module.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from services.scene_plan import Scene, ScenePlan, load_scene_plan


PRODUCTION_PLAN_VERSION = 1
PRODUCTION_ASSET_TYPES = (
    "generated_video",
    "generated_image",
    "motion_graphic",
    "text_overlay",
    "reuse",
)
UNIQUE_ASSET_TYPES = (
    "generated_video",
    "generated_image",
    "motion_graphic",
    "text_overlay",
)
LAYERS = ("base", "overlay")
CAMERA_MOVEMENTS = (
    "none",
    "hold",
    "slow_push_in",
    "slow_pull_out",
    "pan_left",
    "pan_right",
    "tilt_up",
    "ken_burns",
    "subtle_parallax",
)

# Soft production target for unique assets. Quality can exceed this.
TARGET_UNIQUE_ASSET_MIN = 20
TARGET_UNIQUE_ASSET_MAX = 30


DEFAULT_IMAGE_PROVIDER = "leonardo"
DEFAULT_IMAGE_MODEL = "phoenix-v1.0"
DEFAULT_MOTION_PROVIDER = "leonardo"
DEFAULT_MOTION_MODEL = "motion_2.0-fast"
LOCAL_PROVIDER = "local"


class ProductionPlanError(ValueError):
    """Raised when a production plan is missing, invalid, or incomplete."""


@dataclass(frozen=True)
class UniqueAsset:
    id: str
    asset_type: str
    visual_prompt: str
    estimated_duration_seconds: float
    can_reuse_elsewhere: bool = False
    used_in_scenes: tuple[int, ...] = ()
    generation_provider: str = "none"
    generation_model: str = ""
    notes: str = ""

    def validate(self) -> None:
        if not self.id.strip():
            raise ProductionPlanError("asset id cannot be empty.")
        if self.asset_type not in UNIQUE_ASSET_TYPES:
            raise ProductionPlanError(
                f"Unique asset type must be one of {', '.join(UNIQUE_ASSET_TYPES)}."
            )
        if not self.visual_prompt.strip():
            raise ProductionPlanError(f"Asset {self.id} needs a visual prompt.")
        if self.estimated_duration_seconds <= 0:
            raise ProductionPlanError(
                f"Asset {self.id} estimated_duration_seconds must be greater than 0."
            )
        if self.asset_type == "generated_video":
            if self.generation_provider not in {DEFAULT_MOTION_PROVIDER, "runway"}:
                raise ProductionPlanError(
                    f"generated_video asset {self.id} must declare generation_provider="
                    "leonardo (primary) or runway (fallback)."
                )
        if self.asset_type == "generated_image":
            if self.generation_provider not in {DEFAULT_IMAGE_PROVIDER}:
                raise ProductionPlanError(
                    f"generated_image asset {self.id} must declare generation_provider=leonardo."
                )
        if self.asset_type in {"motion_graphic", "text_overlay"}:
            if self.generation_provider not in {"none", LOCAL_PROVIDER, "ffmpeg"}:
                raise ProductionPlanError(
                    f"{self.asset_type} asset {self.id} must be local (ffmpeg/python), "
                    f"not {self.generation_provider}."
                )
        if self.generation_provider == "runway" and self.asset_type != "generated_video":
            raise ProductionPlanError(
                f"Only generated_video assets may use Runway fallback. Offending asset: {self.id}"
            )


@dataclass(frozen=True)
class VisualUse:
    asset_id: str
    asset_type: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    visual_prompt: str
    camera_movement: str
    transition: str
    layer: str = "base"
    reuse_of: Optional[str] = None
    can_reuse_elsewhere: bool = False
    notes: str = ""

    def validate(self) -> None:
        if not self.asset_id.strip():
            raise ProductionPlanError("visual asset_id cannot be empty.")
        if self.asset_type not in PRODUCTION_ASSET_TYPES:
            raise ProductionPlanError(
                f"asset_type must be one of {', '.join(PRODUCTION_ASSET_TYPES)}."
            )
        if self.layer not in LAYERS:
            raise ProductionPlanError(f"layer must be one of {', '.join(LAYERS)}.")
        if self.camera_movement not in CAMERA_MOVEMENTS:
            raise ProductionPlanError(
                f"camera_movement must be one of {', '.join(CAMERA_MOVEMENTS)}."
            )
        if self.start_seconds < 0 or self.end_seconds < 0:
            raise ProductionPlanError("Visual times cannot be negative.")
        if self.end_seconds < self.start_seconds:
            raise ProductionPlanError("Visual end_seconds cannot be before start_seconds.")
        if abs((self.end_seconds - self.start_seconds) - self.duration_seconds) > 0.05:
            raise ProductionPlanError(
                "Visual duration_seconds must equal end_seconds - start_seconds."
            )
        if self.duration_seconds <= 0:
            raise ProductionPlanError("Visual duration_seconds must be greater than 0.")
        if self.asset_type == "reuse":
            if not (self.reuse_of or "").strip():
                raise ProductionPlanError(
                    f"Reuse visual {self.asset_id} must set reuse_of to an existing asset."
                )
        elif self.reuse_of:
            raise ProductionPlanError(
                f"Non-reuse visual {self.asset_id} cannot set reuse_of."
            )
        if self.asset_type == "generated_image" and self.camera_movement in {"none", "hold"}:
            raise ProductionPlanError(
                f"generated_image {self.asset_id} needs camera movement for assembly, "
                "not a static hold."
            )


@dataclass(frozen=True)
class SceneProduction:
    scene_number: int
    id: str
    title: str
    narration_section: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    visual_strategy: str
    mood: str
    transition: str
    visual_assets: tuple[VisualUse, ...]

    def validate(self) -> None:
        if self.scene_number < 1:
            raise ProductionPlanError("scene_number must start at 1.")
        if not self.id.strip() or not self.title.strip():
            raise ProductionPlanError("Each production scene needs id and title.")
        if not self.visual_strategy.strip():
            raise ProductionPlanError(f"Scene {self.scene_number} needs a visual_strategy.")
        if not self.visual_assets:
            raise ProductionPlanError(f"Scene {self.scene_number} has no visual assets.")
        if abs((self.end_seconds - self.start_seconds) - self.duration_seconds) > 0.05:
            raise ProductionPlanError(
                "Scene duration_seconds must equal end_seconds - start_seconds."
            )
        for asset in self.visual_assets:
            asset.validate()
            if asset.start_seconds + 0.05 < self.start_seconds:
                raise ProductionPlanError(
                    f"Scene {self.scene_number} visual starts before the scene."
                )
            if asset.end_seconds - 0.05 > self.end_seconds:
                raise ProductionPlanError(
                    f"Scene {self.scene_number} visual ends after the scene."
                )
        _assert_base_coverage(self)


@dataclass(frozen=True)
class ProductionTotals:
    total_unique_assets: int
    generated_video_count: int
    generated_image_count: int
    motion_graphic_count: int
    text_overlay_count: int
    reuse_count: int
    estimated_runway_generated_assets: int
    estimated_leonardo_image_assets: int = 0
    estimated_leonardo_motion_assets: int = 0

    def validate(self) -> None:
        if self.total_unique_assets <= 0:
            raise ProductionPlanError("total_unique_assets must be greater than 0.")
        if self.estimated_leonardo_image_assets != self.generated_image_count:
            raise ProductionPlanError(
                "estimated_leonardo_image_assets must equal generated_image_count."
            )
        if self.estimated_leonardo_motion_assets != self.generated_video_count:
            raise ProductionPlanError(
                "estimated_leonardo_motion_assets must equal generated_video_count."
            )
        if self.estimated_runway_generated_assets < 0:
            raise ProductionPlanError("estimated_runway_generated_assets cannot be negative.")
        unique_sum = (
            self.generated_video_count
            + self.generated_image_count
            + self.motion_graphic_count
            + self.text_overlay_count
        )
        if unique_sum != self.total_unique_assets:
            raise ProductionPlanError(
                "Type counts must sum to total_unique_assets "
                f"({unique_sum} vs {self.total_unique_assets})."
            )
        if self.reuse_count < 0:
            raise ProductionPlanError("reuse_count cannot be negative.")


@dataclass(frozen=True)
class ProductionPlan:
    version: int
    source_scene_plan: str
    source_script: str
    source_audio: str
    audio_duration_seconds: float
    planner: str
    totals: ProductionTotals
    assets: tuple[UniqueAsset, ...]
    scenes: tuple[SceneProduction, ...]
    notes: tuple[str, ...] = ()

    def validate(self, source: Optional[ScenePlan] = None) -> None:
        if self.version != PRODUCTION_PLAN_VERSION:
            raise ProductionPlanError(
                f"Unsupported production plan version: {self.version}"
            )
        if not self.scenes:
            raise ProductionPlanError("Production plan contains no scenes.")
        self.totals.validate()
        seen_ids: set[str] = set()
        type_counts = {key: 0 for key in UNIQUE_ASSET_TYPES}
        for asset in self.assets:
            asset.validate()
            if asset.id in seen_ids:
                raise ProductionPlanError(f"Duplicate unique asset id: {asset.id}")
            seen_ids.add(asset.id)
            type_counts[asset.asset_type] += 1
        if len(self.assets) != self.totals.total_unique_assets:
            raise ProductionPlanError("totals.total_unique_assets does not match assets[].")
        if type_counts["generated_video"] != self.totals.generated_video_count:
            raise ProductionPlanError("generated_video_count does not match assets[].")
        if type_counts["generated_image"] != self.totals.generated_image_count:
            raise ProductionPlanError("generated_image_count does not match assets[].")
        if type_counts["motion_graphic"] != self.totals.motion_graphic_count:
            raise ProductionPlanError("motion_graphic_count does not match assets[].")
        if type_counts["text_overlay"] != self.totals.text_overlay_count:
            raise ProductionPlanError("text_overlay_count does not match assets[].")

        reuse_count = 0
        previous_end = 0.0
        for index, scene in enumerate(self.scenes, start=1):
            scene.validate()
            if scene.scene_number != index:
                raise ProductionPlanError(
                    "scene_number values must be contiguous starting at 1."
                )
            if index == 1 and scene.start_seconds > 0.05:
                raise ProductionPlanError("The first scene must start at 0 seconds.")
            if scene.start_seconds + 0.08 < previous_end:
                raise ProductionPlanError("Production scenes overlap.")
            if scene.start_seconds - previous_end > 0.08:
                raise ProductionPlanError("Production scenes leave a timeline gap.")
            previous_end = scene.end_seconds
            for visual in scene.visual_assets:
                catalog_id = visual.reuse_of if visual.asset_type == "reuse" else visual.asset_id
                if catalog_id not in seen_ids:
                    raise ProductionPlanError(
                        f"Scene {scene.scene_number} references unknown asset {catalog_id}."
                    )
                catalog = next(item for item in self.assets if item.id == catalog_id)
                if visual.asset_type == "reuse":
                    reuse_count += 1
                    if catalog.asset_type not in UNIQUE_ASSET_TYPES:
                        raise ProductionPlanError("reuse_of must point at a unique asset.")
                elif visual.asset_type != catalog.asset_type:
                    raise ProductionPlanError(
                        f"Scene {scene.scene_number} asset type mismatch for {visual.asset_id}."
                    )
        if abs(previous_end - self.audio_duration_seconds) > 0.12:
            raise ProductionPlanError(
                "Production timeline does not cover the full audio duration "
                f"({previous_end:.2f}s vs {self.audio_duration_seconds:.2f}s)."
            )
        if reuse_count != self.totals.reuse_count:
            raise ProductionPlanError("reuse_count does not match reuse visuals in scenes.")

        if source is not None:
            _assert_matches_scene_plan(self, source)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "source_scene_plan": self.source_scene_plan,
            "source_script": self.source_script,
            "source_audio": self.source_audio,
            "audio_duration_seconds": round(self.audio_duration_seconds, 2),
            "planner": self.planner,
            "notes": list(self.notes),
            "totals": asdict(self.totals),
            "assets": [asdict(asset) for asset in self.assets],
            "scenes": [_scene_to_dict(scene) for scene in self.scenes],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"

    def to_markdown(self) -> str:
        return render_production_plan_markdown(self)


def parse_production_plan(payload: Mapping[str, Any]) -> ProductionPlan:
    try:
        totals_raw = payload["totals"]
        totals = ProductionTotals(
            total_unique_assets=int(totals_raw["total_unique_assets"]),
            generated_video_count=int(totals_raw["generated_video_count"]),
            generated_image_count=int(totals_raw["generated_image_count"]),
            motion_graphic_count=int(totals_raw["motion_graphic_count"]),
            text_overlay_count=int(totals_raw.get("text_overlay_count", 0)),
            reuse_count=int(totals_raw["reuse_count"]),
            estimated_runway_generated_assets=int(
                totals_raw.get("estimated_runway_generated_assets", 0)
            ),
            estimated_leonardo_image_assets=int(
                totals_raw.get(
                    "estimated_leonardo_image_assets",
                    totals_raw.get("generated_image_count", 0),
                )
            ),
            estimated_leonardo_motion_assets=int(
                totals_raw.get(
                    "estimated_leonardo_motion_assets",
                    totals_raw.get("generated_video_count", 0),
                )
            ),
        )
        assets = tuple(_parse_unique_asset(item) for item in payload["assets"])
        scenes = tuple(_parse_scene_production(item) for item in payload["scenes"])
        plan = ProductionPlan(
            version=int(payload.get("version", PRODUCTION_PLAN_VERSION)),
            source_scene_plan=str(payload.get("source_scene_plan", "")),
            source_script=str(payload.get("source_script", "")),
            source_audio=str(payload.get("source_audio", "")),
            audio_duration_seconds=float(payload["audio_duration_seconds"]),
            planner=str(payload.get("planner", "unknown")),
            totals=totals,
            assets=assets,
            scenes=scenes,
            notes=tuple(str(item) for item in payload.get("notes", [])),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ProductionPlanError(f"Production plan JSON is invalid: {exc}") from exc
    plan.validate()
    return plan


def load_production_plan(path: Path) -> ProductionPlan:
    path = Path(path)
    if not path.exists():
        raise ProductionPlanError(f"Production plan not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProductionPlanError(f"Production plan is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ProductionPlanError("Production plan JSON must be an object.")
    return parse_production_plan(payload)


def save_production_plan(plan: ProductionPlan, path: Path) -> Path:
    plan.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(plan.to_json(), encoding="utf-8")
    return path


def save_production_plan_markdown(plan: ProductionPlan, path: Path) -> Path:
    plan.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(plan.to_markdown(), encoding="utf-8")
    return path


def optimize_scene_plan(
    scene_plan: ScenePlan,
    *,
    source_scene_plan: str = "",
) -> ProductionPlan:
    """Map an existing timed scene plan onto a cost-efficient visual plan."""
    scene_plan.validate()
    catalog: dict[str, UniqueAsset] = {}
    scenes: list[SceneProduction] = []
    reuse_count = 0

    for scene in scene_plan.scenes:
        uses = _visuals_for_scene(scene)
        if not uses:
            raise ProductionPlanError(f"No production visuals defined for scene {scene.id}.")
        for visual in uses:
            if visual.asset_type == "reuse":
                reuse_count += 1
                existing = catalog.get(visual.reuse_of or "")
                if existing and scene.scene_number not in existing.used_in_scenes:
                    catalog[existing.id] = UniqueAsset(
                        id=existing.id,
                        asset_type=existing.asset_type,
                        visual_prompt=existing.visual_prompt,
                        estimated_duration_seconds=existing.estimated_duration_seconds,
                        can_reuse_elsewhere=True,
                        used_in_scenes=existing.used_in_scenes + (scene.scene_number,),
                        generation_provider=existing.generation_provider,
                        generation_model=existing.generation_model,
                        notes=existing.notes,
                    )
                continue
            existing = catalog.get(visual.asset_id)
            if existing is None:
                catalog[visual.asset_id] = UniqueAsset(
                    id=visual.asset_id,
                    asset_type=visual.asset_type,
                    visual_prompt=visual.visual_prompt,
                    estimated_duration_seconds=_unique_generation_duration(visual),
                    can_reuse_elsewhere=visual.can_reuse_elsewhere,
                    used_in_scenes=(scene.scene_number,),
                    generation_provider=_provider_for_asset(visual.asset_type),
                    generation_model=_model_for_asset(visual.asset_type),
                    notes=visual.notes,
                )
            else:
                scenes_used = existing.used_in_scenes + (scene.scene_number,)
                catalog[visual.asset_id] = UniqueAsset(
                    id=existing.id,
                    asset_type=existing.asset_type,
                    visual_prompt=existing.visual_prompt,
                    estimated_duration_seconds=existing.estimated_duration_seconds,
                    can_reuse_elsewhere=existing.can_reuse_elsewhere or visual.can_reuse_elsewhere,
                    used_in_scenes=scenes_used,
                    generation_provider=existing.generation_provider,
                    generation_model=existing.generation_model,
                    notes=existing.notes,
                )
        scenes.append(
            SceneProduction(
                scene_number=scene.scene_number,
                id=scene.id,
                title=scene.title,
                narration_section=scene.narration_section,
                start_seconds=scene.start_seconds,
                end_seconds=scene.end_seconds,
                duration_seconds=scene.duration_seconds,
                visual_strategy=_strategy_for_scene(scene),
                mood=scene.mood,
                transition=scene.transition,
                visual_assets=tuple(uses),
            )
        )

    assets = tuple(catalog.values())
    type_counts = {key: 0 for key in UNIQUE_ASSET_TYPES}
    for asset in assets:
        type_counts[asset.asset_type] += 1
    totals = ProductionTotals(
        total_unique_assets=len(assets),
        generated_video_count=type_counts["generated_video"],
        generated_image_count=type_counts["generated_image"],
        motion_graphic_count=type_counts["motion_graphic"],
        text_overlay_count=type_counts["text_overlay"],
        reuse_count=reuse_count,
        estimated_runway_generated_assets=sum(
            1 for asset in assets if asset.generation_provider == "runway"
        ),
        estimated_leonardo_image_assets=type_counts["generated_image"],
        estimated_leonardo_motion_assets=type_counts["generated_video"],
    )
    plan = ProductionPlan(
        version=PRODUCTION_PLAN_VERSION,
        source_scene_plan=source_scene_plan,
        source_script=scene_plan.source_script,
        source_audio=scene_plan.source_audio,
        audio_duration_seconds=scene_plan.audio_duration_seconds,
        planner="production-optimizer",
        totals=totals,
        assets=assets,
        scenes=tuple(scenes),
        notes=(
            "Optimized from the existing scene plan without changing narration timings.",
            "Generated video is reserved for moments where motion carries the idea.",
            "Stills use Ken Burns/parallax in assembly. Motion graphics cover concepts and data.",
            "Each generated_image asset is one Leonardo Phoenix 1.0 FAST still.",
            "Each generated_video asset is one Leonardo Motion 2.0 Fast clip (tested RESOLUTION_480).",
            "Motion graphics and text overlays are local FFmpeg/Python jobs, not Leonardo/Runway.",
            "Runway remains a fallback provider in code but is not used for this production plan.",
            "No paid visual generation was performed while creating this plan.",
            "Human-subject prompts use Indian context where narration calls for people; Lourdes and Fatima keep their European historical settings; science/psychology graphics stay conceptual.",
        ),
    )
    plan.validate(source=scene_plan)
    return plan


def render_production_plan_markdown(plan: ProductionPlan) -> str:
    lines = [
        "# Miracles & the Supernatural — Production Visual Plan",
        "",
        "Cost-efficient visual plan for the first production cut. Narration, voice, and",
        "production audio are unchanged. No paid visual generation was performed.",
        "",
        f"- Source scene plan: `{plan.source_scene_plan or 'in-memory'}`",
        f"- Source script: `{plan.source_script}`",
        f"- Source audio: `{plan.source_audio}` ({plan.audio_duration_seconds:.1f}s)",
        "",
        "## Scene overview",
        "",
        "| Scene | Time | Visual Strategy | Assets | Notes |",
        "|---|---|---|---:|---|",
    ]
    for scene in plan.scenes:
        start = _fmt_time(scene.start_seconds)
        end = _fmt_time(scene.end_seconds)
        unique_in_scene = [
            visual
            for visual in scene.visual_assets
            if visual.asset_type != "reuse"
        ]
        reuse_in_scene = [
            visual.reuse_of or visual.asset_id
            for visual in scene.visual_assets
            if visual.asset_type == "reuse"
        ]
        asset_count = len({visual.asset_id for visual in unique_in_scene}) + len(reuse_in_scene)
        notes = "; ".join(
            f"{visual.asset_type}:{visual.asset_id}"
            if visual.asset_type != "reuse"
            else f"reuse:{visual.reuse_of}"
            for visual in scene.visual_assets
        )
        lines.append(
            f"| {scene.scene_number}. {scene.id} | {start}–{end} | "
            f"{scene.visual_strategy} | {asset_count} | {notes} |"
        )

    totals = plan.totals
    lines.extend(
        [
            "",
            "## Asset totals",
            "",
            f"- **total_unique_assets:** {totals.total_unique_assets}",
            f"- **generated_video_count:** {totals.generated_video_count}",
            f"- **generated_image_count:** {totals.generated_image_count}",
            f"- **motion_graphic_count:** {totals.motion_graphic_count}",
            f"- **text_overlay_count:** {totals.text_overlay_count}",
            f"- **reuse_count:** {totals.reuse_count}",
            f"- **estimated Leonardo Phoenix stills:** {totals.estimated_leonardo_image_assets}",
            f"- **estimated Leonardo Motion 2.0 Fast clips:** {totals.estimated_leonardo_motion_assets}",
            f"- **estimated Runway-generated assets (unused fallback):** "
            f"{totals.estimated_runway_generated_assets}",
            "",
            "Original scene plan implied ~99 five-second generated clips if every video scene",
            "was filled with generated footage. This plan treats video as a scarce resource.",
            "",
            "## Unique assets",
            "",
        ]
    )
    for asset in plan.assets:
        reuse = "yes" if asset.can_reuse_elsewhere else "no"
        scenes = ", ".join(str(number) for number in asset.used_in_scenes)
        lines.extend(
            [
                f"### `{asset.id}` ({asset.asset_type})",
                "",
                f"- Estimated duration: {asset.estimated_duration_seconds:.1f}s",
                f"- Can reuse elsewhere: {reuse}",
                f"- Used in scenes: {scenes}",
                f"- Provider: {asset.generation_provider or 'none'}",
                f"- Model: {asset.generation_model or 'n/a'}",
                f"- Prompt: {asset.visual_prompt}",
                "",
            ]
        )

    lines.extend(
        [
            "## Scene-by-scene plan",
            "",
        ]
    )
    for scene in plan.scenes:
        lines.extend(
            [
                f"### Scene {scene.scene_number}: {scene.title}",
                "",
                f"- ID: `{scene.id}`",
                f"- Narration: {_fmt_time(scene.start_seconds)}–{_fmt_time(scene.end_seconds)} "
                f"({scene.duration_seconds:.1f}s)",
                f"- Mood: {scene.mood}",
                f"- Scene transition: {scene.transition}",
                f"- Strategy: {scene.visual_strategy}",
                "",
                "| Asset | Type | Time | Duration | Camera | Transition | Reuse |",
                "|---|---|---|---:|---|---|---|",
            ]
        )
        for visual in scene.visual_assets:
            reuse = visual.reuse_of or ("yes" if visual.can_reuse_elsewhere else "no")
            lines.append(
                f"| `{visual.asset_id}` | {visual.asset_type} | "
                f"{_fmt_time(visual.start_seconds)}–{_fmt_time(visual.end_seconds)} | "
                f"{visual.duration_seconds:.1f}s | {visual.camera_movement} | "
                f"{visual.transition} | {reuse} |"
            )
        lines.append("")
        for visual in scene.visual_assets:
            lines.append(f"- **{visual.asset_id}:** {visual.visual_prompt}")
        lines.append("")

    lines.extend(
        [
            "## Notes",
            "",
        ]
    )
    for note in plan.notes:
        lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)


def _visuals_for_scene(scene: Scene) -> list[VisualUse]:
    builder = _SCENE_VISUALS.get(scene.id, _fallback_visuals)
    return builder(scene)


def _strategy_for_scene(scene: Scene) -> str:
    return _SCENE_STRATEGIES.get(
        scene.id,
        "Hold one establishing still with slow camera movement; avoid extra generated clips.",
    )


def _hook_visuals(scene: Scene) -> list[VisualUse]:
    hospital, crowd, prayer = _weighted_spans(scene, (12, 14, 16.6))
    overlay_duration = min(6.6, prayer[2] * 0.4)
    question = (
        round(prayer[1] - overlay_duration, 3),
        prayer[1],
        round(overlay_duration, 3),
    )
    return [
        _image(
            "img_hospital_corridor",
            hospital,
            (
                "Photoreal documentary still: empty contemporary Indian hospital corridor at dusk, "
                "one vacant bed visible through an open door, muted teal and warm practical lights, "
                "no miracle glow, no identifiable patient, cinematic 1280x720"
            ),
            camera="slow_push_in",
            transition=scene.transition,
            reusable=True,
        ),
        _video(
            "vid_hook_ambiguous_light",
            crowd,
            (
                "Cinematic documentary clip of a contemporary Indian crowd of mixed ages in "
                "everyday clothing looking toward an indistinct glow in the distance. Light remains "
                "ambiguous, not a confirmed apparition. Soft handheld drift, muted gold and blue, "
                "realistic Indian faces, no traditional costume spectacle, no text, no logos"
            ),
            camera="slow_push_in",
            transition="cross_dissolve",
            reusable=True,
        ),
        _image(
            "img_prayer_uncertainty",
            prayer,
            (
                "Close documentary still of adult Indian hands in quiet prayer, face partly out "
                "of frame, ordinary contemporary indoor light, uncertainty rather than ecstasy, no "
                "temple or religious symbol centered as proof, photoreal, 1280x720"
            ),
            camera="ken_burns",
            transition="cross_dissolve",
            reusable=True,
        ),
        _text(
            "txt_hook_question",
            question,
            (
                "Minimal Hindi title card over a darkened still: 'क्या हर अनोखी घटना चमत्कार "
                "होती है?' Clean sans-serif, slow fade, no spectacle"
            ),
            camera="none",
            transition="cross_dissolve",
            layer="overlay",
        ),
    ]


def _interpretation_visuals(scene: Scene) -> list[VisualUse]:
    observers, questions = _weighted_spans(scene, (18, 40))
    return [
        _image(
            "img_observers_ambiguous_event",
            observers,
            (
                "Wide documentary still: several Indian civilians of different ages in everyday "
                "clothing observing the same ambiguous outdoor event in an ordinary neighborhood, "
                "mixed expressions, faint abstract cultural motifs without naming a religion or "
                "showing a temple, overcast light, 1280x720"
            ),
            camera="pan_right",
            transition=scene.transition,
            reusable=True,
        ),
        _graphic(
            "mg_three_questions",
            questions,
            (
                "Editorial motion graphic with three sequential cards in Hindi/English: "
                "1 unusual event, 2 accurate report, 3 supernatural cause. Neutral evidence "
                "board, no miracle imagery, calm kinetic type"
            ),
            camera="subtle_parallax",
            transition="graphic_wipe",
        ),
    ]


def _agency_visuals(scene: Scene) -> list[VisualUse]:
    (span,) = _weighted_spans(scene, (1,))
    return [
        _video(
            "vid_agency_night",
            span,
            (
                "Nighttime interior documentary clip: an Indian person in an ordinary "
                "contemporary Indian home reacts to an unclear sound, curtain shifts, shadows "
                "move, no ghost or figure is revealed. Natural low light, subtle tension, "
                "photoreal, single continuous take feeling"
            ),
            camera="slow_push_in",
            transition=scene.transition,
        )
    ]


def _apophenia_visuals(scene: Scene) -> list[VisualUse]:
    (span,) = _weighted_spans(scene, (1,))
    return [
        _video(
            "vid_apophenia_clouds",
            span,
            (
                "Time-lapse documentary clip of ordinary monsoon clouds in which a face-like "
                "pattern briefly appears and dissolves back into randomness. No divine figure, "
                "restrained wonder, photoreal sky"
            ),
            camera="tilt_up",
            transition=scene.transition,
        )
    ]


def _confirmation_visuals(scene: Scene) -> list[VisualUse]:
    plate, graphic = _weighted_spans(scene, (8, 21))
    return [
        _reuse(
            "img_prayer_uncertainty",
            plate,
            (
                "Reuse the prayer still as a memory plate while narration introduces "
                "confirmation bias."
            ),
            camera="slow_push_in",
            transition=scene.transition,
        ),
        _graphic(
            "mg_confirmation_bias",
            graphic,
            (
                "Motion graphic memory board: one vividly highlighted 'answered' prayer versus "
                "many faded unanswered entries; a prediction label is rewritten after an event. "
                "Neutral documentary type, no endorsement of any faith"
            ),
            camera="slow_push_in",
            transition="graphic_wipe",
        ),
    ]


def _memory_visuals(scene: Scene) -> list[VisualUse]:
    (span,) = _weighted_spans(scene, (1,))
    return [
        _video(
            "vid_memory_reconstruction",
            span,
            (
                "Intimate documentary clip of an Indian person recalling an intense event while "
                "the remembered image subtly restitches: a detail shifts, a blank is filled by a "
                "later explanation. Ordinary contemporary room, photoreal, not horror, confidence "
                "separated from accuracy"
            ),
            camera="slow_push_in",
            transition=scene.transition,
        )
    ]


def _meaning_visuals(scene: Scene) -> list[VisualUse]:
    vivid, grief, stories = _weighted_spans(scene, (20, 22, 25))
    return [
        _image(
            "img_vivid_experience",
            vivid,
            (
                "Close documentary portrait of an Indian adult after an intense personal "
                "experience, eyes wet, ordinary contemporary Indian room, earthly lighting, "
                "everyday clothing, no supernatural proof in frame, 1280x720"
            ),
            camera="slow_push_in",
            transition=scene.transition,
        ),
        _image(
            "img_grief_and_hope",
            grief,
            (
                "Respectful still of a contemporary Indian hospital waiting area at dawn: two "
                "Indian family members holding hands, empty chair, window light, no staged "
                "miracle recovery, photoreal 1280x720"
            ),
            camera="ken_burns",
            transition="cross_dissolve",
            reusable=True,
        ),
        _image(
            "img_story_transmission",
            stories,
            (
                "Documentary still of an Indian family conversation around a table with a book "
                "and a muted television in the background. Communal storytelling in a contemporary "
                "Indian home, everyday clothing, no ridicule, warm practical light, 1280x720"
            ),
            camera="pan_left",
            transition="cross_dissolve",
        ),
    ]


def _science_visuals(scene: Scene) -> list[VisualUse]:
    lab, graphic = _weighted_spans(scene, (14, 29))
    return [
        _image(
            "img_science_lab_board",
            lab,
            (
                "Clean modern research-room still: evidence board, notebooks, and instruments, "
                "no people in identifiable close-up, cool daylight, documentary 1280x720"
            ),
            camera="slow_push_in",
            transition=scene.transition,
            reusable=True,
        ),
        _graphic(
            "mg_science_criteria",
            graphic,
            (
                "Motion graphic of scientific tests for a claim: clear event, independent "
                "evidence, reduced error/deception, repeatability. A final panel remains blank "
                "for an untestable supernatural cause without a prediction"
            ),
            camera="subtle_parallax",
            transition="match_cut",
        ),
    ]


def _step_visuals(scene: Scene) -> list[VisualUse]:
    hospital, graphic = _weighted_spans(scene, (10, 33))
    return [
        _reuse(
            "img_hospital_corridor",
            hospital,
            "Reuse the hospital corridor as a clinical establishing plate for the STEP trial.",
            camera="slow_pull_out",
            transition=scene.transition,
        ),
        _graphic(
            "mg_step_trial",
            graphic,
            (
                "Neutral reconstruction of the STEP trial: randomized groups, intercessory "
                "prayer assignment, heart-bypass recovery, 2006 American Heart Journal. Show "
                "complication comparison without a universal conclusion about all prayer"
            ),
            camera="subtle_parallax",
            transition="clean_cut",
        ),
    ]


def _recovery_visuals(scene: Scene) -> list[VisualUse]:
    (span,) = _weighted_spans(scene, (1,))
    return [
        _graphic(
            "mg_medical_recovery",
            span,
            (
                "Medical timeline motion graphic: fluctuating illness, delayed treatment "
                "effect, uncertain diagnosis, regression to the mean, placebo, incomplete "
                "records, and success-case selection. No invented patient or disease"
            ),
            camera="pan_right",
            transition=scene.transition,
        )
    ]


def _lourdes_visuals(scene: Scene) -> list[VisualUse]:
    pilgrims, records, graphic = _weighted_spans(scene, (10, 9, 10.3))
    return [
        _image(
            "img_lourdes_pilgrims",
            pilgrims,
            (
                "Respectful wide still of a Catholic pilgrimage crowd at Lourdes in southwestern "
                "France: rain, candles, Pyrenees-town shrine architecture, historically European "
                "pilgrims. Inspired by Lourdes without copying a copyrighted photograph. No instant "
                "miraculous cure shown as fact, 1280x720"
            ),
            camera="pan_right",
            transition=scene.transition,
        ),
        _image(
            "img_lourdes_records",
            records,
            (
                "Archival-style still of medical review folders and annotated pages on a wooden "
                "desk in a Lourdes medical-bureau setting. Fictionalized French/European documents, "
                "no real patient names, muted paper texture, 1280x720"
            ),
            camera="ken_burns",
            transition="page_turn",
        ),
        _graphic(
            "mg_selection_effect",
            graphic,
            (
                "Analytical graphic: a few cases marked unexplained or recognized, against a "
                "much larger field of unreported outcomes and non-recoveries. Label: selection "
                "effect. Unexplained is not proven supernatural"
            ),
            camera="subtle_parallax",
            transition="graphic_wipe",
        ),
    ]


def _fatima_visuals(scene: Scene) -> list[VisualUse]:
    crowd, graphic = _weighted_spans(scene, (14, 10.3))
    return [
        _video(
            "vid_fatima_crowd",
            crowd,
            (
                "Historical documentary clip in archival-inspired color: 13 October 1917 at Cova "
                "da Iria, Fátima, Portugal. Rural Portuguese crowd in period clothing looking toward "
                "a bright sun, wet ground, optical shimmer, conflicting faces. No CGI deity, no "
                "Indian setting, no single official miracle image"
            ),
            camera="tilt_up",
            transition=scene.transition,
        ),
        _graphic(
            "mg_fatima_hypotheses",
            graphic,
            (
                "Comparison graphic of non-identical witness descriptions plus competing "
                "hypotheses: optical effect, expectation, suggestion, perception. Explicit note: "
                "no controlled recording"
            ),
            camera="subtle_parallax",
            transition="archival_flicker",
        ),
    ]


def _viewpoints_visuals(scene: Scene) -> list[VisualUse]:
    skeptic, faith, agnostic = _weighted_spans(scene, (17, 17, 18))
    return [
        _image(
            "img_viewpoint_skeptic",
            skeptic,
            (
                "Quiet study still: an Indian investigator or academic at a desk with notes and "
                "natural-explanation diagrams, contemporary Indian study or university office, "
                "cool daylight, everyday clothing, respectful rather than sarcastic, 1280x720"
            ),
            camera="slow_push_in",
            transition=scene.transition,
        ),
        _image(
            "img_viewpoint_faith",
            faith,
            (
                "Respectful still of a quiet contemporary Indian home prayer space, dust in "
                "window light, closed book, an Indian listener in silhouette. Modest and everyday, "
                "no grand temple, dignity, no caricature, 1280x720"
            ),
            camera="ken_burns",
            transition="cross_dissolve",
        ),
        _image(
            "img_viewpoint_agnostic",
            agnostic,
            (
                "Night landscape still with an Indian person small in frame on an ordinary "
                "terrace or open ground, looking at an uncertain sky. Humble, unresolved, "
                "photoreal 1280x720"
            ),
            camera="slow_pull_out",
            transition="cross_dissolve",
            reusable=True,
        ),
    ]


def _closing_visuals(scene: Scene) -> list[VisualUse]:
    reflection, question = _weighted_spans(scene, (22, 13.4))
    return [
        _video(
            "vid_closing_reflection",
            reflection,
            (
                "Poetic documentary clip: slow pullback from a thoughtful Indian face into a "
                "wide ambiguous landscape of light and shadow. Could be an extraordinary event or "
                "a mind seeking meaning. Quiet, unresolved, no confirmed miracle, no temple "
                "spectacle"
            ),
            camera="slow_pull_out",
            transition=scene.transition,
        ),
        _reuse(
            "vid_hook_ambiguous_light",
            question,
            "Return to the opening ambiguous light as the final question lands.",
            camera="hold",
            transition="cross_dissolve",
        ),
        _text(
            "txt_open_question",
            question,
            (
                "Final Hindi card: 'क्या हमने अलौकिक शक्ति देखी थी, या अपने दिमाग को एक "
                "अनोखी घटना का अर्थ देते हुए देखा?' Slow fade to black"
            ),
            camera="none",
            transition="fade_to_black",
            layer="overlay",
        ),
    ]


def _fallback_visuals(scene: Scene) -> list[VisualUse]:
    (span,) = _weighted_spans(scene, (1,))
    return [
        _image(
            f"img_{scene.id}_establishing",
            span,
            scene.visual_description or scene.generation.prompt,
            camera="ken_burns",
            transition=scene.transition,
        )
    ]


_SCENE_VISUALS = {
    "hook": _hook_visuals,
    "interpretation": _interpretation_visuals,
    "agency_detection": _agency_visuals,
    "apophenia": _apophenia_visuals,
    "confirmation_bias": _confirmation_visuals,
    "memory": _memory_visuals,
    "meaning_and_social_influence": _meaning_visuals,
    "scientific_framework": _science_visuals,
    "step_trial": _step_visuals,
    "medical_recovery": _recovery_visuals,
    "lourdes": _lourdes_visuals,
    "fatima": _fatima_visuals,
    "competing_viewpoints": _viewpoints_visuals,
    "open_question": _closing_visuals,
}

_SCENE_STRATEGIES = {
    "hook": "Montage of two stills and one motion beat, then a title question overlay.",
    "interpretation": "Establishing observers still, then a three-question evidence graphic.",
    "agency_detection": "One generated night interior clip; motion is the idea.",
    "apophenia": "One cloud-pattern clip held under the full explanation.",
    "confirmation_bias": "Reuse the prayer plate, then a memory-board motion graphic.",
    "memory": "One generated clip of a reconstructed recollection.",
    "meaning_and_social_influence": "Three stills at topic shifts: intensity, hope, social spread.",
    "scientific_framework": "Lab establishing still, then criteria motion graphic.",
    "step_trial": "Reuse hospital plate, then study-design motion graphic.",
    "medical_recovery": "Single educational timeline graphic for natural explanations.",
    "lourdes": "Pilgrim still, archival still, then selection-effect graphic.",
    "fatima": "One atmospheric crowd clip, then competing-hypothesis graphic.",
    "competing_viewpoints": "Three portrait stills, one per honest position.",
    "open_question": "Generated reflective pullback, reused opening light, final question card.",
}


def _weighted_spans(scene: Scene, weights: Sequence[float]) -> list[tuple[float, float, float]]:
    total = float(sum(weights))
    cursor = scene.start_seconds
    spans: list[tuple[float, float, float]] = []
    for index, weight in enumerate(weights):
        if index == len(weights) - 1:
            end = scene.end_seconds
        else:
            end = min(scene.end_seconds, cursor + scene.duration_seconds * (weight / total))
        start = cursor
        duration = max(end - start, 0.01)
        spans.append((round(start, 3), round(end, 3), round(duration, 3)))
        cursor = end
    if spans:
        last_start = spans[-1][0]
        spans[-1] = (
            last_start,
            round(scene.end_seconds, 3),
            round(scene.end_seconds - last_start, 3),
        )
    return spans


def _image(
    asset_id: str,
    span: tuple[float, float, float],
    prompt: str,
    *,
    camera: str,
    transition: str,
    reusable: bool = False,
    layer: str = "base",
) -> VisualUse:
    return VisualUse(
        asset_id=asset_id,
        asset_type="generated_image",
        start_seconds=span[0],
        end_seconds=span[1],
        duration_seconds=span[2],
        visual_prompt=prompt,
        camera_movement=camera,
        transition=transition,
        layer=layer,
        can_reuse_elsewhere=reusable,
    )


def _video(
    asset_id: str,
    span: tuple[float, float, float],
    prompt: str,
    *,
    camera: str,
    transition: str,
    reusable: bool = False,
) -> VisualUse:
    return VisualUse(
        asset_id=asset_id,
        asset_type="generated_video",
        start_seconds=span[0],
        end_seconds=span[1],
        duration_seconds=span[2],
        visual_prompt=prompt,
        camera_movement=camera,
        transition=transition,
        can_reuse_elsewhere=reusable,
        notes="Generate one Motion 2.0 Fast clip; assembly holds or gently loops to cover narration.",
    )


def _graphic(
    asset_id: str,
    span: tuple[float, float, float],
    prompt: str,
    *,
    camera: str,
    transition: str,
) -> VisualUse:
    return VisualUse(
        asset_id=asset_id,
        asset_type="motion_graphic",
        start_seconds=span[0],
        end_seconds=span[1],
        duration_seconds=span[2],
        visual_prompt=prompt,
        camera_movement=camera,
        transition=transition,
    )


def _text(
    asset_id: str,
    span: tuple[float, float, float],
    prompt: str,
    *,
    camera: str,
    transition: str,
    layer: str = "overlay",
) -> VisualUse:
    return VisualUse(
        asset_id=asset_id,
        asset_type="text_overlay",
        start_seconds=span[0],
        end_seconds=span[1],
        duration_seconds=span[2],
        visual_prompt=prompt,
        camera_movement=camera,
        transition=transition,
        layer=layer,
    )


def _reuse(
    asset_id: str,
    span: tuple[float, float, float],
    prompt: str,
    *,
    camera: str,
    transition: str,
) -> VisualUse:
    return VisualUse(
        asset_id=f"reuse_{asset_id}_{span[0]:.0f}",
        asset_type="reuse",
        start_seconds=span[0],
        end_seconds=span[1],
        duration_seconds=span[2],
        visual_prompt=prompt,
        camera_movement=camera,
        transition=transition,
        reuse_of=asset_id,
    )


def _provider_for_asset(asset_type: str) -> str:
    if asset_type == "generated_video":
        return DEFAULT_MOTION_PROVIDER
    if asset_type == "generated_image":
        return DEFAULT_IMAGE_PROVIDER
    return LOCAL_PROVIDER


def _model_for_asset(asset_type: str) -> str:
    if asset_type == "generated_video":
        return DEFAULT_MOTION_MODEL
    if asset_type == "generated_image":
        return DEFAULT_IMAGE_MODEL
    return ""


def production_job_counts(plan: ProductionPlan) -> tuple[int, int, int]:
    """Return (phoenix_stills, motion_clips, local_assets)."""
    images = sum(1 for asset in plan.assets if asset.asset_type == "generated_image")
    motion = sum(1 for asset in plan.assets if asset.asset_type == "generated_video")
    local = sum(
        1
        for asset in plan.assets
        if asset.asset_type in {"motion_graphic", "text_overlay"}
    )
    return images, motion, local


def _unique_generation_duration(visual: VisualUse) -> float:
    if visual.asset_type == "generated_video":
        return 8.0
    if visual.asset_type == "generated_image":
        return 1.0
    return round(visual.duration_seconds, 3)


def _assert_base_coverage(scene: SceneProduction) -> None:
    bases = sorted(
        (item for item in scene.visual_assets if item.layer == "base"),
        key=lambda item: item.start_seconds,
    )
    if not bases:
        raise ProductionPlanError(f"Scene {scene.scene_number} has no base visual layer.")
    if bases[0].start_seconds - scene.start_seconds > 0.08:
        raise ProductionPlanError(f"Scene {scene.scene_number} base visuals start late.")
    cursor = bases[0].end_seconds
    for previous, current in zip(bases, bases[1:]):
        if current.start_seconds + 0.08 < previous.end_seconds:
            raise ProductionPlanError(
                f"Scene {scene.scene_number} base visuals overlap."
            )
        if current.start_seconds - previous.end_seconds > 0.08:
            raise ProductionPlanError(
                f"Scene {scene.scene_number} base visuals leave a gap."
            )
        cursor = current.end_seconds
    if scene.end_seconds - cursor > 0.08:
        raise ProductionPlanError(f"Scene {scene.scene_number} base visuals end early.")


def _assert_matches_scene_plan(plan: ProductionPlan, source: ScenePlan) -> None:
    if len(plan.scenes) != len(source.scenes):
        raise ProductionPlanError("Production plan must keep the original scene count.")
    if abs(plan.audio_duration_seconds - source.audio_duration_seconds) > 0.12:
        raise ProductionPlanError("Production plan audio duration must match the scene plan.")
    for produced, original in zip(plan.scenes, source.scenes):
        if produced.scene_number != original.scene_number or produced.id != original.id:
            raise ProductionPlanError("Production scenes must keep original ids and numbers.")
        if abs(produced.start_seconds - original.start_seconds) > 0.05:
            raise ProductionPlanError(f"Scene {original.id} start time was altered.")
        if abs(produced.end_seconds - original.end_seconds) > 0.05:
            raise ProductionPlanError(f"Scene {original.id} end time was altered.")


def _parse_unique_asset(item: Mapping[str, Any]) -> UniqueAsset:
    used = item.get("used_in_scenes") or []
    return UniqueAsset(
        id=str(item["id"]),
        asset_type=str(item["asset_type"]),
        visual_prompt=str(item["visual_prompt"]),
        estimated_duration_seconds=float(item["estimated_duration_seconds"]),
        can_reuse_elsewhere=bool(item.get("can_reuse_elsewhere", False)),
        used_in_scenes=tuple(int(value) for value in used),
        generation_provider=str(item.get("generation_provider", "none")),
        generation_model=str(item.get("generation_model", "")),
        notes=str(item.get("notes", "")),
    )


def _parse_visual_use(item: Mapping[str, Any]) -> VisualUse:
    reuse_of = item.get("reuse_of")
    return VisualUse(
        asset_id=str(item["asset_id"]),
        asset_type=str(item["asset_type"]),
        start_seconds=float(item["start_seconds"]),
        end_seconds=float(item["end_seconds"]),
        duration_seconds=float(item["duration_seconds"]),
        visual_prompt=str(item.get("visual_prompt", "")),
        camera_movement=str(item.get("camera_movement", "none")),
        transition=str(item.get("transition", "cross_dissolve")),
        layer=str(item.get("layer", "base")),
        reuse_of=str(reuse_of) if reuse_of else None,
        can_reuse_elsewhere=bool(item.get("can_reuse_elsewhere", False)),
        notes=str(item.get("notes", "")),
    )


def _parse_scene_production(item: Mapping[str, Any]) -> SceneProduction:
    visuals = tuple(_parse_visual_use(visual) for visual in item["visual_assets"])
    return SceneProduction(
        scene_number=int(item["scene_number"]),
        id=str(item["id"]),
        title=str(item["title"]),
        narration_section=str(item.get("narration_section", "")),
        start_seconds=float(item["start_seconds"]),
        end_seconds=float(item["end_seconds"]),
        duration_seconds=float(item["duration_seconds"]),
        visual_strategy=str(item["visual_strategy"]),
        mood=str(item.get("mood", "")),
        transition=str(item.get("transition", "cross_dissolve")),
        visual_assets=visuals,
    )


def _scene_to_dict(scene: SceneProduction) -> dict[str, Any]:
    payload = asdict(scene)
    payload["visual_assets"] = [asdict(item) for item in scene.visual_assets]
    return payload


def _fmt_time(seconds: float) -> str:
    total = max(int(round(seconds)), 0)
    minutes, remainder = divmod(total, 60)
    return f"{minutes}:{remainder:02d}"


def write_optimized_plan_from_path(
    scene_plan_path: Path,
    json_path: Path,
    markdown_path: Path,
) -> ProductionPlan:
    scene_plan = load_scene_plan(scene_plan_path)
    plan = optimize_scene_plan(scene_plan, source_scene_plan=str(scene_plan_path))
    save_production_plan(plan, json_path)
    save_production_plan_markdown(plan, markdown_path)
    return plan
