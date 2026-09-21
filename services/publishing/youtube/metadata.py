from __future__ import annotations

import re
from pathlib import Path

from config.settings import PROJECT_ROOT, YouTubePublishConfig
from services.publishing.youtube.errors import YouTubePublishValidationError
from services.publishing.youtube.models import ParsedPublishPackage, ShortMetadata


HASHTAG_RE = re.compile(r"#[^\s`#]+")
TITLE_RE = re.compile(
    r"## YouTube title \(final\)\s+\*\*(.+?)\*\*",
    re.DOTALL,
)
DESCRIPTION_RE = re.compile(
    r"## YouTube description \(final\).*?```(?:\w*)\n(.*?)```",
    re.DOTALL,
)
PUBLIC_HASHTAGS_RE = re.compile(
    r"Public set \(use in description\):\s*\n+\s*(.+)",
    re.IGNORECASE,
)
SHORT_SECTION_RE = re.compile(
    r"### Short (\d+)\s+[—-]\s+(.+?)\n(.*?)(?=### Short |\n## |\Z)",
    re.DOTALL,
)
TABLE_FIELD_RE = re.compile(
    r"\|\s*\*\*(.+?)\*\*\s*\|\s*(.*?)\s*\|",
)


def resolve_project_path(path: Path | str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def hashtags_to_tags(hashtags: tuple[str, ...]) -> tuple[str, ...]:
    tags: list[str] = []
    seen: set[str] = set()
    for item in hashtags:
        tag = item.lstrip("#").strip()
        if not tag or tag.lower() in seen:
            continue
        seen.add(tag.lower())
        tags.append(tag)
    return tuple(tags)


def extract_hashtags(text: str) -> tuple[str, ...]:
    found = HASHTAG_RE.findall(text or "")
    unique: list[str] = []
    seen: set[str] = set()
    for item in found:
        if item.lower() in seen:
            continue
        seen.add(item.lower())
        unique.append(item)
    return tuple(unique)


def parse_publish_package_text(
    text: str,
    *,
    video_path: Path,
    thumbnail_path: Path,
    metadata_path: Path,
    short_files: tuple[Path, ...],
    privacy_status: str,
) -> ParsedPublishPackage:
    title_match = TITLE_RE.search(text)
    if not title_match:
        raise YouTubePublishValidationError(
            "Could not parse the selected YouTube title from metadata."
        )
    title = title_match.group(1).strip()
    if not title:
        raise YouTubePublishValidationError("Parsed YouTube title is empty.")

    description_match = DESCRIPTION_RE.search(text)
    if not description_match:
        raise YouTubePublishValidationError(
            "Could not parse the YouTube description from metadata."
        )
    description = description_match.group(1).strip()
    if not description:
        raise YouTubePublishValidationError("Parsed YouTube description is empty.")

    public_match = PUBLIC_HASHTAGS_RE.search(text)
    hashtags = extract_hashtags(public_match.group(1) if public_match else description)
    if not hashtags:
        raise YouTubePublishValidationError("Could not parse YouTube hashtags.")

    shorts = _parse_shorts(text, short_files)
    if len(shorts) != 3:
        raise YouTubePublishValidationError(
            f"Expected 3 Shorts in metadata, found {len(shorts)}."
        )

    return ParsedPublishPackage(
        title=title,
        description=description,
        hashtags=hashtags,
        tags=hashtags_to_tags(hashtags),
        video_path=video_path,
        thumbnail_path=thumbnail_path,
        metadata_path=metadata_path,
        shorts=shorts,
        privacy_status=privacy_status,
    )


def parse_publish_package(
    metadata_path: Path | str | None = None,
    *,
    config: YouTubePublishConfig | None = None,
) -> ParsedPublishPackage:
    if config is None:
        from config.settings import load_youtube_publish_config

        config = load_youtube_publish_config()
    path = resolve_project_path(metadata_path or config.metadata_file)
    if not path.is_file():
        raise YouTubePublishValidationError(f"Metadata file is missing: {path}")
    text = path.read_text(encoding="utf-8")
    return parse_publish_package_text(
        text,
        video_path=resolve_project_path(config.video_file),
        thumbnail_path=resolve_project_path(config.thumbnail_file),
        metadata_path=path,
        short_files=tuple(resolve_project_path(item) for item in config.short_files),
        privacy_status=config.privacy_status,
    )


def _parse_shorts(text: str, short_files: tuple[Path, ...]) -> tuple[ShortMetadata, ...]:
    sections = SHORT_SECTION_RE.findall(text)
    shorts: list[ShortMetadata] = []
    for raw_index, heading, body in sections:
        index = int(raw_index)
        fields = {
            key.strip().lower(): value.strip()
            for key, value in TABLE_FIELD_RE.findall(body)
        }
        title = fields.get("title / hook") or heading.strip()
        caption = _section_after_label(body, "Caption")
        hashtag_line = _section_after_label(body, "Hashtags")
        hashtags = extract_hashtags(hashtag_line)
        path_index = index - 1
        if path_index < 0 or path_index >= len(short_files):
            raise YouTubePublishValidationError(
                f"Short {index} has no configured file path."
            )
        shorts.append(
            ShortMetadata(
                index=index,
                heading=heading.strip(),
                title=title,
                caption=caption,
                hashtags=hashtags,
                start=fields.get("start"),
                end=fields.get("end"),
                duration=fields.get("duration"),
                video_path=short_files[path_index],
            )
        )
    shorts.sort(key=lambda item: item.index)
    return tuple(shorts)


def _section_after_label(body: str, label: str) -> str:
    pattern = re.compile(
        rf"\*\*{re.escape(label)}:\*\*\s*(.*?)(?=\n\*\*[A-Za-z].*?:\*\*|\n### |\n## |\Z)",
        re.DOTALL,
    )
    match = pattern.search(body)
    if not match:
        return ""
    return match.group(1).strip()
