from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from config.settings import PROJECT_ROOT


PUBLISHING_STATUS_NOT_PUBLISHED = "NOT_PUBLISHED"


@dataclass(frozen=True)
class ShortMetadata:
    index: int
    heading: str
    title: str
    caption: str
    hashtags: tuple[str, ...]
    start: str | None
    end: str | None
    duration: str | None
    video_path: Path

    def as_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "heading": self.heading,
            "title": self.title,
            "caption": self.caption,
            "hashtags": list(self.hashtags),
            "start": self.start,
            "end": self.end,
            "duration": self.duration,
            "video_path": _posix(self.video_path),
            "youtube_video_id": None,
            "youtube_url": None,
            "upload_status": PUBLISHING_STATUS_NOT_PUBLISHED,
        }


@dataclass(frozen=True)
class ParsedPublishPackage:
    title: str
    description: str
    hashtags: tuple[str, ...]
    tags: tuple[str, ...]
    video_path: Path
    thumbnail_path: Path
    metadata_path: Path
    shorts: tuple[ShortMetadata, ...]
    privacy_status: str
    publishing_status: str = PUBLISHING_STATUS_NOT_PUBLISHED

    def as_manifest(self) -> dict[str, Any]:
        return {
            "package_id": "miracles_supernatural_v1",
            "publishing_status": self.publishing_status,
            "intended_privacy_status": self.privacy_status,
            "longform_video_path": _posix(self.video_path),
            "thumbnail_path": _posix(self.thumbnail_path),
            "metadata_path": _posix(self.metadata_path),
            "selected_title": self.title,
            "description": self.description,
            "hashtags": list(self.hashtags),
            "tags": list(self.tags),
            "shorts_paths": [_posix(item.video_path) for item in self.shorts],
            "shorts_metadata": [item.as_dict() for item in self.shorts],
            "longform": {
                "video_path": _posix(self.video_path),
                "thumbnail_path": _posix(self.thumbnail_path),
                "title": self.title,
                "description": self.description,
                "hashtags": list(self.hashtags),
                "tags": list(self.tags),
                "privacy_status": self.privacy_status,
                "youtube_video_id": None,
                "youtube_url": None,
                "upload_status": PUBLISHING_STATUS_NOT_PUBLISHED,
            },
        }


@dataclass(frozen=True)
class FileCheck:
    role: str
    path: str
    exists: bool
    readable: bool
    non_empty: bool
    ok: bool
    detail: str


@dataclass(frozen=True)
class YouTubePublishRequest:
    """YouTube Data API v3 videos.insert body plus local file paths. No secrets."""

    kind: str
    endpoint: str
    http_method: str
    video_path: Path
    thumbnail_path: Path | None
    title: str
    description: str
    tags: tuple[str, ...]
    hashtags: tuple[str, ...]
    privacy_status: str
    category_id: str
    default_language: str
    made_for_kids: bool = False

    def api_body(self) -> dict[str, Any]:
        return {
            "snippet": {
                "title": self.title,
                "description": self.description,
                "tags": list(self.tags),
                "categoryId": self.category_id,
                "defaultLanguage": self.default_language,
                "defaultAudioLanguage": self.default_language,
            },
            "status": {
                "privacyStatus": self.privacy_status,
                "selfDeclaredMadeForKids": self.made_for_kids,
            },
        }


@dataclass
class DryRunResult:
    ok: bool
    checks: list[FileCheck] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    package: ParsedPublishPackage | None = None
    publish_requests: tuple[YouTubePublishRequest, ...] = ()
    network_called: bool = False


@dataclass(frozen=True)
class ShortMediaInfo:
    path: Path
    width: int
    height: int
    duration_seconds: float

    @property
    def is_vertical_9_16(self) -> bool:
        if self.width <= 0 or self.height <= 0:
            return False
        if self.width >= self.height:
            return False
        ratio = self.width / self.height
        return abs(ratio - (9 / 16)) < 0.02

    @property
    def under_three_minutes(self) -> bool:
        return 0 < self.duration_seconds < 180


@dataclass(frozen=True)
class ShortUploadResult:
    index: int
    title: str
    video_path: str
    youtube_video_id: str | None
    youtube_url: str | None
    upload_status: str
    privacy_status: str
    verified: bool
    error: str | None = None


def youtube_watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def youtube_shorts_url(video_id: str) -> str:
    return f"https://www.youtube.com/shorts/{video_id}"


def _posix(path: Path) -> str:
    resolved = path if path.is_absolute() else PROJECT_ROOT / path
    try:
        return resolved.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()
