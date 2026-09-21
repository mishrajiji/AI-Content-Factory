"""Provider-neutral visual generation types.

Implementations must not spend credits unless VIDEO_GENERATION_ENABLED=true
and a caller explicitly requests generation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


class VideoGenerationError(RuntimeError):
    """Raised when a provider request cannot be submitted or completed."""


class VideoGenerationDisabledError(VideoGenerationError):
    """Raised when generation is intentionally blocked to protect credits."""


class VideoGenerationConfigError(VideoGenerationError):
    """Raised when provider credentials or settings are missing."""


class InsufficientQuotaError(VideoGenerationError):
    """Raised when the account has no usable free/trial API balance."""


@dataclass(frozen=True)
class VideoGenerationRequest:
    scene_number: int
    prompt: str
    duration_seconds: int
    ratio: str
    model: str
    kind: str = "text_to_video"
    image_uri: Optional[str] = None
    seed: Optional[int] = None


@dataclass(frozen=True)
class VideoGenerationTask:
    provider: str
    task_id: str
    status: str
    scene_number: int
    output_url: Optional[str] = None
    local_path: Optional[Path] = None
    error: Optional[str] = None


class VideoGenerationProvider(ABC):
    """Swap this interface to replace Runway without rewriting assembly/QA."""

    name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """True when credentials exist. Must not log secrets."""

    @abstractmethod
    def submit(self, request: VideoGenerationRequest) -> VideoGenerationTask:
        """Start a generation task. Implementations must honor the credit gate."""

    @abstractmethod
    def poll(self, task_id: str, scene_number: int = 0) -> VideoGenerationTask:
        """Read task status. Safe to call; does not start new paid work."""

    def download(self, task: VideoGenerationTask, destination: Path) -> Path:
        raise VideoGenerationError(f"{self.name} does not implement download.")
