"""Turn a scene or production plan into provider jobs without spending credits by default."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from config.settings import VideoGenerationConfig, load_video_generation_config
from services.production_plan import ProductionPlan, production_job_counts
from services.scene_plan import Scene, ScenePlan
from services.video_generation.leonardo import LeonardoBudgetCheck, LeonardoProvider
from services.video_generation.provider import (
    VideoGenerationDisabledError,
    VideoGenerationProvider,
    VideoGenerationRequest,
    VideoGenerationTask,
)
from services.video_generation.runway import RunwayProvider


@dataclass(frozen=True)
class GenerationJob:
    scene_number: int
    clip_index: int
    request: VideoGenerationRequest
    suggested_filename: str


def get_provider(
    name: Optional[str] = None,
    config: Optional[VideoGenerationConfig] = None,
) -> VideoGenerationProvider:
    video = config or load_video_generation_config()
    provider_name = (name or video.provider).strip().lower()
    if provider_name == "runway":
        return RunwayProvider(video)
    if provider_name == "leonardo":
        return LeonardoProvider(video)
    raise VideoGenerationDisabledError(
        f"Unknown video generation provider: {provider_name}. "
        "Supported providers: runway, leonardo."
    )


def plan_generation_jobs(
    plan: ScenePlan,
    config: Optional[VideoGenerationConfig] = None,
) -> list[GenerationJob]:
    """Describe the Runway (or future provider) jobs a scene plan would need.

    This function does not call any API.
    """
    video = config or load_video_generation_config()
    jobs: list[GenerationJob] = []
    for scene in plan.scenes:
        if not scene.requirements.generated_video:
            continue
        clip_duration = scene.generation.clip_duration_seconds or video.clip_duration_seconds
        clip_count = max(scene.generation.estimated_clip_count, 1)
        clip_count = max(clip_count, int(math.ceil(scene.duration_seconds / float(clip_duration))))
        for clip_index in range(clip_count):
            request = VideoGenerationRequest(
                scene_number=scene.scene_number,
                prompt=_clip_prompt(scene, clip_index, clip_count),
                duration_seconds=clip_duration,
                ratio=video.ratio,
                model=scene.generation.model or video.model_id,
                kind="text_to_video",
            )
            filename = f"scene_{scene.scene_number:02d}_clip_{clip_index + 1:02d}.mp4"
            jobs.append(
                GenerationJob(
                    scene_number=scene.scene_number,
                    clip_index=clip_index,
                    request=request,
                    suggested_filename=filename,
                )
            )
    return jobs


def plan_production_jobs(
    plan: ProductionPlan,
    config: Optional[VideoGenerationConfig] = None,
) -> list[GenerationJob]:
    """Describe Leonardo (or fallback) jobs a production plan would need. No API calls."""
    video = config or load_video_generation_config()
    jobs: list[GenerationJob] = []
    for asset in plan.assets:
        scene_number = asset.used_in_scenes[0] if asset.used_in_scenes else 0
        if asset.asset_type == "generated_image":
            request = VideoGenerationRequest(
                scene_number=scene_number,
                prompt=asset.visual_prompt,
                duration_seconds=video.clip_duration_seconds,
                ratio=video.ratio,
                model=asset.generation_model or video.model_id,
                kind="text_to_image",
            )
            filename = f"{asset.id}.jpg"
        elif asset.asset_type == "generated_video":
            request = VideoGenerationRequest(
                scene_number=scene_number,
                prompt=asset.visual_prompt,
                duration_seconds=video.clip_duration_seconds,
                ratio=f"{video.motion_width}:{video.motion_height}",
                model=asset.generation_model or video.motion_model_id,
                kind="motion",
            )
            filename = f"{asset.id}.mp4"
        else:
            continue
        jobs.append(
            GenerationJob(
                scene_number=scene_number,
                clip_index=0,
                request=request,
                suggested_filename=filename,
            )
        )
    return jobs


def check_production_budget(
    plan: ProductionPlan,
    *,
    provider: Optional[VideoGenerationProvider] = None,
    config: Optional[VideoGenerationConfig] = None,
) -> LeonardoBudgetCheck:
    """Estimate Leonardo spend vs API balance. Does not generate or purchase credit."""
    video = config or load_video_generation_config()
    active = provider or get_provider(config=video)
    if not isinstance(active, LeonardoProvider):
        raise VideoGenerationDisabledError(
            "Production budget checks are implemented for Leonardo, the primary provider. "
            "Runway remains available as a fallback but is not used for this production."
        )
    images, motion, local = production_job_counts(plan)
    return active.check_production_budget(
        image_count=images,
        motion_count=motion,
        local_asset_count=local,
    )


def generate_visuals(
    plan: ScenePlan,
    *,
    output_dir: Path,
    provider: Optional[VideoGenerationProvider] = None,
    config: Optional[VideoGenerationConfig] = None,
    force: bool = False,
) -> list[VideoGenerationTask]:
    """Submit paid generation jobs. Blocked unless explicitly enabled."""
    video = config or load_video_generation_config()
    if not force and not video.enabled:
        raise VideoGenerationDisabledError(
            "Refusing to generate visuals. Set VIDEO_GENERATION_ENABLED=true "
            "only after the scene plan is reviewed. No provider request was sent."
        )
    active = provider or get_provider(config=video)
    jobs = plan_generation_jobs(plan, config=video)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    tasks: list[VideoGenerationTask] = []
    for job in jobs:
        tasks.append(active.submit(job.request))
    return tasks


def generate_production_visuals(
    plan: ProductionPlan,
    *,
    output_dir: Path,
    provider: Optional[VideoGenerationProvider] = None,
    config: Optional[VideoGenerationConfig] = None,
    force: bool = False,
) -> list[VideoGenerationTask]:
    """Submit production-plan jobs. Blocked unless enabled and the budget check passes."""
    video = config or load_video_generation_config()
    if not force and not video.enabled:
        raise VideoGenerationDisabledError(
            "Refusing to generate production visuals. Set VIDEO_GENERATION_ENABLED=true "
            "only after the production plan and budget are reviewed. No provider request was sent."
        )
    active = provider or get_provider(config=video)
    if isinstance(active, LeonardoProvider):
        images, motion, local = production_job_counts(plan)
        active.require_production_budget(
            image_count=images,
            motion_count=motion,
            local_asset_count=local,
        )
    jobs = plan_production_jobs(plan, config=video)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    tasks: list[VideoGenerationTask] = []
    for job in jobs:
        tasks.append(active.submit(job.request))
    return tasks


def _clip_prompt(scene: Scene, clip_index: int, clip_count: int) -> str:
    base = scene.generation.prompt or scene.visual_description
    if clip_count <= 1:
        return base
    return (
        f"{base} Continuation {clip_index + 1} of {clip_count} for the same scene, "
        "matching lighting, lens, and documentary style."
    )
