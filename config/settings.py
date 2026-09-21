"""Reusable project settings. Loaded from environment when present."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOTENV_PATH = PROJECT_ROOT / ".env"


def load_project_env() -> Path:
    """Load the repo-root .env without overriding non-empty environment values."""
    load_dotenv(DOTENV_PATH)
    return DOTENV_PATH


load_project_env()


# Hindi documentary-style voice-over is typically slower than English.
# ~140 spoken words per minute is a natural pacing default for this factory.
HINDI_DOCUMENTARY_WORDS_PER_MINUTE = 140.0

# Planning target for current videos (~6 minutes).
DEFAULT_TARGET_DURATION_MINUTES = 6.0

# Keep a 6-minute Hindi VO in a natural spoken range instead of speeding up
# a longer essay. 850–950 words at 140 WPM is about 6.1–6.8 minutes.
DEFAULT_RECOMMENDED_MIN_WORDS = 850
DEFAULT_RECOMMENDED_MAX_WORDS = 950


@dataclass(frozen=True)
class ScriptRuntimeConfig:
    """Acceptable narration length for scripts before they are sent to TTS."""

    target_duration_minutes: float
    min_duration_minutes: float
    max_duration_minutes: float
    words_per_minute: float

    @property
    def recommended_min_words(self) -> int:
        return int(round(self.min_duration_minutes * self.words_per_minute))

    @property
    def recommended_max_words(self) -> int:
        return int(round(self.max_duration_minutes * self.words_per_minute))

    def validate(self) -> None:
        if self.words_per_minute <= 0:
            raise ValueError("words_per_minute must be greater than 0.")
        if self.min_duration_minutes < 0 or self.max_duration_minutes < 0:
            raise ValueError("Duration bounds must be zero or greater.")
        if self.min_duration_minutes > self.max_duration_minutes:
            raise ValueError("min_duration_minutes cannot exceed max_duration_minutes.")


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return float(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be a number.") from exc


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return int(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc


def _env_optional_int(name: str, default: int | None) -> int | None:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    lowered = str(raw).strip().lower()
    if lowered in {"none", "any", "*"}:
        return None
    try:
        return int(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer or 'none'.") from exc


def default_script_runtime_config() -> ScriptRuntimeConfig:
    """Defaults for a ~6-minute Hindi documentary voice-over."""
    wpm = HINDI_DOCUMENTARY_WORDS_PER_MINUTE
    return ScriptRuntimeConfig(
        target_duration_minutes=DEFAULT_TARGET_DURATION_MINUTES,
        min_duration_minutes=DEFAULT_RECOMMENDED_MIN_WORDS / wpm,
        max_duration_minutes=DEFAULT_RECOMMENDED_MAX_WORDS / wpm,
        words_per_minute=wpm,
    )


def load_script_runtime_config() -> ScriptRuntimeConfig:
    """Load runtime QA bounds. Env vars override defaults when set."""
    defaults = default_script_runtime_config()
    config = ScriptRuntimeConfig(
        target_duration_minutes=_env_float(
            "SCRIPT_TARGET_DURATION_MINUTES", defaults.target_duration_minutes
        ),
        min_duration_minutes=_env_float(
            "SCRIPT_MIN_DURATION_MINUTES", defaults.min_duration_minutes
        ),
        max_duration_minutes=_env_float(
            "SCRIPT_MAX_DURATION_MINUTES", defaults.max_duration_minutes
        ),
        words_per_minute=_env_float(
            "SCRIPT_WORDS_PER_MINUTE", defaults.words_per_minute
        ),
    )
    config.validate()
    return config


# ElevenLabs default output_format is mp3_44100_128 (44.1 kHz MPEG).
DEFAULT_AUDIO_EXPECTED_SAMPLE_RATE = 44100
DEFAULT_AUDIO_MIN_FILE_BYTES = 2048
DEFAULT_AUDIO_MAX_FILE_BYTES = 80 * 1024 * 1024
DEFAULT_AUDIO_MIN_DURATION_SECONDS = 0.25
# TTS pacing can differ from the 140 WPM script estimate.
DEFAULT_AUDIO_DURATION_TOLERANCE_RATIO = 0.12
DEFAULT_AUDIO_CLIPPING_PEAK_RATIO = 0.99
DEFAULT_AUDIO_CLIPPING_SAMPLE_RATIO_FAIL = 0.005
DEFAULT_AUDIO_SILENCE_RMS_RATIO = 0.02
DEFAULT_AUDIO_MAX_INTERIOR_SILENCE_SECONDS = 2.5
DEFAULT_AUDIO_MAX_EDGE_SILENCE_SECONDS = 3.0
DEFAULT_AUDIO_SILENCE_WINDOW_SECONDS = 0.05


@dataclass(frozen=True)
class AudioQAConfig:
    """Local technical bounds for generated voice-over audio."""

    expected_sample_rate: int | None
    allowed_channel_counts: tuple[int, ...]
    min_file_bytes: int
    max_file_bytes: int
    min_duration_seconds: float
    duration_tolerance_ratio: float
    clipping_peak_ratio: float
    clipping_sample_ratio_fail: float
    silence_rms_ratio: float
    max_interior_silence_seconds: float
    max_edge_silence_seconds: float
    silence_window_seconds: float

    def validate(self) -> None:
        if self.expected_sample_rate is not None and self.expected_sample_rate <= 0:
            raise ValueError("expected_sample_rate must be greater than 0 when set.")
        if not self.allowed_channel_counts:
            raise ValueError("allowed_channel_counts cannot be empty.")
        if self.min_file_bytes < 0 or self.max_file_bytes <= 0:
            raise ValueError("File size bounds must be valid.")
        if self.min_file_bytes > self.max_file_bytes:
            raise ValueError("min_file_bytes cannot exceed max_file_bytes.")
        if self.min_duration_seconds < 0:
            raise ValueError("min_duration_seconds must be zero or greater.")
        if self.duration_tolerance_ratio < 0:
            raise ValueError("duration_tolerance_ratio must be zero or greater.")
        if not 0 < self.clipping_peak_ratio <= 1:
            raise ValueError("clipping_peak_ratio must be in (0, 1].")
        if not 0 <= self.clipping_sample_ratio_fail <= 1:
            raise ValueError("clipping_sample_ratio_fail must be in [0, 1].")
        if not 0 < self.silence_rms_ratio < 1:
            raise ValueError("silence_rms_ratio must be in (0, 1).")
        if self.max_interior_silence_seconds < 0 or self.max_edge_silence_seconds < 0:
            raise ValueError("Silence limits must be zero or greater.")
        if self.silence_window_seconds <= 0:
            raise ValueError("silence_window_seconds must be greater than 0.")


def default_audio_qa_config() -> AudioQAConfig:
    """Defaults matching ElevenLabs mp3_44100_128 Hindi VO output."""
    return AudioQAConfig(
        expected_sample_rate=DEFAULT_AUDIO_EXPECTED_SAMPLE_RATE,
        allowed_channel_counts=(1, 2),
        min_file_bytes=DEFAULT_AUDIO_MIN_FILE_BYTES,
        max_file_bytes=DEFAULT_AUDIO_MAX_FILE_BYTES,
        min_duration_seconds=DEFAULT_AUDIO_MIN_DURATION_SECONDS,
        duration_tolerance_ratio=DEFAULT_AUDIO_DURATION_TOLERANCE_RATIO,
        clipping_peak_ratio=DEFAULT_AUDIO_CLIPPING_PEAK_RATIO,
        clipping_sample_ratio_fail=DEFAULT_AUDIO_CLIPPING_SAMPLE_RATIO_FAIL,
        silence_rms_ratio=DEFAULT_AUDIO_SILENCE_RMS_RATIO,
        max_interior_silence_seconds=DEFAULT_AUDIO_MAX_INTERIOR_SILENCE_SECONDS,
        max_edge_silence_seconds=DEFAULT_AUDIO_MAX_EDGE_SILENCE_SECONDS,
        silence_window_seconds=DEFAULT_AUDIO_SILENCE_WINDOW_SECONDS,
    )


def load_audio_qa_config() -> AudioQAConfig:
    """Load audio QA bounds. Env vars override defaults when set."""
    defaults = default_audio_qa_config()
    config = AudioQAConfig(
        expected_sample_rate=_env_optional_int(
            "AUDIO_EXPECTED_SAMPLE_RATE", defaults.expected_sample_rate
        ),
        allowed_channel_counts=defaults.allowed_channel_counts,
        min_file_bytes=_env_int("AUDIO_MIN_FILE_BYTES", defaults.min_file_bytes),
        max_file_bytes=_env_int("AUDIO_MAX_FILE_BYTES", defaults.max_file_bytes),
        min_duration_seconds=_env_float(
            "AUDIO_MIN_DURATION_SECONDS", defaults.min_duration_seconds
        ),
        duration_tolerance_ratio=_env_float(
            "AUDIO_DURATION_TOLERANCE_RATIO", defaults.duration_tolerance_ratio
        ),
        clipping_peak_ratio=_env_float(
            "AUDIO_CLIPPING_PEAK_RATIO", defaults.clipping_peak_ratio
        ),
        clipping_sample_ratio_fail=_env_float(
            "AUDIO_CLIPPING_SAMPLE_RATIO_FAIL", defaults.clipping_sample_ratio_fail
        ),
        silence_rms_ratio=_env_float(
            "AUDIO_SILENCE_RMS_RATIO", defaults.silence_rms_ratio
        ),
        max_interior_silence_seconds=_env_float(
            "AUDIO_MAX_INTERIOR_SILENCE_SECONDS", defaults.max_interior_silence_seconds
        ),
        max_edge_silence_seconds=_env_float(
            "AUDIO_MAX_EDGE_SILENCE_SECONDS", defaults.max_edge_silence_seconds
        ),
        silence_window_seconds=_env_float(
            "AUDIO_SILENCE_WINDOW_SECONDS", defaults.silence_window_seconds
        ),
    )
    config.validate()
    return config


DEFAULT_VIDEO_WIDTH = 1280
DEFAULT_VIDEO_HEIGHT = 720
DEFAULT_VIDEO_FPS = 24
DEFAULT_VIDEO_PROVIDER = "leonardo"
DEFAULT_RUNWAY_API_BASE = "https://api.dev.runwayml.com"
DEFAULT_RUNWAY_API_VERSION = "2024-11-06"
DEFAULT_RUNWAY_MODEL_ID = "gen4.5"
DEFAULT_RUNWAY_RATIO = "1280:720"
DEFAULT_RUNWAY_CLIP_DURATION_SECONDS = 5
DEFAULT_LEONARDO_API_BASE = "https://cloud.leonardo.ai/api/rest/v2"
DEFAULT_LEONARDO_USER_API_BASE = "https://cloud.leonardo.ai/api/rest/v1"
DEFAULT_LEONARDO_MODEL_ID = "phoenix-v1.0"
DEFAULT_LEONARDO_IMAGE_MODE = "FAST"
DEFAULT_LEONARDO_CINEMATIC_STYLE_ID = "a5632c7c-ddbb-4e2f-ba34-8456ab3ac436"
DEFAULT_LEONARDO_MOTION_MODEL_ID = "motion_2.0-fast"
DEFAULT_LEONARDO_MOTION_WIDTH = 832
DEFAULT_LEONARDO_MOTION_HEIGHT = 480
DEFAULT_LEONARDO_MOTION_MODE = "RESOLUTION_480"
DEFAULT_LEONARDO_CLIP_DURATION_SECONDS = 5
DEFAULT_VIDEO_AUDIO_DURATION_TOLERANCE_SECONDS = 0.35
DEFAULT_VIDEO_MIN_FILE_BYTES = 50 * 1024
DEFAULT_VIDEO_MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024
DEFAULT_VIDEO_MIN_DURATION_SECONDS = 0.5
DEFAULT_VIDEO_BLACK_FRAME_RATIO_FAIL = 0.08
DEFAULT_VIDEO_MAX_SCENE_SECONDS = 90.0
DEFAULT_VIDEO_MIN_SCENE_SECONDS = 8.0


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    normalized = str(raw).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be true or false.")


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    return str(raw).strip()


@dataclass(frozen=True)
class VideoGenerationConfig:
    """Provider settings for visual generation. Secrets stay in the environment."""

    enabled: bool
    provider: str
    api_key: str | None
    api_base_url: str
    api_version: str
    model_id: str
    ratio: str
    clip_duration_seconds: int
    width: int
    height: int
    fps: int
    user_api_base_url: str = ""
    image_mode: str = DEFAULT_LEONARDO_IMAGE_MODE
    style_id: str = DEFAULT_LEONARDO_CINEMATIC_STYLE_ID
    motion_model_id: str = DEFAULT_LEONARDO_MOTION_MODEL_ID
    motion_width: int = DEFAULT_LEONARDO_MOTION_WIDTH
    motion_height: int = DEFAULT_LEONARDO_MOTION_HEIGHT
    motion_mode: str = DEFAULT_LEONARDO_MOTION_MODE

    def validate(self) -> None:
        if self.provider.strip() == "":
            raise ValueError("provider cannot be empty.")
        if not self.api_base_url.strip():
            raise ValueError("api_base_url cannot be empty.")
        if not self.model_id.strip():
            raise ValueError("model_id cannot be empty.")
        if self.clip_duration_seconds < 2 or self.clip_duration_seconds > 10:
            raise ValueError("clip_duration_seconds must be between 2 and 10.")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("width and height must be greater than 0.")
        if self.fps <= 0:
            raise ValueError("fps must be greater than 0.")
        if self.motion_width <= 0 or self.motion_height <= 0:
            raise ValueError("motion_width and motion_height must be greater than 0.")


@dataclass(frozen=True)
class VideoAssemblyConfig:
    """FFmpeg output settings for assembling narration-aligned video."""

    width: int
    height: int
    fps: int
    video_codec: str
    audio_codec: str
    pixel_format: str
    audio_sample_rate: int

    def validate(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("width and height must be greater than 0.")
        if self.fps <= 0:
            raise ValueError("fps must be greater than 0.")
        if self.audio_sample_rate <= 0:
            raise ValueError("audio_sample_rate must be greater than 0.")


@dataclass(frozen=True)
class VideoQAConfig:
    """Local technical bounds for assembled video files."""

    expected_width: int
    expected_height: int
    expected_fps: float | None
    min_file_bytes: int
    max_file_bytes: int
    min_duration_seconds: float
    duration_tolerance_seconds: float
    black_frame_ratio_fail: float

    def validate(self) -> None:
        if self.expected_width <= 0 or self.expected_height <= 0:
            raise ValueError("expected width and height must be greater than 0.")
        if self.expected_fps is not None and self.expected_fps <= 0:
            raise ValueError("expected_fps must be greater than 0 when set.")
        if self.min_file_bytes < 0 or self.max_file_bytes <= 0:
            raise ValueError("File size bounds must be valid.")
        if self.min_file_bytes > self.max_file_bytes:
            raise ValueError("min_file_bytes cannot exceed max_file_bytes.")
        if self.min_duration_seconds < 0:
            raise ValueError("min_duration_seconds must be zero or greater.")
        if self.duration_tolerance_seconds < 0:
            raise ValueError("duration_tolerance_seconds must be zero or greater.")
        if not 0 < self.black_frame_ratio_fail <= 1:
            raise ValueError("black_frame_ratio_fail must be in (0, 1].")


def default_video_generation_config() -> VideoGenerationConfig:
    return VideoGenerationConfig(
        enabled=False,
        provider=DEFAULT_VIDEO_PROVIDER,
        api_key=None,
        api_base_url=DEFAULT_LEONARDO_API_BASE,
        api_version="",
        model_id=DEFAULT_LEONARDO_MODEL_ID,
        ratio=DEFAULT_RUNWAY_RATIO,
        clip_duration_seconds=DEFAULT_LEONARDO_CLIP_DURATION_SECONDS,
        width=DEFAULT_VIDEO_WIDTH,
        height=DEFAULT_VIDEO_HEIGHT,
        fps=DEFAULT_VIDEO_FPS,
        user_api_base_url=DEFAULT_LEONARDO_USER_API_BASE,
        image_mode=DEFAULT_LEONARDO_IMAGE_MODE,
        style_id=DEFAULT_LEONARDO_CINEMATIC_STYLE_ID,
        motion_model_id=DEFAULT_LEONARDO_MOTION_MODEL_ID,
        motion_width=DEFAULT_LEONARDO_MOTION_WIDTH,
        motion_height=DEFAULT_LEONARDO_MOTION_HEIGHT,
        motion_mode=DEFAULT_LEONARDO_MOTION_MODE,
    )


def default_video_assembly_config() -> VideoAssemblyConfig:
    return VideoAssemblyConfig(
        width=DEFAULT_VIDEO_WIDTH,
        height=DEFAULT_VIDEO_HEIGHT,
        fps=DEFAULT_VIDEO_FPS,
        video_codec="libx264",
        audio_codec="aac",
        pixel_format="yuv420p",
        audio_sample_rate=DEFAULT_AUDIO_EXPECTED_SAMPLE_RATE,
    )


def default_video_qa_config() -> VideoQAConfig:
    return VideoQAConfig(
        expected_width=DEFAULT_VIDEO_WIDTH,
        expected_height=DEFAULT_VIDEO_HEIGHT,
        expected_fps=float(DEFAULT_VIDEO_FPS),
        min_file_bytes=DEFAULT_VIDEO_MIN_FILE_BYTES,
        max_file_bytes=DEFAULT_VIDEO_MAX_FILE_BYTES,
        min_duration_seconds=DEFAULT_VIDEO_MIN_DURATION_SECONDS,
        duration_tolerance_seconds=DEFAULT_VIDEO_AUDIO_DURATION_TOLERANCE_SECONDS,
        black_frame_ratio_fail=DEFAULT_VIDEO_BLACK_FRAME_RATIO_FAIL,
    )


def _clean_secret(raw: str | None) -> str | None:
    if raw is None or not str(raw).strip():
        return None
    return str(raw).strip()


def load_video_generation_config() -> VideoGenerationConfig:
    """Load visual-generation settings. Never logs secrets."""
    defaults = default_video_generation_config()
    provider = _env_str("VIDEO_GENERATION_PROVIDER", defaults.provider).lower()
    if provider == "leonardo":
        cleaned_key = _clean_secret(os.getenv("LEONARDO_API_KEY"))
        api_base_url = _env_str("LEONARDO_API_BASE_URL", DEFAULT_LEONARDO_API_BASE)
        api_version = _env_str("LEONARDO_API_VERSION", "")
        model_id = _env_str("LEONARDO_MODEL_ID", DEFAULT_LEONARDO_MODEL_ID)
        ratio = _env_str("LEONARDO_RATIO", f"{defaults.width}:{defaults.height}")
        user_api_base_url = _env_str(
            "LEONARDO_USER_API_BASE_URL", DEFAULT_LEONARDO_USER_API_BASE
        )
        image_mode = _env_str("LEONARDO_IMAGE_MODE", DEFAULT_LEONARDO_IMAGE_MODE)
        style_id = _env_str("LEONARDO_STYLE_ID", DEFAULT_LEONARDO_CINEMATIC_STYLE_ID)
        clip_duration_default = DEFAULT_LEONARDO_CLIP_DURATION_SECONDS
        clip_duration_env = "LEONARDO_CLIP_DURATION_SECONDS"
    else:
        cleaned_key = _clean_secret(
            os.getenv("RUNWAY_API_KEY") or os.getenv("RUNWAYML_API_SECRET")
        )
        api_base_url = _env_str("RUNWAY_API_BASE_URL", DEFAULT_RUNWAY_API_BASE)
        api_version = _env_str("RUNWAY_API_VERSION", DEFAULT_RUNWAY_API_VERSION)
        model_id = _env_str("RUNWAY_MODEL_ID", DEFAULT_RUNWAY_MODEL_ID)
        ratio = _env_str("RUNWAY_RATIO", DEFAULT_RUNWAY_RATIO)
        user_api_base_url = ""
        image_mode = defaults.image_mode
        style_id = defaults.style_id
        clip_duration_default = DEFAULT_RUNWAY_CLIP_DURATION_SECONDS
        clip_duration_env = "RUNWAY_CLIP_DURATION_SECONDS"

    width = defaults.width
    height = defaults.height
    if ":" in ratio:
        parts = ratio.split(":", 1)
        try:
            width = int(parts[0])
            height = int(parts[1])
        except ValueError:
            width = _env_int("VIDEO_WIDTH", defaults.width)
            height = _env_int("VIDEO_HEIGHT", defaults.height)
    else:
        width = _env_int("VIDEO_WIDTH", defaults.width)
        height = _env_int("VIDEO_HEIGHT", defaults.height)

    config = VideoGenerationConfig(
        enabled=_env_bool("VIDEO_GENERATION_ENABLED", defaults.enabled),
        provider=provider,
        api_key=cleaned_key,
        api_base_url=api_base_url.rstrip("/"),
        api_version=api_version,
        model_id=model_id,
        ratio=ratio,
        clip_duration_seconds=_env_int(clip_duration_env, clip_duration_default),
        width=_env_int("VIDEO_WIDTH", width),
        height=_env_int("VIDEO_HEIGHT", height),
        fps=_env_int("VIDEO_FPS", defaults.fps),
        user_api_base_url=user_api_base_url.rstrip("/"),
        image_mode=image_mode.upper(),
        style_id=style_id,
        motion_model_id=_env_str(
            "LEONARDO_MOTION_MODEL_ID", DEFAULT_LEONARDO_MOTION_MODEL_ID
        ),
        motion_width=_env_int("LEONARDO_MOTION_WIDTH", DEFAULT_LEONARDO_MOTION_WIDTH),
        motion_height=_env_int("LEONARDO_MOTION_HEIGHT", DEFAULT_LEONARDO_MOTION_HEIGHT),
        motion_mode=_env_str("LEONARDO_MOTION_MODE", DEFAULT_LEONARDO_MOTION_MODE).upper(),
    )
    config.validate()
    return config


def load_video_assembly_config() -> VideoAssemblyConfig:
    defaults = default_video_assembly_config()
    generation = load_video_generation_config()
    config = VideoAssemblyConfig(
        width=_env_int("VIDEO_WIDTH", generation.width),
        height=_env_int("VIDEO_HEIGHT", generation.height),
        fps=_env_int("VIDEO_FPS", generation.fps),
        video_codec=_env_str("VIDEO_CODEC", defaults.video_codec),
        audio_codec=_env_str("VIDEO_AUDIO_CODEC", defaults.audio_codec),
        pixel_format=_env_str("VIDEO_PIXEL_FORMAT", defaults.pixel_format),
        audio_sample_rate=_env_int("VIDEO_AUDIO_SAMPLE_RATE", defaults.audio_sample_rate),
    )
    config.validate()
    return config


def load_video_qa_config() -> VideoQAConfig:
    defaults = default_video_qa_config()
    assembly = load_video_assembly_config()
    fps_raw = os.getenv("VIDEO_EXPECTED_FPS")
    expected_fps: float | None
    if fps_raw is None or not str(fps_raw).strip():
        expected_fps = float(assembly.fps)
    elif str(fps_raw).strip().lower() in {"none", "any", "*"}:
        expected_fps = None
    else:
        expected_fps = _env_float("VIDEO_EXPECTED_FPS", float(assembly.fps))

    config = VideoQAConfig(
        expected_width=_env_int("VIDEO_EXPECTED_WIDTH", assembly.width),
        expected_height=_env_int("VIDEO_EXPECTED_HEIGHT", assembly.height),
        expected_fps=expected_fps,
        min_file_bytes=_env_int("VIDEO_MIN_FILE_BYTES", defaults.min_file_bytes),
        max_file_bytes=_env_int("VIDEO_MAX_FILE_BYTES", defaults.max_file_bytes),
        min_duration_seconds=_env_float(
            "VIDEO_MIN_DURATION_SECONDS", defaults.min_duration_seconds
        ),
        duration_tolerance_seconds=_env_float(
            "VIDEO_DURATION_TOLERANCE_SECONDS", defaults.duration_tolerance_seconds
        ),
        black_frame_ratio_fail=_env_float(
            "VIDEO_BLACK_FRAME_RATIO_FAIL", defaults.black_frame_ratio_fail
        ),
    )
    config.validate()
    return config


DEFAULT_YOUTUBE_TOKEN_URI = "https://oauth2.googleapis.com/token"
DEFAULT_YOUTUBE_API_BASE = "https://www.googleapis.com"
DEFAULT_YOUTUBE_UPLOAD_BASE = "https://www.googleapis.com/upload/youtube/v3"
DEFAULT_YOUTUBE_PRIVACY_STATUS = "private"
DEFAULT_YOUTUBE_CATEGORY_ID = "27"
DEFAULT_YOUTUBE_LANGUAGE = "hi"
DEFAULT_YOUTUBE_CLIENT_SECRETS_FILE = "config/youtube_client_secret.json"
DEFAULT_YOUTUBE_TOKEN_FILE = "config/youtube_token.json"
# youtube.upload covers video insert. The broader youtube scope is required
# for thumbnail/metadata operations and the read-only channels.list check.
DEFAULT_YOUTUBE_SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube"
)
DEFAULT_YOUTUBE_VIDEO_FILE = "content/output/video/miracles_supernatural_v1.mp4"
DEFAULT_YOUTUBE_THUMBNAIL_FILE = (
    "content/output/publishing/assets/miracles_supernatural_v1_thumbnail.jpg"
)
DEFAULT_YOUTUBE_METADATA_FILE = (
    "content/output/publishing/miracles_supernatural_v1_publish_package.md"
)
DEFAULT_YOUTUBE_SHORTS_DIR = "content/output/publishing/shorts"
DEFAULT_YOUTUBE_MANIFEST_FILE = (
    "content/output/publishing/miracles_supernatural_v1_youtube_manifest.json"
)
DEFAULT_YOUTUBE_SHORT_FILES = (
    "content/output/publishing/shorts/miracles_supernatural_short_01.mp4",
    "content/output/publishing/shorts/miracles_supernatural_short_02.mp4",
    "content/output/publishing/shorts/miracles_supernatural_short_03.mp4",
)
ALLOWED_YOUTUBE_PRIVACY_STATUSES = frozenset({"private", "unlisted", "public"})


@dataclass(frozen=True)
class YouTubePublishConfig:
    """OAuth and upload settings. Secrets stay in files/env. Default is off."""

    enabled: bool
    client_id: str | None
    client_secret: str | None
    refresh_token: str | None
    token_uri: str
    api_base_url: str
    upload_base_url: str
    scopes: str
    privacy_status: str
    category_id: str
    default_language: str
    video_file: Path
    thumbnail_file: Path
    metadata_file: Path
    shorts_dir: Path
    short_files: tuple[Path, ...]
    manifest_file: Path
    client_secrets_file: Path
    token_file: Path

    def validate(self) -> None:
        if not self.token_uri.strip():
            raise ValueError("token_uri cannot be empty.")
        if not self.api_base_url.strip():
            raise ValueError("api_base_url cannot be empty.")
        if not self.upload_base_url.strip():
            raise ValueError("upload_base_url cannot be empty.")
        if self.privacy_status not in ALLOWED_YOUTUBE_PRIVACY_STATUSES:
            allowed = ", ".join(sorted(ALLOWED_YOUTUBE_PRIVACY_STATUSES))
            raise ValueError(f"privacy_status must be one of: {allowed}.")
        if not self.category_id.strip():
            raise ValueError("category_id cannot be empty.")
        if len(self.short_files) != 3:
            raise ValueError("Exactly 3 Shorts paths are required.")

    def scope_list(self) -> tuple[str, ...]:
        return tuple(part for part in self.scopes.split() if part)

    def has_client_secrets(self) -> bool:
        if self.client_id and self.client_secret:
            return True
        path = self.client_secrets_file
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.is_file()

    def has_oauth_token(self) -> bool:
        if self.refresh_token:
            return True
        path = self.token_file
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.is_file()

    def is_configured(self) -> bool:
        return self.has_client_secrets() and self.has_oauth_token()


def default_youtube_publish_config() -> YouTubePublishConfig:
    return YouTubePublishConfig(
        enabled=False,
        client_id=None,
        client_secret=None,
        refresh_token=None,
        token_uri=DEFAULT_YOUTUBE_TOKEN_URI,
        api_base_url=DEFAULT_YOUTUBE_API_BASE,
        upload_base_url=DEFAULT_YOUTUBE_UPLOAD_BASE,
        scopes=DEFAULT_YOUTUBE_SCOPES.strip(),
        privacy_status=DEFAULT_YOUTUBE_PRIVACY_STATUS,
        category_id=DEFAULT_YOUTUBE_CATEGORY_ID,
        default_language=DEFAULT_YOUTUBE_LANGUAGE,
        video_file=Path(DEFAULT_YOUTUBE_VIDEO_FILE),
        thumbnail_file=Path(DEFAULT_YOUTUBE_THUMBNAIL_FILE),
        metadata_file=Path(DEFAULT_YOUTUBE_METADATA_FILE),
        shorts_dir=Path(DEFAULT_YOUTUBE_SHORTS_DIR),
        short_files=tuple(Path(path) for path in DEFAULT_YOUTUBE_SHORT_FILES),
        manifest_file=Path(DEFAULT_YOUTUBE_MANIFEST_FILE),
        client_secrets_file=Path(DEFAULT_YOUTUBE_CLIENT_SECRETS_FILE),
        token_file=Path(DEFAULT_YOUTUBE_TOKEN_FILE),
    )


def _env_path(name: str, default: str) -> Path:
    return Path(_env_str(name, default))


def load_youtube_publish_config() -> YouTubePublishConfig:
    """Load YouTube publishing settings. Publishing stays opt-in."""
    defaults = default_youtube_publish_config()
    short_files = (
        _env_path("YOUTUBE_SHORT_1_FILE", DEFAULT_YOUTUBE_SHORT_FILES[0]),
        _env_path("YOUTUBE_SHORT_2_FILE", DEFAULT_YOUTUBE_SHORT_FILES[1]),
        _env_path("YOUTUBE_SHORT_3_FILE", DEFAULT_YOUTUBE_SHORT_FILES[2]),
    )
    config = YouTubePublishConfig(
        enabled=_env_bool("YOUTUBE_PUBLISH_ENABLED", defaults.enabled),
        client_id=_clean_secret(os.getenv("YOUTUBE_CLIENT_ID")),
        client_secret=_clean_secret(os.getenv("YOUTUBE_CLIENT_SECRET")),
        refresh_token=_clean_secret(os.getenv("YOUTUBE_REFRESH_TOKEN")),
        token_uri=_env_str("YOUTUBE_TOKEN_URI", defaults.token_uri),
        api_base_url=_env_str("YOUTUBE_API_BASE_URL", defaults.api_base_url).rstrip("/"),
        upload_base_url=_env_str(
            "YOUTUBE_UPLOAD_BASE_URL", defaults.upload_base_url
        ).rstrip("/"),
        scopes=_env_str("YOUTUBE_SCOPES", defaults.scopes),
        privacy_status=_env_str(
            "YOUTUBE_PRIVACY_STATUS", defaults.privacy_status
        ).lower(),
        category_id=_env_str("YOUTUBE_CATEGORY_ID", defaults.category_id),
        default_language=_env_str("YOUTUBE_DEFAULT_LANGUAGE", defaults.default_language),
        video_file=_env_path("YOUTUBE_LONGFORM_VIDEO_FILE", str(defaults.video_file)),
        thumbnail_file=_env_path("YOUTUBE_THUMBNAIL_FILE", str(defaults.thumbnail_file)),
        metadata_file=_env_path("YOUTUBE_METADATA_FILE", str(defaults.metadata_file)),
        shorts_dir=_env_path("YOUTUBE_SHORTS_DIR", str(defaults.shorts_dir)),
        short_files=short_files,
        manifest_file=_env_path("YOUTUBE_MANIFEST_FILE", str(defaults.manifest_file)),
        client_secrets_file=_env_path(
            "YOUTUBE_CLIENT_SECRETS_FILE", str(defaults.client_secrets_file)
        ),
        token_file=_env_path("YOUTUBE_TOKEN_FILE", str(defaults.token_file)),
    )
    config.validate()
    return config


