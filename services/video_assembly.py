"""FFmpeg-based assembly of scene visuals + production narration.

Does not generate visuals via Leonardo or Runway. If required stills or motion
clips are missing, assembly is refused and no output MP4 is written.

Motion-graphic beats reuse a related existing still with Ken Burns/pan/zoom.
Text overlays use drawtext when the local ffmpeg build provides it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

from config.settings import VideoAssemblyConfig, load_video_assembly_config
from services.production_plan import ProductionPlan, VisualUse
from services.scene_plan import Scene, ScenePlan  # Scene used by resolve_scene_asset


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
STATIC_CAMERAS = {"", "none", "hold"}

# Planned motion-graphic slots have no generated files; cover them with the
# related production still so the timeline never goes black.
GRAPHIC_STILL_FALLBACK = {
    "mg_three_questions": "img_observers_ambiguous_event",
    "mg_confirmation_bias": "img_prayer_uncertainty",
    "mg_science_criteria": "img_science_lab_board",
    "mg_step_trial": "img_hospital_corridor",
    "mg_medical_recovery": "img_science_lab_board",
    "mg_selection_effect": "img_lourdes_records",
    "mg_fatima_hypotheses": "img_lourdes_pilgrims",
}


class VideoAssemblyError(RuntimeError):
    """Raised when the timeline cannot be assembled yet."""


@dataclass(frozen=True)
class VisualAsset:
    scene_number: int
    path: Path
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    media_kind: str  # image | video
    camera_movement: str = "none"
    overlay_text: str = ""
    asset_id: str = ""

    @property
    def passed(self) -> bool:
        return self.path.exists() and self.duration_seconds > 0


@dataclass(frozen=True)
class AssemblyPlan:
    assets: tuple[VisualAsset, ...]
    audio_path: Path
    output_path: Path
    missing: tuple[str, ...]
    commands: tuple[tuple[str, ...], ...]

    @property
    def ready(self) -> bool:
        return not self.missing


def find_ffmpeg() -> Optional[str]:
    return shutil.which("ffmpeg")


_DRAWTEXT_AVAILABLE: Optional[bool] = None


def drawtext_available(ffmpeg: Optional[str] = None) -> bool:
    global _DRAWTEXT_AVAILABLE
    if _DRAWTEXT_AVAILABLE is not None:
        return _DRAWTEXT_AVAILABLE
    binary = ffmpeg or find_ffmpeg()
    if not binary:
        _DRAWTEXT_AVAILABLE = False
        return False
    try:
        completed = subprocess.run(
            [binary, "-hide_banner", "-filters"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        _DRAWTEXT_AVAILABLE = False
        return False
    listing = (completed.stdout or "") + (completed.stderr or "")
    _DRAWTEXT_AVAILABLE = "drawtext" in listing
    return _DRAWTEXT_AVAILABLE


def classify_media(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in VIDEO_SUFFIXES:
        return "video"
    raise VideoAssemblyError(f"Unsupported visual asset type: {path}")


def resolve_scene_asset(scene: Scene, assets_dir: Path, mapping: Optional[dict[int, Path]] = None) -> Optional[Path]:
    if mapping and scene.scene_number in mapping:
        return Path(mapping[scene.scene_number])
    assets_dir = Path(assets_dir)
    stems = (
        f"scene_{scene.scene_number:02d}",
        f"scene_{scene.scene_number}",
        scene.id,
    )
    suffixes = tuple(VIDEO_SUFFIXES) + tuple(IMAGE_SUFFIXES)
    for stem in stems:
        for suffix in suffixes:
            candidate = assets_dir / f"{stem}{suffix}"
            if candidate.exists():
                return candidate
    return None


def resolve_named_asset(asset_id: str, assets_dir: Path) -> Optional[Path]:
    assets_dir = Path(assets_dir)
    suffixes = tuple(VIDEO_SUFFIXES) + tuple(IMAGE_SUFFIXES)
    for suffix in suffixes:
        candidate = assets_dir / f"{asset_id}{suffix}"
        if candidate.exists():
            return candidate
    return None


def find_caption_font() -> Optional[Path]:
    candidates = (
        Path("/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttc"),
        Path("/System/Library/Fonts/Supplemental/DevanagariSangamMN.ttc"),
        Path("/Library/Fonts/Arial Unicode.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"),
        Path("/System/Library/Fonts/Supplemental/NotoSansDevanagari-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    for path in candidates:
        if path.exists():
            return path
    return None


def overlay_text_from_prompt(prompt: str) -> str:
    match = re.search(r"['']([^'']+)['']", prompt)
    if match:
        return match.group(1).strip()
    return prompt.strip()


def build_visual_timeline(
    plan: ScenePlan,
    assets_dir: Path,
    mapping: Optional[dict[int, Path]] = None,
) -> tuple[list[VisualAsset], list[str]]:
    assets: list[VisualAsset] = []
    missing: list[str] = []
    for scene in plan.scenes:
        path = resolve_scene_asset(scene, assets_dir, mapping)
        if path is None or not path.exists():
            missing.append(
                f"scene {scene.scene_number} ({scene.id}) has no visual asset in {assets_dir}"
            )
            continue
        assets.append(
            VisualAsset(
                scene_number=scene.scene_number,
                path=path,
                start_seconds=scene.start_seconds,
                end_seconds=scene.end_seconds,
                duration_seconds=scene.duration_seconds,
                media_kind=classify_media(path),
            )
        )
    return assets, missing


def build_production_visual_timeline(
    plan: ProductionPlan,
    assets_dir: Path,
) -> tuple[list[VisualAsset], list[str]]:
    """Flatten production-plan base visuals, applying overlay text onto overlapping bases."""
    missing: list[str] = []
    bases: list[VisualAsset] = []
    overlays: list[VisualUse] = []

    for scene in plan.scenes:
        for visual in scene.visual_assets:
            if visual.layer == "overlay":
                overlays.append(visual)
                continue
            asset, error = _visual_use_to_asset(visual, scene.scene_number, assets_dir)
            if error:
                missing.append(error)
                continue
            bases.append(asset)

    if missing:
        return bases, missing

    stamped: list[VisualAsset] = []
    for base in bases:
        current = [base]
        for overlay in overlays:
            next_parts: list[VisualAsset] = []
            text = overlay_text_from_prompt(overlay.visual_prompt)
            for part in current:
                next_parts.extend(_apply_overlay(part, overlay.start_seconds, overlay.end_seconds, text))
            current = next_parts
        stamped.extend(current)

    stamped.sort(key=lambda item: item.start_seconds)
    gap_errors = _timeline_gap_errors(stamped, plan.audio_duration_seconds)
    return stamped, gap_errors


def _visual_use_to_asset(
    visual: VisualUse,
    scene_number: int,
    assets_dir: Path,
) -> tuple[Optional[VisualAsset], Optional[str]]:
    catalog_id = visual.reuse_of if visual.asset_type == "reuse" else visual.asset_id
    if visual.asset_type == "text_overlay":
        return None, None
    source_id = catalog_id or visual.asset_id
    if visual.asset_type == "motion_graphic":
        source_id = GRAPHIC_STILL_FALLBACK.get(visual.asset_id, source_id)
    path = resolve_named_asset(source_id, assets_dir)
    if path is None or not path.exists():
        return (
            None,
            f"asset {catalog_id} ({visual.asset_id}) has no file in {assets_dir}",
        )
    return (
        VisualAsset(
            scene_number=scene_number,
            path=path,
            start_seconds=visual.start_seconds,
            end_seconds=visual.end_seconds,
            duration_seconds=visual.duration_seconds,
            media_kind=classify_media(path),
            camera_movement=visual.camera_movement,
            asset_id=catalog_id or visual.asset_id,
        ),
        None,
    )


def _apply_overlay(
    asset: VisualAsset,
    start: float,
    end: float,
    text: str,
) -> list[VisualAsset]:
    if end <= asset.start_seconds + 0.02 or start >= asset.end_seconds - 0.02:
        return [asset]
    overlap_start = max(asset.start_seconds, start)
    overlap_end = min(asset.end_seconds, end)
    if overlap_end - overlap_start < 0.05:
        return [asset]

    parts: list[VisualAsset] = []
    if overlap_start - asset.start_seconds > 0.05:
        parts.append(
            _slice_asset(asset, asset.start_seconds, overlap_start, overlay_text=asset.overlay_text)
        )
    combined = asset.overlay_text
    stamp = text if not combined else f"{combined}\n{text}"
    parts.append(_slice_asset(asset, overlap_start, overlap_end, overlay_text=stamp))
    if asset.end_seconds - overlap_end > 0.05:
        parts.append(
            _slice_asset(asset, overlap_end, asset.end_seconds, overlay_text=asset.overlay_text)
        )
    return parts


def _slice_asset(
    asset: VisualAsset,
    start: float,
    end: float,
    *,
    overlay_text: str,
) -> VisualAsset:
    return VisualAsset(
        scene_number=asset.scene_number,
        path=asset.path,
        start_seconds=start,
        end_seconds=end,
        duration_seconds=round(end - start, 3),
        media_kind=asset.media_kind,
        camera_movement=asset.camera_movement,
        overlay_text=overlay_text,
        asset_id=asset.asset_id,
    )


def _timeline_gap_errors(assets: Sequence[VisualAsset], audio_duration: float) -> list[str]:
    errors: list[str] = []
    if not assets:
        return ["production timeline has no base visuals"]
    if assets[0].start_seconds > 0.08:
        errors.append("production visuals start after 0s")
    cursor = assets[0].end_seconds
    for previous, current in zip(assets, assets[1:]):
        if current.start_seconds + 0.08 < previous.end_seconds:
            errors.append(
                f"visual overlap between {previous.asset_id} and {current.asset_id}"
            )
        if current.start_seconds - previous.end_seconds > 0.08:
            errors.append(
                f"visual gap between {previous.asset_id} and {current.asset_id}"
            )
        cursor = current.end_seconds
    if abs(cursor - audio_duration) > 0.12:
        errors.append(
            f"visuals end at {cursor:.3f}s but narration is {audio_duration:.3f}s"
        )
    return errors


def scale_filter(config: VideoAssemblyConfig) -> str:
    return (
        f"scale={config.width}:{config.height}:force_original_aspect_ratio=decrease,"
        f"pad={config.width}:{config.height}:(ow-iw)/2:(oh-ih)/2,"
        f"fps={config.fps},format={config.pixel_format}"
    )


def camera_filter(camera_movement: str, duration_seconds: float, config: VideoAssemblyConfig) -> str:
    camera = (camera_movement or "none").strip()
    if camera in STATIC_CAMERAS:
        return scale_filter(config)
    frames = max(int(round(duration_seconds * config.fps)), 1)
    last = max(frames - 1, 1)
    width, height = config.width, config.height
    prep = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
        f"crop={width * 2}:{height * 2}"
    )
    if camera == "slow_push_in":
        zoom = f"1+0.10*on/{last}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif camera == "slow_pull_out":
        zoom = f"1.10-0.10*on/{last}"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif camera == "pan_right":
        zoom = "1.08"
        x_expr = f"(iw-iw/zoom)*on/{last}"
        y_expr = "ih/2-(ih/zoom/2)"
    elif camera == "pan_left":
        zoom = "1.08"
        x_expr = f"(iw-iw/zoom)*(1-on/{last})"
        y_expr = "ih/2-(ih/zoom/2)"
    elif camera == "tilt_up":
        zoom = "1.08"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = f"(ih-ih/zoom)*(1-on/{last})"
    elif camera == "subtle_parallax":
        zoom = f"1+0.04*on/{last}"
        x_expr = f"iw/2-(iw/zoom/2)+0.01*iw*on/{last}"
        y_expr = "ih/2-(ih/zoom/2)"
    else:
        # ken_burns and any other approved camera
        zoom = f"1+0.08*on/{last}"
        x_expr = f"(iw-iw/zoom)*0.35*on/{last}"
        y_expr = f"(ih-ih/zoom)*0.20*on/{last}"
    return (
        f"{prep},zoompan=z='{zoom}':x='{x_expr}':y='{y_expr}':d=1:"
        f"s={width}x{height}:fps={config.fps},format={config.pixel_format}"
    )


def _caption_filter(text: str, config: VideoAssemblyConfig, font: Optional[Path]) -> str:
    if not text.strip() or font is None:
        return ""
    escaped_font = str(font).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    escaped_text = (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("\n", "\\n")
    )
    box_y = config.height - 220
    return (
        f"drawbox=x=60:y={box_y}:w={config.width - 120}:h=160:color=black@0.55:t=fill,"
        f"drawtext=fontfile='{escaped_font}':text='{escaped_text}':fontsize=32:"
        f"fontcolor=white:line_spacing=12:x=(w-text_w)/2:y={box_y + 36}"
    )


def _append_filters(*parts: str) -> str:
    return ",".join(part for part in parts if part)


def build_normalize_command(
    asset: VisualAsset,
    output_clip: Path,
    config: VideoAssemblyConfig,
    ffmpeg: str,
    *,
    font: Optional[Path] = None,
    work_dir: Optional[Path] = None,
) -> list[str]:
    duration = f"{asset.duration_seconds:.3f}"
    caption = ""
    if asset.overlay_text and drawtext_available(ffmpeg):
        caption = _caption_filter(asset.overlay_text, config, font)
    vf = _append_filters(camera_filter(asset.camera_movement, asset.duration_seconds, config), caption)
    if asset.media_kind == "image":
        return [
            ffmpeg,
            "-y",
            "-loop",
            "1",
            "-framerate",
            str(config.fps),
            "-t",
            duration,
            "-i",
            str(asset.path),
            "-vf",
            vf,
            "-c:v",
            config.video_codec,
            "-preset",
            "veryfast",
            "-pix_fmt",
            config.pixel_format,
            "-an",
            str(output_clip),
        ]
    return [
        ffmpeg,
        "-y",
        "-stream_loop",
        "-1",
        "-i",
        str(asset.path),
        "-t",
        duration,
        "-vf",
        vf if caption else scale_filter(config),
        "-r",
        str(config.fps),
        "-c:v",
        config.video_codec,
        "-preset",
        "veryfast",
        "-pix_fmt",
        config.pixel_format,
        "-an",
        str(output_clip),
    ]


def build_concat_command(
    concat_file: Path,
    audio_path: Path,
    output_path: Path,
    config: VideoAssemblyConfig,
    ffmpeg: str,
    audio_duration_seconds: float,
) -> list[str]:
    """Mux concatenated visuals with the original narration.

    Video was already normalized, so it is stream-copied. Audio is encoded to AAC
    for MP4 compatibility rather than leaving an MP3 bitstream remuxed incorrectly.
    """
    return [
        ffmpeg,
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_file),
        "-i",
        str(audio_path),
        "-c:v",
        "copy",
        "-c:a",
        config.audio_codec,
        "-ar",
        str(config.audio_sample_rate),
        "-movflags",
        "+faststart",
        "-t",
        f"{audio_duration_seconds:.3f}",
        str(output_path),
    ]


def _commands_for_assets(
    assets: list[VisualAsset],
    *,
    audio_path: Path,
    output_path: Path,
    work_dir: Path,
    audio_duration_seconds: float,
    config: VideoAssemblyConfig,
    ffmpeg: str,
) -> list[tuple[str, ...]]:
    commands: list[tuple[str, ...]] = []
    concat_file = Path(work_dir) / "concat.txt"
    normalized: list[Path] = []
    font = find_caption_font()
    for index, asset in enumerate(assets, start=1):
        clip = Path(work_dir) / f"clip_{index:03d}_scene_{asset.scene_number:02d}.mp4"
        normalized.append(clip)
        commands.append(
            tuple(
                build_normalize_command(
                    asset,
                    clip,
                    config,
                    ffmpeg,
                    font=font,
                    work_dir=work_dir,
                )
            )
        )
    concat_body = "".join(f"file '{path.resolve().as_posix()}'\n" for path in normalized)
    commands.append(("WRITE_CONCAT", str(concat_file), concat_body))
    commands.append(
        tuple(
            build_concat_command(
                concat_file,
                audio_path,
                output_path,
                config,
                ffmpeg,
                audio_duration_seconds,
            )
        )
    )
    return commands


def prepare_assembly_plan(
    plan: ScenePlan,
    *,
    audio_path: Path,
    output_path: Path,
    assets_dir: Path,
    work_dir: Path,
    mapping: Optional[dict[int, Path]] = None,
    config: Optional[VideoAssemblyConfig] = None,
) -> AssemblyPlan:
    assembly = config or load_video_assembly_config()
    assembly.validate()
    audio_path = Path(audio_path)
    output_path = Path(output_path)
    ffmpeg = find_ffmpeg() or "ffmpeg"
    assets, missing = build_visual_timeline(plan, assets_dir, mapping)
    if not audio_path.exists():
        missing.append(f"narration audio not found: {audio_path}")

    commands = _commands_for_assets(
        assets,
        audio_path=audio_path,
        output_path=output_path,
        work_dir=work_dir,
        audio_duration_seconds=plan.audio_duration_seconds,
        config=assembly,
        ffmpeg=ffmpeg,
    )
    return AssemblyPlan(
        assets=tuple(assets),
        audio_path=audio_path,
        output_path=output_path,
        missing=tuple(missing),
        commands=tuple(commands),
    )


def prepare_production_assembly_plan(
    plan: ProductionPlan,
    *,
    audio_path: Path,
    output_path: Path,
    assets_dir: Path,
    work_dir: Path,
    config: Optional[VideoAssemblyConfig] = None,
) -> AssemblyPlan:
    assembly = config or load_video_assembly_config()
    assembly.validate()
    audio_path = Path(audio_path)
    output_path = Path(output_path)
    ffmpeg = find_ffmpeg() or "ffmpeg"
    assets, missing = build_production_visual_timeline(plan, assets_dir)
    if not audio_path.exists():
        missing.append(f"narration audio not found: {audio_path}")
    commands = _commands_for_assets(
        assets,
        audio_path=audio_path,
        output_path=output_path,
        work_dir=work_dir,
        audio_duration_seconds=plan.audio_duration_seconds,
        config=assembly,
        ffmpeg=ffmpeg,
    )
    return AssemblyPlan(
        assets=tuple(assets),
        audio_path=audio_path,
        output_path=output_path,
        missing=tuple(missing),
        commands=tuple(commands),
    )


def assemble_video(
    plan: ScenePlan,
    *,
    audio_path: Path,
    output_path: Path,
    assets_dir: Path,
    work_dir: Path,
    mapping: Optional[dict[int, Path]] = None,
    config: Optional[VideoAssemblyConfig] = None,
) -> Path:
    """Create the final MP4. Refuses to run when visuals are not ready."""
    assembly_plan = prepare_assembly_plan(
        plan,
        audio_path=audio_path,
        output_path=output_path,
        assets_dir=assets_dir,
        work_dir=work_dir,
        mapping=mapping,
        config=config,
    )
    return _run_assembly(assembly_plan, work_dir=work_dir, output_path=output_path)


def assemble_production_video(
    plan: ProductionPlan,
    *,
    audio_path: Path,
    output_path: Path,
    assets_dir: Path,
    work_dir: Path,
    config: Optional[VideoAssemblyConfig] = None,
) -> Path:
    assembly_plan = prepare_production_assembly_plan(
        plan,
        audio_path=audio_path,
        output_path=output_path,
        assets_dir=assets_dir,
        work_dir=work_dir,
        config=config,
    )
    return _run_assembly(assembly_plan, work_dir=work_dir, output_path=output_path)


def _run_assembly(assembly_plan: AssemblyPlan, *, work_dir: Path, output_path: Path) -> Path:
    if not assembly_plan.ready:
        details = "; ".join(assembly_plan.missing)
        raise VideoAssemblyError(
            "Video assembly blocked because visual assets are not ready. "
            f"{details}. No output file was written."
        )
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise VideoAssemblyError(
            "ffmpeg is not installed. Install ffmpeg before assembling video. "
            "No output file was written."
        )

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    for command in assembly_plan.commands:
        if command and command[0] == "WRITE_CONCAT":
            Path(command[1]).write_text(command[2], encoding="utf-8")
            continue
        argv = list(command)
        argv[0] = ffmpeg
        completed = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            text=True,
            timeout=1800,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "ffmpeg failed").strip()
            tail = detail[-1200:] if len(detail) > 1200 else detail
            raise VideoAssemblyError(f"ffmpeg failed: {tail}")
    if not output_path.exists() or output_path.stat().st_size <= 0:
        raise VideoAssemblyError("ffmpeg finished but the output MP4 was not created.")
    return output_path
